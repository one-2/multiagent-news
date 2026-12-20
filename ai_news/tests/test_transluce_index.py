from ai_news.sources.transluce_index import parse_transluce


def test_transluce_dated_cards_and_untrusted_links():
    content = '''<article><p><span>Research</span> · <span class="whitespace-nowrap">Sep 23, 2026</span></p>
    <h3><a href="/agent-activity">Early agent activity</a></h3></article>
    <article><span class="whitespace-nowrap">Sep 23, 2026</span><h3><a href="https://evil.test/">Bad</a></h3></article>
    <article><h3><a href="/old">Undated</a></h3></article>'''
    result = parse_transluce(content, source_key='transluce')
    assert len(result) == 1
    assert result[0].url == 'https://transluce.org/agent-activity'
    assert result[0].published_at.isoformat() == '2026-09-23T00:00:00+00:00'
