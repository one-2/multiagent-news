"""Parse dated research cards on Transluce's public research index."""
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from ai_news.sources.base import RawItem


class _Cards(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.card = None
        self.title = False
        self.date = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'article' and self.card is None:
            self.card = {'title': '', 'date': '', 'url': ''}
        elif self.card is not None:
            if tag == 'h3':
                self.title = True
            elif tag == 'span' and 'whitespace-nowrap' in (attrs.get('class') or '').split():
                self.date = True
            elif tag == 'a' and self.title and not self.card['url']:
                self.card['url'] = attrs.get('href') or ''

    def handle_endtag(self, tag):
        if self.card is None:
            return
        if tag == 'h3': self.title = False
        if tag == 'span': self.date = False
        if tag == 'article':
            self.rows.append(self.card)
            self.card = None

    def handle_data(self, data):
        if self.card is not None:
            if self.title: self.card['title'] += data
            if self.date: self.card['date'] += data


def parse_transluce(content: str, *, source_key: str, limit: int = 40):
    parser = _Cards()
    parser.feed(content)
    items, seen = [], set()
    for row in parser.rows:
        try:
            published = datetime.strptime(row['date'].strip(), '%b %d, %Y').replace(tzinfo=timezone.utc)
            url = urljoin('https://transluce.org/', row['url'])
            parsed = urlsplit(url)
        except (ValueError, TypeError):
            continue
        title = ' '.join(row['title'].split())
        if parsed.scheme != 'https' or parsed.hostname != 'transluce.org' or parsed.query or parsed.fragment or parsed.path in ('', '/') or not title or url in seen:
            continue
        seen.add(url)
        items.append(RawItem(url=url, title=title, source_key=source_key, external_id=url, published_at=published))
        if len(items) >= max(1, min(limit, 40)):
            break
    return items
