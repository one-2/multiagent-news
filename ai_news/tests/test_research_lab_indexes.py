from ai_news.sources.apollo_index import parse_apollo
from ai_news.sources.palisade_index import parse_palisade
from ai_news.llm import prompts


def test_apollo_index_preserves_dates_and_rejects_bad_links():
    html = '''<div class="fidings_card w-dyn-item"><div><div>
    <p class="text-size-small text-color-secondary">17 December 2026</p>
    <p fs-cmsfilter-field="name">Agent &amp; Agent Interaction</p></div>
    <a class="press_link-full" href="/science/agent-interaction"></a></div></div>
    <div class="fidings_card w-dyn-item"><p class="text-size-small text-color-secondary">17 December 2026</p>
    <p fs-cmsfilter-field="name">Bad link</p><a class="press_link-full" href="https://elsewhere.test/x"></a></div>'''
    items = parse_apollo(html, source_key='apollo')
    assert len(items) == 1
    assert items[0].title == 'Agent & Agent Interaction'
    assert items[0].url == 'https://www.apolloresearch.ai/science/agent-interaction'
    assert items[0].published_at.isoformat() == '2026-12-17T00:00:00+00:00'


def test_palisade_cards_require_real_date_and_deduplicate():
    card = '''<article class="blog-post-card" data-date="2026-12-09">
    <h2 class="blog-post-card__title"><a href="/blog/teams">Multi-agent teams</a></h2>
    <p class="blog-post-card__excerpt">Coordinating AI agents.</p></article>'''
    invalid = card.replace('2026-12-09', 'not-a-date').replace('/blog/teams', '/blog/other')
    items = parse_palisade(card + card + invalid, source_key='palisade')
    assert len(items) == 1
    assert items[0].url == 'https://palisaderesearch.org/blog/teams'
    assert items[0].summary == 'Coordinating AI agents.'
    assert items[0].published_at.isoformat() == '2026-12-09T00:00:00+00:00'


def test_editorial_instruction_rejects_unrelated_safety_items():
    assert 'standalone model safety findings' in prompts.ASSEMBLY_SYSTEM_PROMPT
    assert 'single-agent' in prompts.EDITORIAL_LENS
