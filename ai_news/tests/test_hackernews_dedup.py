"""The daily run does not repeat a published link that Hacker News posts again."""
import asyncio
import json
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from scripts.daily_pages_run import pages_specs
from scripts.dev_cached_run import replay


def test_tracking_parameters_do_not_defeat_dedup(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'addaudithook', lambda hook: None)
    now = datetime.now(timezone.utc)
    history = tmp_path / 'history'
    history.mkdir()
    (history / 'old.json').write_text(json.dumps({
        'run_date': (now.date() - timedelta(days=1)).isoformat(), 'subject': 'Previous',
        'selected_items': [{'title': 'Swarm report', 'url': 'https://example.com/swarm'}],
    }))
    hits = [{'objectID': str(n), 'title': title, 'url': url, 'points': 200,
             'created_at_i': int(now.timestamp())}
            for n, (title, url) in enumerate([
                ('Agent swarm report', 'https://example.com/swarm?utm_source=hn'),
                ('Agent swarm follow-up', 'https://example.com/follow-up?utm_source=hn')])]
    args = SimpleNamespace(live=False, lookback_days=3, history_dir=history)
    result = asyncio.run(replay(args, ['hackernews'],
                                {'hackernews': json.dumps({'hits': hits}).encode()}, pages_specs(),
                                f'sqlite+aiosqlite:///{tmp_path / "replay.db"}'))
    assert result['sources']['hackernews']['returned_after_date_filter'] == 2
    assert [c['url'] for c in result['candidates']] == ['https://example.com/follow-up']
