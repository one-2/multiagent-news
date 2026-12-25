import sqlite3
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from ai_news import config, db
from ai_news.anomalies import drain_anomalies
from ai_news.llm.provider import StubProvider, scan_tip_urls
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


async def test_html_only_forward_end_to_end(client, monkeypatch, caplog):
    monkeypatch.setattr(config, 'MAILGUN_WEBHOOK_SIGNING_KEY', 'secret')
    monkeypatch.setattr(config, 'NEWSLETTER_FORWARD_SENDERS', ['hunter@example.com'])
    html = ('<style>a{}</style><p>This week</p>'
            '<a href="https://example.org/multi-agent-paper?utm_source=mail">Agent research</a>'
            '<a href="https://example.org/action/disable_email?token=x">Stop</a>'
            '<a href="https://t.co/abc">Unsubscribe</a>')
    payload = {**_tip_payload(), 'body-plain': '', 'body-html': html,
               'Date': 'Tue, 01 Dec 2026 09:00:00 +1100'}
    for _ in range(2):  # a duplicate delivery
        assert client.post('/webhooks/newsletter-forwards', data=payload).status_code == 200
    looked_up = []

    async def resolve(urls):
        looked_up.extend(urls)
        return {}

    monkeypatch.setattr('ai_news.pipeline.newsletter_forwards.resolve_short_urls', resolve)
    async with db.session_scope() as session:
        result = await process_newsletter_forwards(session, StubProvider())
        (item,) = (await session.execute(select(Item))).scalars().all()
        (mail,) = (await session.execute(select(ForwardedNewsletter))).scalars().all()
        assert result == {'submissions': 1, 'items': 1}
        assert item.url == 'https://example.org/multi-agent-paper'
        assert item.published_at.replace(tzinfo=None).isoformat() == '2026-11-30T22:00:00'
        assert mail.body == '' and not item.maintainer_pick
    assert looked_up == ['https://example.org/multi-agent-paper?utm_source=mail']


async def test_forward_without_candidate_is_visible(session):
    drain_anomalies()
    session.add(ForwardedNewsletter(fingerprint='c' * 64, sender='hunter@example.com',
                                    subject='Cut off', body='no links here'))
    await session.flush()
    await process_newsletter_forwards(session, StubProvider())
    (note,) = drain_anomalies()
    assert 'gave no candidate' in note['message']


def test_html_only_text_reaches_the_extractor():
    from ai_news.pipeline.newsletter_forwards import _extraction_body
    out = _extraction_body('\n\n--- HTML version ---\n<style>p{}</style><p>Swarm  news</p>')
    assert out.startswith('Swarm news\n')


def test_account_links_are_removed_from_plain_text():
    from ai_news.pipeline.newsletter_forwards import _extraction_body
    plain = ('Paper: https://example.org/paper\n'
             'Unsubscribe: https://example.org/unsubscribe?t=X\n'
             'https://example.org/preferences/abc\n'
             'Manage your subscription:\n<https://t.co/abc>\n'
             '[Stop](https://t.co/def)')
    html = '<a href="https://t.co/def">Unsubscribe</a>'
    for body in (plain.replace('[Stop](https://t.co/def)', ''),
                 plain + '\n\n--- HTML version ---\n' + html):
        out = _extraction_body(body)
        assert scan_tip_urls(None, out) == ['https://example.org/paper']


@pytest.mark.parametrize('line', [
    'To unsubscribe, visit https://t.co/x',
    'Click here to unsubscribe: https://t.co/x',
    'Stop these emails (unsubscribe) https://t.co/x',
    'View online https://example.org/v | Unsubscribe https://t.co/x',
    '> Unsubscribe: https://t.co/x',
    'https://example.org/unsubscribe.php?u=1',
])
def test_account_footer_wording_is_removed(line):
    from ai_news.pipeline.newsletter_forwards import _extraction_body
    kept = ['https://example.org/paper'] + (['https://example.org/v'] if '/v ' in line else [])
    html_only = ('\n\n--- HTML version ---\n<p>Why readers unsubscribe</p>'
                 + ''.join(f'<p>{x}</p>' for x in ('https://example.org/paper', line)))
    for body in (f'https://example.org/paper\n{line}', html_only):
        assert scan_tip_urls(None, _extraction_body(body)) == kept


@pytest.mark.parametrize('footer', [
    '<a href="{u}">Click here to unsubscribe</a>',
    'To unsubscribe, <a href="{u}">click here</a>.',
    'Unsubscribe <a href="{u}">here</a>',
    'you may unsubscribe by <a href="{u}">clicking here</a>',
    '<a href="{u}">Click here</a> to unsubscribe.',
])
def test_account_html_links_are_removed(footer):
    from ai_news.pipeline.newsletter_forwards import _extraction_body
    html = ('<p><a href="https://example.org/paper">Agent research</a></p><p>'
            + footer.format(u='https://t.co/x') + '</p>')
    for plain in ('', 'https://example.org/paper'):
        out = _extraction_body(f'{plain}\n\n--- HTML version ---\n{html}')
        assert 'https://t.co/x' not in out
        assert 'Agent research: https://example.org/paper' in out
