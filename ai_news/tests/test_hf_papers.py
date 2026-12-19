import asyncio
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from ai_news.pipeline.ingest import _canonical_arxiv_url
from ai_news.sources.hf_papers import parse_daily_papers
from scripts.daily_pages_run import pages_specs, validate_snapshot
from scripts.dev_cached_run import replay


def _paper(now, paper_id='2612.12345'):
    return {'paper': {'id': paper_id, 'title': 'Cooperation among agents',
                      'summary': 'A multi-agent benchmark.', 'authors': [{'name': 'Ada'}],
                      'publishedAt': (now - timedelta(days=2)).isoformat(),
                      'submittedOnDailyAt': now.isoformat()}}


def test_parse_preserves_publication_date_and_bounds_and_deduplicates():
    now = datetime.now(timezone.utc)
    rows = [_paper(now), _paper(now, '2612.12345v2'), _paper(now, 'bad'),
            {'paper': {**_paper(now)['paper'], 'id': '2612.98765', 'title': 'GPUs', 'summary': 'hardware'}}]
    items = parse_daily_papers(json.dumps(rows), since=now - timedelta(days=1))
    assert len(items) == 1
    item = items[0]
    assert item.url == 'https://arxiv.org/abs/2612.12345'
    assert item.published_at == now - timedelta(days=2)
    assert item.author == 'Ada'
    assert item.raw['featured_at'] == now.isoformat()
    assert parse_daily_papers(json.dumps(rows), since=now + timedelta(seconds=1)) == []


def test_arxiv_normalization_does_not_merge_other_urls():
    assert _canonical_arxiv_url('http://export.arxiv.org/abs/2612.12345v3') == 'https://arxiv.org/abs/2612.12345'
    assert _canonical_arxiv_url('https://example.org/abs/2612.12345v3') == 'https://example.org/abs/2612.12345v3'
    assert _canonical_arxiv_url('https://arxiv.org/abs/2612.123456') == 'https://arxiv.org/abs/2612.123456'


def test_replay_deduplicates_previously_published_version(tmp_path, monkeypatch):
    import sys
    monkeypatch.setattr(sys, 'addaudithook', lambda hook: None)
    now = datetime.now(timezone.utc)
    history = tmp_path / 'history'
    history.mkdir()
    (history / 'old.json').write_text(json.dumps({
        'run_date': (now.date() - timedelta(days=1)).isoformat(), 'subject': 'Previous',
        'selected_items': [{'title': 'Previous version', 'url': 'http://arxiv.org/abs/2612.12345v2'}],
    }))
    snapshot = json.dumps([_paper(now)]).encode()
    specs = pages_specs()
    validate_snapshot(specs['hf_papers'], snapshot)
    args = SimpleNamespace(live=False, lookback_days=3, history_dir=history)
    result = asyncio.run(replay(args, ['hf_papers'], {'hf_papers': snapshot}, specs,
                                f'sqlite+aiosqlite:///{tmp_path / "run.db"}'))
    assert result['sources']['hf_papers']['returned_after_date_filter'] == 1
    assert result['ingested'] == 0
