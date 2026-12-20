"""Parse Palisade Research's server-rendered dated blog cards."""
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
import re

from ai_news.sources.base import RawItem


class _Cards(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.card = None
        self.section = None
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get('class') or '').split()
        if tag == 'article' and 'blog-post-card' in classes and self.card is None:
            self.card = {'date': attrs.get('data-date'), 'title': '', 'summary': '', 'url': ''}
            return
        if self.card is None:
            return
        if tag == 'h2' and 'blog-post-card__title' in classes:
            self.section = 'title'
        elif tag == 'p' and 'blog-post-card__excerpt' in classes:
            self.section = 'summary'
        elif tag == 'a' and self.section == 'title' and not self.card['url']:
            self.card['url'] = attrs.get('href') or ''

    def handle_endtag(self, tag):
        if self.card is None:
            return
        if tag in ('h2', 'p'):
            self.section = None
        if tag == 'article':
            self.rows.append(self.card)
            self.card = None
            self.section = None

    def handle_data(self, data):
        if self.card is not None and self.section:
            self.card[self.section] += data


def parse_palisade(content: str, *, source_key: str, limit: int = 40):
    parser = _Cards()
    parser.feed(content)
    items, seen = [], set()
    for row in parser.rows:
        try:
            published = datetime.strptime(row['date'], '%Y-%m-%d').replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        url = urljoin('https://palisaderesearch.org/', row['url'])
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.hostname != 'palisaderesearch.org' or not re.fullmatch(r'/blog/[a-z0-9-]+/?', parsed.path) or parsed.query or parsed.fragment:
            continue
        title = ' '.join(row['title'].split())
        if not title or url in seen:
            continue
        seen.add(url)
        items.append(RawItem(url=url, title=title, source_key=source_key, external_id=url,
                             summary=' '.join(row['summary'].split())[:1200] or None,
                             published_at=published))
        if len(items) >= max(1, min(limit, 40)):
            break
    return items
