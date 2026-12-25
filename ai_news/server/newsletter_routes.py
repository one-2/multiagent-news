"""Authenticated Mailgun receiving endpoint for forwarded newsletters."""
import hashlib
import logging
from datetime import timezone
from email.utils import parseaddr, parsedate_to_datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_news import config
from ai_news.db import get_session
from ai_news.features import register_feature
from ai_news.models import ForwardedNewsletter
from integuide.email import normalize_email
from server.review_routes import _message_id, _spf_result, _timestamp_fresh, _verify_mailgun_signature

router = APIRouter()
logger = logging.getLogger(__name__)


def _reject(status: int, error: str) -> JSONResponse:
    # Fixed text only: no address or content of the refused mail.
    logger.warning("Newsletter forward refused: %s", error)
    return JSONResponse(status_code=status, content={'ok': False, 'error': error})


def _sent_at(form) -> str | None:
    try:
        sent = parsedate_to_datetime(str(form.get('Date') or form.get('date') or ''))
    except (TypeError, ValueError):
        return None
    return (sent if sent.tzinfo else sent.replace(tzinfo=timezone.utc)).isoformat()


@router.post('/webhooks/newsletter-forwards')
async def receive_newsletter(request: Request, session: AsyncSession = Depends(get_session, scope='function')):
    form = await request.form()
    timestamp = str(form.get('timestamp') or '')
    if not config.MAILGUN_WEBHOOK_SIGNING_KEY or not _verify_mailgun_signature(
        timestamp, str(form.get('token') or ''), str(form.get('signature') or '')
    ) or not _timestamp_fresh(timestamp):
        return _reject(403, 'invalid signature or timestamp')
    envelope = parseaddr(str(form.get('sender') or ''))[1]
    sender = parseaddr(str(form.get('from') or form.get('From') or ''))[1]
    allowed = {normalize_email(x) for x in config.NEWSLETTER_FORWARD_SENDERS if x.strip()}
    if not envelope or not sender or normalize_email(envelope) not in allowed or normalize_email(sender) not in allowed:
        return _reject(403, 'sender not allowed')
    if _spf_result(form) != 'pass':
        return _reject(403, 'SPF must pass')
    subject = str(form.get('subject') or '')[:500]
    plain = str(form.get('body-plain') or '')
    html = str(form.get('body-html') or '')
    # Plain text is readable; the HTML retains links hidden behind anchor text.
    body = plain + ('\n\n--- HTML version ---\n' + html if html else '')
    if not (plain.strip() or html.strip()):
        return _reject(400, 'empty message')
    # Dedupe before truncation; Mailgun retries do not create new work.
    message_id = _message_id(form)
    identity = ('message-id:' + message_id) if message_id else ('content:' + subject + '\0' + body)
    fingerprint = hashlib.sha256((normalize_email(sender) + '\0' + identity).encode()).hexdigest()
    if (await session.execute(select(ForwardedNewsletter.id).where(ForwardedNewsletter.fingerprint == fingerprint))).first():
        return {'ok': True, 'duplicate': True}
    try:
        async with session.begin_nested():
            if len(body) > 100000:
                logger.warning("Newsletter forward cut from %d to 100000 characters", len(body))
            sent_at = _sent_at(form)
            session.add(ForwardedNewsletter(fingerprint=fingerprint, sender=sender[:320],
                                            subject=subject or None, body=body[:100000],
                                            result={'sent_at': sent_at} if sent_at else None))
            await session.flush()
    except IntegrityError:
        return {'ok': True, 'duplicate': True}
    return {'ok': True}


register_feature('newsletter_forwards', router)
