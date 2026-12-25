"""One LessWrong post in several feeds is one candidate and one voice."""
import asyncio
import sys
from datetime import datetime, timezone
from email.utils import format_datetime
from types import SimpleNamespace

from scripts.daily_pages_run import pages_specs
from scripts.dev_cached_run import replay

KEYS = ['lesswrong_top', 'lesswrong_30', 'lesswrong_recent']


def test_post_in_all_three_feeds_is_ingested_once(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'addaudithook', lambda hook: None)
    specs = pages_specs()
    assert {specs[k]['config'].get('same_publication_as') for k in KEYS[1:]} == {'lesswrong_top'}
    feed = ('<rss version="2.0"><channel><title>LessWrong</title><item>'
            '<title>Agent swarms</title><link>https://www.lesswrong.com/posts/1/swarms</link>'
            f'<pubDate>{format_datetime(datetime.now(timezone.utc))}</pubDate>'
            '</item></channel></rss>').encode()
    args = SimpleNamespace(live=False, lookback_days=3, history_dir=None)
    result = asyncio.run(replay(args, KEYS, {k: feed for k in KEYS}, specs,
                                f'sqlite+aiosqlite:///{tmp_path / "replay.db"}'))
    assert result['ingested'] == 1
    assert len(result['candidates']) == 1
