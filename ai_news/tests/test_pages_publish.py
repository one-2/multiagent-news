import json
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
from scripts.publish_pages import publish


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
