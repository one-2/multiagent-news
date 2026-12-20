"""Extract dated publications from Apollo Research's server-rendered list."""
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
import re

from ai_news.sources.base import RawItem


class _ResearchCards(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.div_depth = 0
        self.field = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get('class') or '').split()
        if self.row is None:
            if tag == 'div' and 'fidings_card' in classes and 'w-dyn-item' in classes:
                self.row = {'date': '', 'title': '', 'url': ''}
                self.div_depth = 1
            return
        if tag == 'div':
            self.div_depth += 1
        elif tag == 'p':
            if attrs.get('fs-cmsfilter-field') == 'name':
                self.field = 'title'
            elif 'text-size-small' in classes and 'text-color-secondary' in classes and not self.row['date']:
                self.field = 'date'
        elif tag == 'a' and 'press_link-full' in classes:
            self.row['url'] = attrs.get('href') or ''

    def handle_endtag(self, tag):
        if self.row is None:
            return
        if tag == 'p':
            self.field = None
        elif tag == 'div':
            self.div_depth -= 1
            if self.div_depth == 0:
                self.rows.append(self.row)
                self.row = None
                self.field = None

    def handle_data(self, data):
        if self.row is not None and self.field:
            self.row[self.field] += data


def parse_apollo(content: str, *, source_key: str, limit: int = 40):
    parser = _ResearchCards()
    parser.feed(content)
    items, seen = [], set()
    for row in parser.rows:
        try:
            published = datetime.strptime(' '.join(row['date'].split()), '%d %B %Y').replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        url = urljoin('https://www.apolloresearch.ai/', row['url'])
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.hostname != 'www.apolloresearch.ai' or not re.fullmatch(r'/(?:science|research|blog|monitoring)/[a-z0-9-]+/?', parsed.path) or parsed.query or parsed.fragment:
            continue
        title = ' '.join(row['title'].split())
        if not title or url in seen:
            continue
        seen.add(url)
        items.append(RawItem(url=url, title=title, source_key=source_key, external_id=url,
                             published_at=published))
        if len(items) >= max(1, min(limit, 40)):
            break
    return items
