#!/usr/bin/env python3
"""Render a validated run report and public edition archive for GitHub Pages."""
from __future__ import annotations
import argparse
import html
import http.client
import json
import shutil
import sys
import urllib.request
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit
import xml.etree.ElementTree as ET

BASE = 'https://www.stelliott.online/multiagent-news'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def fetch_abstracts(ids):
    """{arXiv id: abstract} from the free arXiv metadata API.

    A failed request prints a warning and returns nothing: the edition keeps
    its current text and the next run asks again.
    """
    query = urlencode({'id_list': ','.join(ids), 'max_results': len(ids)})
    request = urllib.request.Request(f'https://export.arxiv.org/api/query?{query}',
                                     headers={'User-Agent': 'multiagent-news-pages/1.0'})
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            return parse_abstracts(reply.read(5_000_000))
    except (OSError, http.client.HTTPException, ET.ParseError) as error:
        print(f'arXiv abstracts not fetched: {type(error).__name__}', file=sys.stderr)
        return {}


def parse_abstracts(content):
    """{arXiv id: abstract} from an arXiv Atom reply."""
    from ai_news.abstracts import arxiv_id
    atom = '{http://www.w3.org/2005/Atom}'
    found = {}
    for entry in ET.fromstring(content).iter(f'{atom}entry'):
        paper = arxiv_id(entry.findtext(f'{atom}id'))
        abstract = ' '.join((entry.findtext(f'{atom}summary') or '').split())
        if paper and abstract:
            found[paper] = abstract[:5000]
    return found


def add_abstracts(archive, fetch):
    """Set 'abstract' on each arXiv story that has none; return the changed editions."""
    from ai_news.abstracts import arxiv_id
    missing = [(issue, story, arxiv_id(story['url'])) for issue in archive
               for story in issue['selected_items'] if not story.get('abstract') and arxiv_id(story['url'])]
    ids = sorted({paper for _, _, paper in missing})
    found = {}
    for start in range(0, len(ids), 100):
        found.update(fetch(ids[start:start + 100]))
    changed = {}
    for issue, story, paper in missing:
        if paper in found:
            story['abstract'] = found[paper]
            changed[issue['run_date']] = issue
    return list(changed.values())


def story_text(story):
    return story.get('abstract') or story['blurb']


def source_catalog():
    from ai_news.sources.seed import SEED_SOURCES
    return {source['key']: source for source in SEED_SOURCES}


def source_label(item, catalog):
    """Use source catalog or explicit metadata; never guess a venue."""
    source = catalog.get(item.get('source'), {})
    name = item.get('source_name') or source.get('publication_name') or source.get('name') or ''
    kind = item.get('publication_type') or source.get('publication_type') or ''
    venue = item.get('venue') or ''
    if kind in {'journal_article', 'conference_proceedings'}:
        label = {'journal_article': 'Journal article', 'conference_proceedings': 'Conference proceedings'}[kind]
        return f'{label} · {venue}' if venue else label
    if (urlsplit(item['url']).hostname or '').lower() in {'arxiv.org', 'www.arxiv.org', 'export.arxiv.org'}:
        return 'Preprint · arXiv'
    if '/releases/' in urlsplit(item['url']).path:
        kind = 'software_release'
    if item.get('source') == 'lesswrong_top' and not kind:
        kind = 'blog_post'
    labels = {'preprint': 'Preprint', 'blog_post': 'Blog post',
              'newsletter_article': 'Newsletter article', 'news_article': 'News article',
              'research_update': 'Research update', 'software_release': 'Software release',
              'podcast': 'Podcast', 'article': 'Article'}
    label = labels.get(kind, 'Article')
    if item.get('source') == 'lesswrong_top' and not name:
        name = 'LessWrong'
    return f'{label} · {name}' if name else label


def _url(value):
    if not isinstance(value, str):
        raise ValueError('article URL missing')
    parsed = urlsplit(value)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise ValueError('article URL must be public http(s)')
    return value


def clean_report(report):
    run_date = date.fromisoformat(report['run_date']).isoformat()
    if report.get('stub_assembled'):
        raise ValueError('fallback edition is not publishable')
    items = []
    for item in report.get('selected_items', []):
        title = str(item.get('title') or '').strip()
        blurb = str(item.get('blurb') or '').strip()
        if not title or not blurb:
            raise ValueError('selected story needs a title and blurb')
        items.append({'title': title, 'url': _url(item.get('url')), 'blurb': blurb,
                      'source': str(item.get('source') or ''),
                      'source_name': str(item.get('source_name') or ''),
                      'publication_type': str(item.get('publication_type') or ''),
                      'venue': str(item.get('venue') or '')})
        if item.get('abstract'):
            items[-1]['abstract'] = str(item['abstract'])
    if not items:
        raise ValueError('empty edition is not publishable')
    catalog = source_catalog()
    # Stable ordering preserves the editor's ranking within each publication type.
    items.sort(key=lambda item: 0 if source_label(item, catalog).startswith('Blog post') else 1)
    return {'run_date': run_date, 'subject': str(report.get('subject') or 'Multi-Agent News'),
            'selected_items': items}


def page(report, archive, *, nested=False):
    e = html.escape
    prefix = '../' if nested else './'
    display = date.fromisoformat(report['run_date']).strftime('%d %B %Y').lstrip('0')
    stories = []
    catalog = source_catalog()
    for i, item in enumerate(report['selected_items'], 1):
        url, title, text = e(_url(item['url']), quote=True), e(item['title']), e(story_text(item))
        stories.append(f'<article class="story"><div class="num">{i:02}</div><div>'
                       f'<p class="label">{e(source_label(item, catalog))}</p><h2><a href="{url}">{title}</a></h2>'
                       f'<p class="body">{text}</p><a class="source" href="{url}">Read the source ↗</a></div></article>')
    archives = ''.join(f'<li><a href="{prefix}editions/{e(x["run_date"])}.html">'
                       f'{e(x["run_date"])} — {e(x["subject"])}</a></li>' for x in archive)
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="description" content="A digest of multi-agent AI research and developments."><link rel="alternate" type="application/rss+xml" title="Multi-Agent News RSS" href="{prefix}feed.xml"><link rel="stylesheet" href="{prefix}site.css"><script src="{prefix}theme.js"></script><title>Multi-Agent News — {e(display)}</title></head><body><div class="wrap"><header class="mast"><a class="brand" href="{prefix}index.html">Multi-Agent News</a><div class="mast-actions"><a class="tag" href="{prefix}feed.xml">Subscribe via RSS ↗</a><button id="theme-toggle" class="theme-toggle" type="button" aria-pressed="false" hidden>Dark mode</button></div></header><main><section class="hero"><div class="eyebrow">{e(display)} · AI-generated edition</div><h1>What happens when<br>agents work together?</h1><p class="lede">Research and developments in multi-agent AI: how agents cooperate, compete, communicate and scale.</p><div class="meta"><span><strong>{len(stories)} stories</strong></span><span>Generated from public sources</span></div></section><div class="intro"><p>THE EDITION</p><p>Research claims are attributed to their authors.</p></div>{''.join(stories)}<section><h2>Past editions</h2><ul>{archives}</ul></section></main><footer><p>A paper abstract is the text of its authors. Other summaries are AI-generated and may contain mistakes. Follow the source links to check the original work.</p><p><a href="{prefix}feed.xml">RSS feed</a> · <a href="https://github.com/one-2/multiagent-news">View the project on GitHub ↗</a></p></footer></div></body></html>'''


def build_feed(archive, base_url):
    from ai_news import config
    rss = ET.Element('rss', {'version': '2.0'})
    channel = ET.SubElement(rss, 'channel')
    for k, v in [('title', 'Multi-Agent News'), ('link', base_url + '/'),
                 ('description', 'Research and developments in multi-agent AI.'), ('language', 'en')]:
        ET.SubElement(channel, k).text = v
    for report in archive:
        url = f"{base_url}/editions/{report['run_date']}.html"
        item = ET.SubElement(channel, 'item')
        ET.SubElement(item, 'title').text = report['subject']
        ET.SubElement(item, 'link').text = url
        ET.SubElement(item, 'guid', {'isPermaLink': 'true'}).text = url
        # run_date is an editorial-timezone day. Its midnight there is never later
        # than the publish run; midnight UTC is, for a morning run east of UTC.
        start = datetime.combine(date.fromisoformat(report['run_date']), datetime.min.time(), tzinfo=config.EDITORIAL_TZ)
        ET.SubElement(item, 'pubDate').text = format_datetime(start.astimezone(timezone.utc), usegmt=True)
        ET.SubElement(item, 'description').text = ''.join(
            f'<h2><a href="{html.escape(_url(story["url"]), quote=True)}">{html.escape(story["title"])}</a></h2>'
            f'<p>{html.escape(story_text(story))}</p>' for story in report['selected_items'])
    return ET.tostring(rss, encoding='utf-8', xml_declaration=True)


def publish(report_path: Path, site: Path, base_url=BASE, fetch=fetch_abstracts):
    report = clean_report(json.loads(report_path.read_text(encoding='utf-8')))
    editions = site / 'editions'
    editions.mkdir(parents=True, exist_ok=True)
    (editions / f"{report['run_date']}.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    archive = sorted((clean_report(json.loads(p.read_text(encoding='utf-8'))) for p in editions.glob('*.json')),
                     key=lambda x: x['run_date'], reverse=True)
    for issue in add_abstracts(archive, fetch):
        (editions / f"{issue['run_date']}.json").write_text(json.dumps(issue, indent=2, ensure_ascii=False), encoding='utf-8')
    for issue in archive:
        (editions / f"{issue['run_date']}.html").write_text(page(issue, archive, nested=True), encoding='utf-8')
    (site / 'index.html').write_text(page(archive[0], archive), encoding='utf-8')
    (site / 'feed.xml').write_bytes(build_feed(archive, base_url.rstrip('/')))
    shutil.copyfile(Path(__file__).with_name('pages_style.css'), site / 'site.css')
    shutil.copyfile(Path(__file__).with_name('pages_theme.js'), site / 'theme.js')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', required=True, type=Path)
    parser.add_argument('--site', required=True, type=Path)
    parser.add_argument('--base-url', default=BASE)
    args = parser.parse_args()
    publish(args.report, args.site, args.base_url)
