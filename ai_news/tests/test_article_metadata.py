from datetime import datetime, timezone
from types import SimpleNamespace

from ai_news.sources.html import _article_metadata, _enrich_articles
from ai_news.sources.base import RawItem


def test_extract_date_and_description_from_article_meta():
    content = '''<meta content="2026-12-18T05:00:00Z" property="article:published_time">
                 <meta name="description" content="Agents work together.">'''
    date, desc = _article_metadata(content)
    assert date == datetime(2026, 12, 18, 5, tzinfo=timezone.utc)
    assert desc == 'Agents work together.'


def test_jsonld_accepts_article_date_but_not_unrelated_date():
    content = '''<script type="application/ld+json">{"@graph":[{"@type":"Organization","datePublished":"2001-01-01"},{"@type":"BlogPosting","datePublished":"2026-12-17"}]}</script>'''
    date, _ = _article_metadata(content)
    assert date == datetime(2026, 12, 17, tzinfo=timezone.utc)


async def test_article_enrichment_is_bounded_and_keeps_index_summary(monkeypatch):
    from ai_news.pipeline import itemops
    seen = []
    async def fetch(url):
        seen.append(url)
        return '<meta property="article:published_time" content="2026-12-18"><meta name="description" content="new text">'
    monkeypatch.setattr(itemops, '_fetch_page_html', fetch)
    items = [RawItem(url=f'https://example.org/{i}', title='t', summary='keep') for i in range(3)]
    await _enrich_articles(items, 2)
    assert len(seen) == 2
    assert items[0].published_at is not None and items[0].summary == 'keep'
    assert items[2].published_at is None


def test_arxiv_abstract_reaches_editor_without_generic_truncation():
    from ai_news.sources.rss import parse_feed
    from ai_news.llm.prompts import format_assembly_user_prompt
    summary = 'word ' * 300 + ' IMPORTANT_CONCLUSION'
    xml = f'<rss version="2.0"><channel><title>x</title><item><title>Paper</title><link>https://arxiv.org/abs/1</link><description>{summary}</description></item></channel></rss>'
    paper = parse_feed(xml, 'arxiv_ma')[0]
    assert 'IMPORTANT_CONCLUSION' in paper.summary
    prompt = format_assembly_user_prompt([{'item_id': 'x', 'url': paper.url, 'title': paper.title, 'summary': paper.summary}], [], 3)
    assert 'IMPORTANT_CONCLUSION' in prompt


def test_seed_uses_individual_arxiv_queries_and_retires_roundup():
    from ai_news.sources.seed import SEED_SOURCES, RETIRED_SOURCE_KEYS
    by_key = {source['key']: source for source in SEED_SOURCES}
    for key in ('arxiv_ma', 'arxiv_multiagent'):
        assert by_key[key]['config']['feed_url'].startswith('https://export.arxiv.org/api/query?')
    assert by_key['arxiv_multiagent']['config']['same_publication_as'] == 'arxiv_ma'
    assert 'las_papers' not in by_key and 'las_papers' in RETIRED_SOURCE_KEYS
