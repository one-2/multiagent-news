"""Convert authenticated forwarded-newsletter links into ordinary candidates."""
import logging
import re
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_news import config
from ai_news.anomalies import note_anomaly
from ai_news.models import ForwardedNewsletter, ItemStatus
from ai_news.llm.provider import _TIP_URL_RE, scan_tip_urls
from ai_news.sources.base import resolve_short_urls, strip_tracking_params
from ai_news.pipeline.itemops import get_or_create
from ai_news.sources.rss import apply_prefilter


logger = logging.getLogger(__name__)

# Account links of a subscription. A lookup of one could unsubscribe or confirm,
# so they are never resolved and never candidates.
_ACCOUNT_PATH = re.compile(
    r"/(?:unsubscribe|optout|opt-out|disable_email|preferences|manage|settings)(?:\.\w+)?(?:/|$)", re.I)
_ACCOUNT_TEXT = re.compile(
    r"^(?:unsubscribe|opt out|manage (?:your )?(?:subscription|preferences)"
    r"|(?:email |update (?:your )?)preferences|confirm (?:your )?(?:email|subscription))\b", re.I)


# The same wording inside a line of text, before a link.
_ACCOUNT_WORDS = re.compile(
    r"\b(?:unsubscribe|opt[ -]?out|manage (?:your )?(?:subscription|preferences)"
    r"|(?:email |update (?:your )?)preferences|confirm (?:your )?(?:email|subscription))\b", re.I)
_BLOCK_TAGS = {"br", "p", "div", "li", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6"}


def _is_account_url(url: str) -> bool:
    try:
        return bool(_ACCOUNT_PATH.search(urlsplit(url).path))
    except ValueError:
        return True


_HERE_TEXT = {"here", "click here", "clicking here", "this link"}


class _NewsletterAnchors(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.link_blocks = []  # per link, the number of its block in ``text``
        self.current = None
        self.text = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("style", "script"):
            self.hidden += 1
        if tag.lower() in _BLOCK_TAGS:
            self.text.append("\n")
        if tag.lower() == "a":
            href = dict(attrs).get("href") or ""
            self.current = [href, ""] if href.startswith(("https://", "http://")) else None

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.text.append(" ".join(data.split()))
        if self.current is not None:
            self.current[1] += data

    def visible_text(self) -> str:
        """One line per HTML block."""
        lines = (" ".join(line.split()) for line in " ".join(self.text).split("\n"))
        return "\n".join(line for line in lines if line)

    def handle_endtag(self, tag):
        if tag.lower() in _BLOCK_TAGS:
            self.text.append("\n")
        if tag.lower() in ("style", "script") and self.hidden:
            self.hidden -= 1
        if tag.lower() == "a" and self.current is not None:
            href, text = self.current
            self.links.append((" ".join(text.split())[:150], href[:1000]))
            self.link_blocks.append(self.text.count("\n"))
            self.current = None


def _account_links(body: str) -> set[str]:
    """Account links by path, HTML anchor text or plain-text label."""
    plain, _, html = body.partition("\n\n--- HTML version ---\n")
    parser = _NewsletterAnchors()
    parser.feed(html)
    blocks = " ".join(parser.text).split("\n")
    found = set()
    for (text, url), block in zip(parser.links, parser.link_blocks):
        if (_ACCOUNT_TEXT.match(text)
                or len(text.split()) <= 6 and _ACCOUNT_WORDS.search(text)
                or text.strip(" .,:!>").lower() in _HERE_TEXT
                and _ACCOUNT_WORDS.search(blocks[block])):
            found.add(url)
    label = False  # the line before is an account label without its own link
    for line in f"{plain}\n{parser.visible_text()}".splitlines():
        if not line.strip():
            continue
        line = unescape(line)
        before, end = "", 0  # the line's words up to the link, without other links
        urls = list(_TIP_URL_RE.finditer(line))
        for url in urls:
            before += line[end:url.start()]
            end = url.end()
            if label or _ACCOUNT_WORDS.search(before):
                found.add(url[0].rstrip(".,;:!?"))
        words = line.strip().lstrip("*-|[(<> \t")
        label = not urls and bool(_ACCOUNT_TEXT.match(words) or (
            line.rstrip().endswith(":") and _ACCOUNT_WORDS.search(words)))
    found.update(url for url in scan_tip_urls(None, unescape(body)) if _is_account_url(url))
    return found


def _published_at(mail: ForwardedNewsletter) -> datetime:
    """The mail's ``Date`` header, else the arrival time; never after arrival."""
    received = mail.received_at or datetime.now(timezone.utc)
    if received.tzinfo is None:
        received = received.replace(tzinfo=timezone.utc)
    try:
        sent = datetime.fromisoformat((mail.result or {})["sent_at"])
        return min(sent, received).astimezone(timezone.utc)
    except (KeyError, TypeError, ValueError):
        return received


def _extraction_body(body: str) -> str:
    """Fit readable text and linked headlines into the tip extractor's 8k cap."""
    plain, sep, html = body.partition("\n\n--- HTML version ---\n")
    skip = _account_links(body)

    def drop(match):
        url = unescape(match[0]).rstrip(".,;:!?")
        return "" if url in skip or _is_account_url(url) else match[0]

    if not sep:
        return _TIP_URL_RE.sub(drop, plain)
    parser = _NewsletterAnchors()
    parser.feed(html)
    links = []
    for text, url in parser.links:
        if text and len(links) < 30 and url not in skip and not _is_account_url(url):
            links.append(f"{text}: {url}")
    if not plain.strip():  # HTML-only mail: its visible text is the newsletter
        plain = parser.visible_text()
    return _TIP_URL_RE.sub(drop, plain)[:3500] + "\n\nLINKS IN FORWARDED EMAIL:\n" + "\n".join(links)[:4000]


async def process_newsletter_forwards(session: AsyncSession, provider) -> dict:
    pending = (await session.execute(
        select(ForwardedNewsletter).where(ForwardedNewsletter.consumed_at.is_(None))
        .order_by(ForwardedNewsletter.received_at).limit(config.NEWSLETTER_FORWARD_MAX_PER_RUN)
    )).scalars().all()
    if not pending:
        return {'submissions': 0, 'items': 0}
    submissions = [{'id': str(x.id), 'sender': x.sender, 'subject': x.subject or '', 'body': _extraction_body(x.body)}
                   for x in pending]
    # Verify the extractor's URLs against the actual message and known
    # shortener destinations; the model cannot invent a source link.
    original_urls = {}
    for x in pending:
        skip = _account_links(x.body)
        original_urls[str(x.id)] = [
            url for url in scan_tip_urls(x.subject, unescape(x.body))
            if url not in skip and not _is_account_url(url)][:100]
    all_urls = list(dict.fromkeys(url for urls in original_urls.values() for url in urls))
    # Limit redirect lookups across all submissions in one run.
    resolved = await resolve_short_urls(all_urls[:50])
    extracts = await provider.extract_tips(submissions)
    by_id = {}
    for item in extracts:
        by_id.setdefault(item.submission_id, []).append(item)
    created_count = 0
    for mail in pending:
        results = []
        allowed_urls = {
            strip_tracking_params(url)
            for raw in original_urls[str(mail.id)]
            for url in (raw, resolved.get(raw, raw))
        }
        for entry in by_id.get(str(mail.id), [])[:config.TIPS_MAX_LINKS]:
            if strip_tracking_params(entry.url) not in allowed_urls:
                continue
            if not apply_prefilter([entry], {'multiagent_prefilter': 'strict'}):
                continue
            item, created = await get_or_create(
                session, url=entry.url, title=entry.title, summary=entry.summary,
                source_name=entry.source_name, provider=provider, score=False, status=ItemStatus.NEW,
            )
            if item is not None:
                if created:
                    item.published_at = _published_at(mail)
                results.append({'item_id': str(item.id), 'created': created})
                created_count += int(created)
        mail.result = {'items': results}
        mail.consumed_at = datetime.now(timezone.utc)
        # The subscription text is not needed again; the row stays for dedup.
        mail.body = ""
        if not results:
            logger.warning("Forwarded newsletter %s gave no candidate", mail.id)
            note_anomaly("pipeline", "a forwarded newsletter gave no candidate — "
                         "check that the forward is complete")
    await session.flush()
    return {'submissions': len(pending), 'items': created_count}
