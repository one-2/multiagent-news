"""The low-karma LessWrong feed adds discoveries without claiming a second voice."""
import asyncio
from types import SimpleNamespace

from ai_news.models import Item, Source
from ai_news.pipeline.ingest import _record_corroboration
from ai_news.sources import rss
from scripts.daily_pages_run import pages_specs


def test_recent_feed_uses_bounded_triage_and_same_publication_identity(monkeypatch):
    spec = pages_specs()['lesswrong_recent']
    assert spec['config']['same_publication_as'] == 'lesswrong_top'
    assert 'karmaThreshold=0' in spec['config']['feed_url']
    feed = b'''<rss version="2.0"><channel><title>LessWrong</title>
      <item><title>Rules for AI agents talking to each other</title>
        <link>https://www.lesswrong.com/posts/123/agents</link>
        <description>Coordination and governance</description>
        <pubDate>Sat, 19 Dec 2026 12:00:00 GMT</pubDate></item>
      <item><title>My laptop</title><link>https://www.lesswrong.com/posts/456/laptop</link>
        <description>Technical notes</description></item>
    </channel></rss>'''

    async def get(*args, **kwargs):
        return SimpleNamespace(content=feed)

    monkeypatch.setattr(rss, 'get_with_retry', get)
    source = SimpleNamespace(key=spec['key'], url=spec['url'], config=spec['config'])
    found = asyncio.run(rss.RSSAdapter().fetch_new(source, None))
    assert len(found) == 1
    assert found[0].title == 'Rules for AI agents talking to each other'
    assert found[0].source_key == 'lesswrong_recent'
    assert found[0].published_at.isoformat() == '2026-12-19T12:00:00+00:00'

    top = Source(id=1, key='lesswrong_top', name='LessWrong top', type='rss', config={})
    recent = Source(id=2, key='lesswrong_recent', name='LessWrong recent', type='rss',
                    config={'same_publication_as': 'lesswrong_top'})
    item = Item(source_id=1, url=found[0].url, title=found[0].title)
    assert not _record_corroboration(item, recent, top)
    assert not item.engagement
