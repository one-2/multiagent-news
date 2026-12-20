import asyncio
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from ai_news.sources.github_releases import parse_releases
from scripts.daily_pages_run import pages_specs, validate_snapshot
from scripts.dev_cached_run import replay


def _release(now, **overrides):
    return {'name': 'Kimi Code CLI 2.10.0', 'body': 'Fix subagent status updates',
            'html_url': 'https://github.com/MoonshotAI/kimi-code/releases/tag/v2',
            'published_at': now.isoformat(), 'draft': False, 'prerelease': False, **overrides}


def test_stable_relevant_dated_and_attributable_only():
    now = datetime.now(timezone.utc)
    rows = [_release(now), _release(now), _release(now, prerelease=True),
            _release(now, draft=True), _release(now, body='Single agent chat'),
            _release(now, html_url='https://evil.example/releases/tag/v2'),
            _release(now, published_at=None)]
    items = parse_releases(json.dumps(rows), since=now - timedelta(days=1))
    assert len(items) == 1
    assert items[0].url == 'https://github.com/MoonshotAI/kimi-code/releases/tag/v2'
    assert items[0].published_at == now
    assert 'subagent' in items[0].summary
    assert parse_releases(json.dumps(rows), since=now + timedelta(seconds=1)) == []


def test_replay_uses_snapshot_and_reports_github_releases(tmp_path, monkeypatch):
    import sys
    monkeypatch.setattr(sys, 'addaudithook', lambda hook: None)
    data = json.dumps([_release(datetime.now(timezone.utc))]).encode()
    specs = pages_specs()
    assert 'kimi_code' in specs
    assert validate_snapshot(specs['kimi_code'], data) == []
    with pytest.raises(ValueError):
        validate_snapshot(specs['kimi_code'], b'{"message":"rate limited"}')
    args = SimpleNamespace(live=False, lookback_days=3, history_dir=None)
    result = asyncio.run(replay(args, ['kimi_code'], {'kimi_code': data}, specs,
                                f'sqlite+aiosqlite:///{tmp_path / "run.db"}'))
    assert result['sources']['kimi_code']['returned_after_date_filter'] == 1
    assert result['ingested'] == 1
