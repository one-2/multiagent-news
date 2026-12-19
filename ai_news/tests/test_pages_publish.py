import json
from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

import pytest
from scripts.publish_pages import build_feed, publish


def test_publish_archive_and_rss_escape_text(tmp_path):
    site = tmp_path / 'site'
    report = {'run_date': '2026-12-19', 'subject': 'Digest: A & B',
              'selected_items': [{'title': 'Agents <cooperate>', 'url': 'https://example.org/a?x=1&y=2',
                                  'blurb': 'A < B & C', 'source': 'research'}]}
    data = tmp_path / 'report.json'
    data.write_text(json.dumps(report))
    publish(data, site, 'https://example.org/news')
    page = (site / 'index.html').read_text()
    assert 'Agents &lt;cooperate&gt;' in page and 'href="./feed.xml"' in page
    rss = ET.parse(site / 'feed.xml').getroot()
    (item,) = rss.findall('./channel/item')
    assert item.findtext('link') == 'https://example.org/news/editions/2026-12-19.html'
    assert 'Agents &lt;cooperate&gt;' in item.findtext('description')
    assert (site / 'editions/2026-12-19.html').exists()
    archived = json.loads((site / 'editions/2026-12-19.json').read_text())
    assert archived['selected_items'][0]['title'] == 'Agents <cooperate>'


def test_empty_fallback_and_bad_links_do_not_replace_site(tmp_path):
    site = tmp_path / 'site'
    site.mkdir()
    (site / 'index.html').write_text('previous')
    report = {'run_date': '2026-12-19', 'selected_items': []}
    path = tmp_path / 'report.json'
    for items, fallback in [([], False), ([{'title': 'x', 'blurb': 'y', 'url': 'javascript:x'}], False),
                            ([{'title': 'x', 'blurb': 'y', 'url': 'https://example.org'}], True)]:
        report['selected_items'] = items
        report['stub_assembled'] = fallback
        path.write_text(json.dumps(report))
        with pytest.raises(ValueError):
            publish(path, site)
        assert (site / 'index.html').read_text() == 'previous'


def test_labels_use_evidence_and_escape_venue():
    from scripts.publish_pages import source_label
    assert source_label({'url': 'https://arxiv.org/abs/123', 'source': 'arxiv_ma'}, {}) == 'Preprint · arXiv'
    assert source_label({'url': 'https://www.lesswrong.com/posts/123', 'source': 'lesswrong_top'}, {}) == 'Blog post · LessWrong'
    assert source_label({'url': 'https://example.org/unknown', 'source': 'unknown'}, {}) == 'Article'
    assert source_label({'url': 'https://example.org/p', 'source': 'unknown',
                         'publication_type': 'conference_proceedings', 'venue': 'AAMAS'}, {}) == 'Conference proceedings · AAMAS'
    assert source_label({'url': 'https://example.org/p', 'source': 'unknown',
                         'publication_type': 'journal_article', 'venue': 'Example Journal'}, {}) == 'Journal article · Example Journal'


def test_old_archive_names_are_derived_without_fabricating_journal(tmp_path):
    report = {'run_date': '2026-12-19', 'selected_items': [
        {'title': 'A paper', 'url': 'https://arxiv.org/abs/123', 'blurb': 'Evidence', 'source': 'arxiv_ma'},
        {'title': 'A post', 'url': 'https://www.lesswrong.com/posts/123', 'blurb': 'Evidence', 'source': 'lesswrong_top'},
        {'title': 'Unknown', 'url': 'https://example.org/x', 'blurb': 'Evidence', 'source': ''},
    ]}
    path = tmp_path / 'report.json'
    path.write_text(json.dumps(report))
    publish(path, tmp_path / 'site')
    page = (tmp_path / 'site/index.html').read_text()
    assert 'Preprint · arXiv' in page and 'Blog post · LessWrong' in page
    assert '<p class="label">Article</p>' in page
    assert 'Journal article' not in page


def test_every_seed_has_a_prelabeled_publication_type():
    from ai_news.sources.seed import SEED_SOURCES
    allowed = {'article', 'preprint', 'software_release', 'blog_post', 'news_article',
               'podcast', 'newsletter_article', 'research_update'}
    assert all(s.get('publication_type') in allowed for s in SEED_SOURCES)
    sources = {s['key']: s for s in SEED_SOURCES}
    assert sources['arxiv_ma']['publication_type'] == 'preprint'
    assert sources['lesswrong_top']['publication_type'] == 'blog_post'
    assert sources['scout_agent_networks']['publication_type'] == 'article'
    assert sources['ntu_pysaga']['publication_type'] == 'software_release'


def test_blog_posts_appear_first_and_keep_relative_order(tmp_path):
    report = {'run_date': '2026-12-19', 'selected_items': [
        {'title': 'Paper one', 'url': 'https://arxiv.org/abs/1', 'blurb': 'a', 'source': 'arxiv_ma'},
        {'title': 'Blog one', 'url': 'https://lesswrong.com/posts/1', 'blurb': 'b', 'source': 'lesswrong_top'},
        {'title': 'Paper two', 'url': 'https://arxiv.org/abs/2', 'blurb': 'c', 'source': 'arxiv_ma'},
        {'title': 'Blog two', 'url': 'https://simonwillison.net/post/', 'blurb': 'd', 'source': 'simonwillison'},
    ]}
    path = tmp_path / 'report.json'
    path.write_text(json.dumps(report))
    publish(path, tmp_path / 'site')
    saved = json.loads((tmp_path / 'site/editions/2026-12-19.json').read_text())
    assert [x['title'] for x in saved['selected_items']] == ['Blog one', 'Blog two', 'Paper one', 'Paper two']


@pytest.mark.parametrize('run_date, expected', [
    ('2026-12-20', 'Sat, 19 Dec 2026 13:00:00 GMT'),  # Sydney GMT+11
    ('2027-06-20', 'Sat, 19 Jun 2027 14:00:00 GMT'),  # Sydney GMT+10
])
def test_rss_date_is_the_start_of_the_editorial_day(tmp_path, monkeypatch, run_date, expected):
    from ai_news import config
    monkeypatch.setattr(config, 'EDITORIAL_TZ', ZoneInfo('Australia/Sydney'))
    report = {'run_date': run_date, 'selected_items': [
        {'title': '<|im_end|>', 'url': 'https://example.org/a', 'blurb': '</s> [INST]'}]}
    path = tmp_path / 'report.json'
    path.write_text(json.dumps(report))
    publish(path, tmp_path / 'site')
    (item,) = ET.parse(tmp_path / 'site/feed.xml').getroot().findall('./channel/item')
    assert item.findtext('pubDate') == expected
    assert '&lt;/s&gt; [INST]' in item.findtext('description')
    # The 21:30 UTC run of the previous day is later than the feed date.
    published = datetime.combine(date.fromisoformat(run_date) - timedelta(days=1),
                                 time(21, 30), tzinfo=timezone.utc)
    assert parsedate_to_datetime(item.findtext('pubDate')) < published


@pytest.mark.parametrize('content', ['', '{"run_date": "2026-12-20"', '{"run_date": "2026-13-01"}'])
def test_unreadable_report_writes_no_site(tmp_path, content):
    path = tmp_path / 'report.json'
    path.write_text(content)
    with pytest.raises(ValueError):
        publish(path, tmp_path / 'site')
    assert not (tmp_path / 'site').exists()


def test_feed_of_zero_editions_has_no_items():
    assert ET.fromstring(build_feed([], 'https://example.org/news')).findall('./channel/item') == []
