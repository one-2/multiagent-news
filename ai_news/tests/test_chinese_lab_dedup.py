"""Chinese lab sources: keep date and attribution, never repeat a published link."""
import asyncio
import json
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from types import SimpleNamespace

import pytest

from scripts.daily_pages_run import pages_specs
from scripts.dev_cached_run import replay

NOW = datetime.now(timezone.utc).replace(microsecond=0)
LINKS = {
    'qwen_blog': 'https://qwen.ai/blog?id=agents',
    'bytedance_deerflow': 'https://github.com/bytedance/deer-flow/releases/tag/v9',
    'kimi_code': 'https://github.com/MoonshotAI/kimi-code/releases/tag/v9',
}


def _snapshot(key):
    if key == 'kimi_code':
        return json.dumps([{'name': 'Agent swarm', 'body': 'Add agent swarm', 'html_url': LINKS[key],
                            'published_at': NOW.isoformat(), 'draft': False,
                            'prerelease': False}]).encode()
    return ('<rss version="2.0"><channel><title>Lab</title><item><title>Agent swarm</title>'
            f'<link>{LINKS[key]}</link><pubDate>{format_datetime(NOW)}</pubDate>'
            '</item></channel></rss>').encode()


@pytest.mark.parametrize('key', list(LINKS))
def test_published_link_is_not_ingested_again(tmp_path, monkeypatch, key):
    monkeypatch.setattr(sys, 'addaudithook', lambda hook: None)

    def run(name, history):
        args = SimpleNamespace(live=False, lookback_days=3, history_dir=history)
        return asyncio.run(replay(args, [key], {key: _snapshot(key)}, pages_specs(),
                                  f'sqlite+aiosqlite:///{tmp_path / name}'))

    first, = run('first.db', None)['candidates']
    assert (first['source'], first['url']) == (key, LINKS[key])
    assert datetime.fromisoformat(first['published_at']).replace(tzinfo=timezone.utc) == NOW
    history = tmp_path / 'history'
    history.mkdir()
    (history / 'old.json').write_text(json.dumps({
        'run_date': (NOW.date() - timedelta(days=1)).isoformat(), 'subject': 'Previous',
        'selected_items': [{'title': 'Agent swarm', 'url': first['url']}],
    }))
    assert run('second.db', history)['ingested'] == 0
