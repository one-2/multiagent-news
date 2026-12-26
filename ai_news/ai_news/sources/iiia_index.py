"""Parse the dated news cards on IIIA-CSIC's public news index.

Each card is one anchor to ``page?news_id=N`` with the title in ``<h2>``, the
text in ``<article>`` and the date (``15/DEC/2026``) in ``<h6>``. There is no
``<time>`` element, so the generic HTML adapter reads no date.
"""
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlsplit
from ai_news.sources.base import RawItem, strip_html

_BASE = 'https://www.iiia.csic.es/'
_ARTICLE = 'https://www.iiia.csic.es/en-us/news-events/page/?news_id='
_FIELDS = {'h2': 'title', 'article': 'summary', 'h6': 'date'}


class _Cards(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.card = None
        self.field = None
        self.value = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'a' and 'button-plugin-parent' in (attrs.get('class') or '').split():
            self.card = {'url': attrs.get('href') or '', 'title': '', 'summary': '', 'date': ''}
        elif self.card is not None and tag in _FIELDS:
            self.field = _FIELDS[tag]
        elif self.field and tag == 'div':
            # Each field has a short copy and a hidden long copy; read one.
            self.value = (attrs.get('id') or '').startswith('field-short-value-')

    def handle_endtag(self, tag):
        if tag == 'div':
            self.value = False
        elif tag in _FIELDS:
            self.field = None
        elif tag == 'a' and self.card is not None:
            self.rows.append(self.card)
            self.card = None
            self.field = None
            self.value = False

    def handle_data(self, data):
        if self.card is not None and self.field and self.value:
            self.card[self.field] += data


def parse_iiia(content: str, *, source_key: str, limit: int = 20):
    parser = _Cards()
    parser.feed(content)
    items, seen = [], set()
    for row in parser.rows:
        try:
            published = datetime.strptime(row['date'].strip(), '%d/%b/%Y').replace(tzinfo=timezone.utc)
            link = urlsplit(urljoin(_BASE, row['url']))
        except ValueError:
            continue
        news_id = parse_qs(link.query).get('news_id', [''])[0]
        title = ' '.join(row['title'].split())
        if (link.hostname != 'www.iiia.csic.es' or not link.path.rstrip('/').endswith('/news-events/page')
                or not news_id.isdecimal() or not title):
            continue
        url = _ARTICLE + news_id
        if url in seen:
            continue
        seen.add(url)
        summary = strip_html(' '.join(row['summary'].split()), max_len=400)
        items.append(RawItem(url=url, title=title, source_key=source_key, external_id=url,
                             summary=summary or None, published_at=published))
        if len(items) >= max(1, min(limit, 40)):
            break
    return items
