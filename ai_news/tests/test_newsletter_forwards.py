import sqlite3
from datetime import datetime, timezone

from sqlalchemy import select

from ai_news import config
from ai_news.llm.provider import StubProvider
from ai_news.models import ForwardedNewsletter, Item, ItemStatus
from ai_news.pipeline.newsletter_forwards import process_newsletter_forwards
from tests.test_tips import _tip_payload


def count(db, table):
    with sqlite3.connect(db) as con:
        return con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]


def test_signed_allowed_forward_and_retry_are_stored_once(client, tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'MAILGUN_WEBHOOK_SIGNING_KEY', 'secret')
    monkeypatch.setattr(config, 'NEWSLETTER_FORWARD_SENDERS', ['hunter@example.com'])
    payload = _tip_payload()
    assert client.post('/webhooks/newsletter-forwards', data=payload).status_code == 200
    assert client.post('/webhooks/newsletter-forwards', data=payload).json()['duplicate']
    assert count(tmp_path / 'test.db', 'forwarded_newsletters') == 1


def test_forward_fails_closed_for_bad_sender_spf_and_signature(client, tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'MAILGUN_WEBHOOK_SIGNING_KEY', 'secret')
    monkeypatch.setattr(config, 'NEWSLETTER_FORWARD_SENDERS', ['hunter@example.com'])
    for payload in (_tip_payload(sender='other@example.com'), _tip_payload(spf='Fail'),
                    {**_tip_payload(), 'signature': 'wrong'}):
        assert client.post('/webhooks/newsletter-forwards', data=payload).status_code == 403
    assert count(tmp_path / 'test.db', 'forwarded_newsletters') == 0


async def test_forward_creates_normally_scored_candidate_once(session):
    row = ForwardedNewsletter(fingerprint='a' * 64, sender='hunter@example.com',
                              subject='Newsletter', body='https://example.com/multi-agent-research')
    session.add(row)
    await session.flush()
    result = await process_newsletter_forwards(session, StubProvider())
    (item,) = (await session.execute(select(Item))).scalars().all()
    assert result == {'submissions': 1, 'items': 1}
    assert item.status == ItemStatus.NEW and not item.maintainer_pick
    assert item.relevance_score is None and row.consumed_at is not None
    assert await process_newsletter_forwards(session, StubProvider()) == {'submissions': 0, 'items': 0}


async def test_forward_does_not_accept_invented_links(session):
    from ai_news.llm.provider import TipExtract

    row = ForwardedNewsletter(fingerprint='b' * 64, sender='hunter@example.com',
                              subject='News', body='https://example.com/real')
    session.add(row)
    await session.flush()

    class InventedLinkProvider(StubProvider):
        async def extract_tips(self, submissions):
            return [TipExtract(submission_id=submissions[0]['id'],
                               url='https://example.net/invented', title='Invented')]

    result = await process_newsletter_forwards(session, InventedLinkProvider())
    assert result['items'] == 0
    assert (await session.execute(select(Item))).scalars().all() == []


def test_html_anchor_links_are_available_to_extractor_with_long_plain_text():
    from ai_news.pipeline.newsletter_forwards import _extraction_body
    body = ('text ' * 2000 + '\n\n--- HTML version ---\n'
            '<a href="https://example.org/paper?utm_source=mail">Agent research</a>')
    extracted = _extraction_body(body)
    assert len(extracted) < 8000
    assert 'Agent research: https://example.org/paper?utm_source=mail' in extracted
