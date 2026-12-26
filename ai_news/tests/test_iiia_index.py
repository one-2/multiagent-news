"""IIIA-CSIC news cards: actual dates, canonical links, multi-agent items only."""
import asyncio
from types import SimpleNamespace

from ai_news.sources import html
from ai_news.sources.base import strip_tracking_params
from ai_news.sources.iiia_index import parse_iiia
from scripts.daily_pages_run import pages_specs


def _field(number, value):
    return (f'<div id="field-short-value-{number}" class="field-value "><span><!-- same -->{value}</span></div>'
            f'<div id="field-long-value-{number}" class="field-value hide_element"><span>{value} (long)</span></div>')


def _card(href, title, summary, date):
    return (f'<div class="grid-item"><a class="button-plugin-parent" href="{href}" target="_blank">'
            f'<img src="x.png"><h5>{_field(1, "IIIA in the news")}</h5>'
            f'<h2><style>p {{ color: red; }}</style>{_field(2, title)}</h2>'
            f'<article>{_field(3, summary)}</article><h6>ON {_field(4, date)}</h6></a></div>')


PAGE = (
    _card('/news-events/page?news_id=2', 'A protocol for multi-agent negotiation &amp; trust',
          'How many agents reach a deal.', '15/DEC/2026')
    + _card('/news-events/page?news_id=1', 'A doctorate honoris causa', 'A ceremony.', '10/NOV/2026')
    + _card('/news-events/page?news_id=2', 'A repeated card', 'Text.', '15/DEC/2026')
    + _card('/news-events/page?news_id=3', 'Multi-agent card without a date', 'Text.', '')
    + _card('https://example.org/news-events/page?news_id=4', 'Off-site multi-agent card', 'Text.', '15/DEC/2026')
)


def test_cards_keep_date_summary_and_canonical_link():
    first, second = parse_iiia(PAGE, source_key='iiia_csic')
    assert first.url == 'https://www.iiia.csic.es/en-us/news-events/page/?news_id=2'
    assert strip_tracking_params(first.url) == first.url
    assert first.title == 'A protocol for multi-agent negotiation & trust'
    assert first.summary == 'How many agents reach a deal.'
    assert first.published_at.isoformat() == '2026-12-15T00:00:00+00:00'
    assert first.source_key == 'iiia_csic'
    assert second.url.endswith('news_id=1')


def test_source_passes_only_multiagent_news(monkeypatch):
    async def get(*args, **kwargs):
        return SimpleNamespace(text=PAGE)

    monkeypatch.setattr(html, 'get_with_retry', get)
    spec = pages_specs()['iiia_csic']
    source = SimpleNamespace(key='iiia_csic', url=spec['url'], config=spec['config'])
    item, = asyncio.run(html.HTMLAdapter().fetch_new(source, None))
    assert item.url.endswith('news_id=2')
    # An institute-wide page: procedural news alone does not pass.
    assert not spec['config'].get('multiagent_lab')
