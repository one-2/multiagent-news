"""Convert authenticated forwarded-newsletter links into ordinary candidates."""
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_news import config
from ai_news.models import ForwardedNewsletter, ItemStatus
from ai_news.llm.provider import scan_tip_urls
from ai_news.sources.base import resolve_short_urls, strip_tracking_params
from ai_news.pipeline.itemops import get_or_create
from ai_news.sources.rss import apply_prefilter


class _NewsletterAnchors(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            href = dict(attrs).get("href") or ""
            self.current = [href, ""] if href.startswith(("https://", "http://")) else None

    def handle_data(self, data):
        if self.current is not None:
            self.current[1] += data

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            href, text = self.current
            self.links.append((" ".join(text.split())[:150], href[:1000]))
            self.current = None


def _extraction_body(body: str) -> str:
    """Fit readable text and linked headlines into the tip extractor's 8k cap."""
    plain, sep, html = body.partition("\n\n--- HTML version ---\n")
    if not sep:
        return plain
    parser = _NewsletterAnchors()
    parser.feed(html)
    links = []
    for text, url in parser.links:
        if text and len(links) < 30:
            links.append(f"{text}: {url}")
    return plain[:3500] + "\n\nLINKS IN FORWARDED EMAIL:\n" + "\n".join(links)[:4000]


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
    original_urls = {str(x.id): scan_tip_urls(x.subject, unescape(x.body))[:100] for x in pending}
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
                results.append({'item_id': str(item.id), 'created': created})
                created_count += int(created)
        mail.result = {'items': results}
        mail.consumed_at = datetime.now(timezone.utc)
    await session.flush()
    return {'submissions': len(pending), 'items': created_count}
