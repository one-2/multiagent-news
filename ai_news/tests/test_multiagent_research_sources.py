from ai_news.sources.html import parse_index
from ai_news.sources.rss import parse_feed
from ai_news.sources.seed import SEED_SOURCES


def test_research_feeds_include_multiagent_groups_and_release_attribution():
    sources = {s['key']: s for s in SEED_SOURCES}
    for key in ('cambridge_prorok', 'ntu_agents_lab', 'ntu_pysaga',
                'farama_pettingzoo', 'flair_jaxmarl', 'prorok_vmas',
                'agents_epymarl', 'open_spiel'):
        assert key in sources
    assert sources['ntu_pysaga']['config']['same_publication_as'] == 'ntu_agents_lab'
    assert sources['prorok_vmas']['config']['same_publication_as'] == 'cambridge_prorok'
    assert sources['flair_jaxmarl']['config']['same_publication_as'] == 'flair_oxford'


def test_ntu_index_pattern_keeps_blog_articles_without_navigation():
    source = next(s for s in SEED_SOURCES if s['key'] == 'ntu_agents_lab')
    page = '''<a href="/research">Research</a>
              <a href="/blog/multi-agent-research/">Multi-agent research</a>
              <a href="/blog/">Blog</a>'''
    rows = parse_index(page, base_url=source['url'], link_pattern=source['config']['link_pattern'])
    assert [(x.title, x.url) for x in rows] == [
        ('Multi-agent research', 'https://agents-lab.org/blog/multi-agent-research/')]


def test_release_atom_provides_dated_source_items():
    atom = '''<feed xmlns="http://www.w3.org/2005/Atom"><title>Releases</title>
    <entry><title>New multi-agent release</title><id>https://example.org/release</id>
    <link href="https://example.org/release"/><updated>2026-12-19T03:09:26Z</updated>
    <content>Research software release</content></entry></feed>'''
    (item,) = parse_feed(atom, source_key='ntu_pysaga')
    assert item.url == 'https://example.org/release'
    assert item.published_at.isoformat() == '2026-12-19T03:09:26+00:00'
