"""NVIDIA Developer Blog: generic GPU and single-agent stories do not pass."""
import asyncio
from types import SimpleNamespace

from ai_news.sources import rss
from scripts.daily_pages_run import pages_specs


def test_configured_source_keeps_only_multiagent_stories(monkeypatch):
    titles = ['Fast GPU kernels', 'Scale coding agents on Blackwell', 'Orchestrating a robot fleet',
              'Controlling subagents in production']
    feed = ('<rss version="2.0"><channel><title>NVIDIA</title>' + ''.join(
        f'<item><title>{title}</title><link>https://developer.nvidia.com/blog/{n}/</link></item>'
        for n, title in enumerate(titles)) + '</channel></rss>').encode()

    async def get(*args, **kwargs):
        return SimpleNamespace(content=feed)

    monkeypatch.setattr(rss, 'get_with_retry', get)
    spec = pages_specs()['nvidia_developer']
    source = SimpleNamespace(key=spec['key'], url=spec['url'], config=spec['config'])
    items = asyncio.run(rss.RSSAdapter().fetch_new(source, None))
    assert [item.title for item in items] == titles[2:]
