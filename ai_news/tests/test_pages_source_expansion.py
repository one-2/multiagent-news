import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from scripts.daily_pages_run import pages_specs, snapshot_url, validate_snapshot
from scripts.pages_diagnostics import make_fetch_report
from scripts.dev_cached_run import replay


def test_hackernews_daily_snapshot_failures_are_distinct_from_empty():
    specs = pages_specs()
    assert specs['hackernews']['config']['max_items'] == 20
    assert 'hn.algolia.com' in snapshot_url(specs['hackernews'])
    validate_snapshot(specs['hackernews'], b'{"hits": []}')
    with pytest.raises((ValueError, json.JSONDecodeError)):
        validate_snapshot(specs['hackernews'], b'{}')
    report = make_fetch_report({'hackernews': specs['hackernews']}, {},
                               {'hackernews': {'type': 'ValueError', 'http_status': None}}, specs.values())
    assert report['sources']['hackernews']['fetch'] == 'failed'
    report = make_fetch_report({'hackernews': specs['hackernews']}, {'hackernews': b'{"hits": []}'}, {}, specs.values())
    assert report['sources']['hackernews']['fetch'] == 'ok'


def test_hackernews_snapshot_runs_adapter_in_daily_replay(tmp_path, monkeypatch):
    # Replay installs a process-wide audit hook in its CLI; avoid leaking it into pytest.
    import sys
    monkeypatch.setattr(sys, "addaudithook", lambda hook: None)
    specs = pages_specs()
    snapshot = json.dumps({'hits': [{'objectID': '123', 'title': 'Multi-agent coordination in software',
                                    'url': 'https://example.com/coordination', 'points': 200,
                                    'num_comments': 12, 'created_at_i': int(datetime.now(timezone.utc).timestamp())}]}).encode()
    args = SimpleNamespace(live=False, lookback_days=3, history_dir=None)
    result = asyncio.run(replay(args, ['hackernews'], {'hackernews': snapshot}, specs,
                                f'sqlite+aiosqlite:///{tmp_path / "replay.db"}'))
    assert result['sources']['hackernews']['returned_after_date_filter'] == 1
    assert result['ingested'] == 1
    assert result['candidates'][0]['url'] == 'https://example.com/coordination'


def test_hackernews_prefilter_skips_obvious_noise_and_keeps_candidates(monkeypatch):
    from ai_news.sources import hackernews
    from ai_news.sources.hackernews import HackerNewsAdapter

    now = int(datetime.now(timezone.utc).timestamp())
    hits = [{'objectID': str(i), 'title': title, 'points': 200, 'created_at_i': now}
            for i, title in enumerate(['Multi-agent collaboration in robotics', 'New GPU hardware',
                                       'Single agent benchmark', 'A swarm of file sharers'])]
    async def fake_get(*args, **kwargs):
        return SimpleNamespace(content=json.dumps({'hits': hits}).encode())
    monkeypatch.setattr(hackernews, 'get_with_retry', fake_get)
    source = SimpleNamespace(key='hackernews', config={'min_points': 100, 'max_items': 20,
                                                       'multiagent_prefilter': True})
    items = asyncio.run(HackerNewsAdapter().fetch_new(source, None))
    assert [item.title for item in items] == [hits[i]['title'] for i in (0, 2, 3)]


def test_nvidia_feed_retains_publication_details():
    from ai_news.sources.rss import parse_feed
    spec = pages_specs()['nvidia_developer']
    assert spec['config']['feed_url'] == 'https://developer.nvidia.com/blog/feed/'
    feed = b'''<feed xmlns="http://www.w3.org/2005/Atom"><title>NVIDIA</title>
    <entry><id>https://developer.nvidia.com/blog/team/</id><title>Agent teams</title>
    <link href="https://developer.nvidia.com/blog/team/"/><updated>2026-12-18T17:00:00Z</updated>
    <author><name>Researcher</name></author><summary>Coordinating agents</summary></entry></feed>'''
    item, = parse_feed(feed, 'nvidia_developer')
    assert item.source_key == 'nvidia_developer'
    assert item.url == 'https://developer.nvidia.com/blog/team/'
    assert item.author == 'Researcher'
    assert item.published_at.isoformat() == '2026-12-18T17:00:00+00:00'


def test_qwen_is_a_separate_dated_publication():
    from ai_news.sources.rss import parse_feed
    spec = pages_specs()['qwen_blog']
    assert spec['config']['feed_url'] == 'https://qwen.ai/research/rss'
    feed = b'''<rss version="2.0"><channel><title>Qwen</title><item>
      <title>Agent coordination</title><link>https://qwenlm.github.io/blog/agents/</link>
      <pubDate>Tue, 23 Sep 2025 04:00:00 +0800</pubDate><description>Research</description>
      </item></channel></rss>'''
    item, = parse_feed(feed, 'qwen_blog')
    assert item.source_key == 'qwen_blog'
    assert item.published_at.isoformat() == '2025-09-22T20:00:00+00:00'


def test_nvidia_prefilter_removes_generic_gpu_articles(monkeypatch):
    from ai_news.sources import rss
    feed = b'''<rss version="2.0"><channel><title>NVIDIA</title>
    <item><title>Fast GPU kernels</title><link>https://developer.nvidia.com/blog/gpu/</link><description>Hardware math</description></item>
    <item><title>Coordinating agent teams</title><link>https://developer.nvidia.com/blog/agents/</link><description>Working together</description></item>
    </channel></rss>'''
    async def fake_get(*args, **kwargs):
        return SimpleNamespace(content=feed)
    monkeypatch.setattr(rss, 'get_with_retry', fake_get)
    source = SimpleNamespace(key='nvidia_developer', url='https://developer.nvidia.com/blog/',
                             config={'feed_url': 'https://developer.nvidia.com/blog/feed/', 'multiagent_prefilter': True})
    items = asyncio.run(rss.RSSAdapter().fetch_new(source, None))
    assert [item.title for item in items] == ['Coordinating agent teams']


def test_bytedance_release_feed_is_separate_and_dated():
    from ai_news.sources.rss import parse_feed
    spec = pages_specs()['bytedance_deerflow']
    assert spec['config']['feed_url'] == 'https://github.com/bytedance/deer-flow/releases.atom'
    feed = b'''<feed xmlns="http://www.w3.org/2005/Atom"><title>DeerFlow releases</title>
    <entry><id>tag:github.com,2008:Release/2</id><title>DeerFlow 2.0</title>
    <link href="https://github.com/bytedance/deer-flow/releases/tag/v2.0"/>
    <updated>2026-06-25T16:23:22Z</updated><content>Orchestrates sub-agents</content></entry></feed>'''
    item, = parse_feed(feed, 'bytedance_deerflow')
    assert item.source_key == 'bytedance_deerflow'
    assert item.url.endswith('/releases/tag/v2.0')
    assert item.published_at.isoformat() == '2026-06-25T16:23:22+00:00'
