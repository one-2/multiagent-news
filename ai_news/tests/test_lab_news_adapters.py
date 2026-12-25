"""EPFL LIS and AAAI: actual dates, canonical links, bounded candidates."""
import asyncio
from types import SimpleNamespace

from ai_news.sources import html, rss
from scripts.daily_pages_run import pages_specs


def _source(key):
    spec = pages_specs()[key]
    return SimpleNamespace(key=key, url=spec['url'], config=spec['config'])


def test_epfl_lis_cards_keep_their_publication_date(monkeypatch):
    page = '''<a href="https://www.epfl.ch/labs/lis/publications/">Publications</a>
    <a href="https://actu.epfl.ch/news/flapping-robot" class="card">
      <div><h3>A flapping robot swarm</h3><time datetime="2026-07-10">10.07.26</time>
      <p>An aerial-aquatic vehicle.</p></div></a>'''

    async def get(*args, **kwargs):
        return SimpleNamespace(text=page)

    monkeypatch.setattr(html, 'get_with_retry', get)
    item, = asyncio.run(html.HTMLAdapter().fetch_new(_source('epfl_lis'), None))
    assert item.url == 'https://actu.epfl.ch/news/flapping-robot'
    assert item.title == 'A flapping robot swarm'
    assert item.summary == 'An aerial-aquatic vehicle.'
    assert item.published_at.date().isoformat() == '2026-07-10'


def test_aaai_feed_drops_society_news(monkeypatch):
    feed = b'''<rss version="2.0"><channel><title>AAAI</title>
    <item><title>Award winners</title><link>https://aaai.org/award/</link></item>
    <item><title>Symposium on cooperative agents</title><link>https://aaai.org/agents/</link>
      <pubDate>Tue, 15 Dec 2026 17:20:30 +0000</pubDate></item></channel></rss>'''

    async def get(*args, **kwargs):
        return SimpleNamespace(content=feed)

    monkeypatch.setattr(rss, 'get_with_retry', get)
    item, = asyncio.run(rss.RSSAdapter().fetch_new(_source('aaai'), None))
    assert item.url == 'https://aaai.org/agents/'
    assert item.published_at.isoformat() == '2026-12-15T17:20:30+00:00'
