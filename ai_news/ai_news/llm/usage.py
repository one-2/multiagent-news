"""Persist the provider's LLM cost ledger to ``llm_usage``.

The provider is session-free by design (a process-global singleton), so it
accumulates usage records in memory (``ClaudeProvider._note_usage``) and the
pipeline drains them here at its commit points — the end of the daily run and
the finalize/revise path. Each record is also journalled on disk
(``ai_news.llm.outbox``) until its row is committed, so a rolled-back or killed
run does not lose spend. Best-effort like every telemetry write: a flush
failure is logged, never allowed to abort a run. The stub provider has no
ledger (``drain_usage`` absent).
"""

from __future__ import annotations

import logging

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_news import db
from ai_news.llm import outbox
from ai_news.models import LlmUsage

logger = logging.getLogger(__name__)

_AWAITING = "llm_usage_awaiting_commit"


def _acknowledge_on_commit(session: AsyncSession, database_url: str, ids: set) -> None:
    """Delete the journal files only when the OUTER transaction commits."""
    sync = session.sync_session
    if _AWAITING not in sync.info:
        awaiting = sync.info[_AWAITING] = set()

        def committed(s):
            if not s.in_nested_transaction():  # a released savepoint is not durable
                for url, record_id in awaiting:
                    outbox.discard(record_id, url)
                awaiting.clear()

        def rolled_back(s, _previous):
            # Any rollback may have dropped our rows: keep the files and replay.
            awaiting.clear()

        event.listen(sync, "after_commit", committed)
        event.listen(sync, "after_soft_rollback", rolled_back)
    sync.info[_AWAITING].update((database_url, i) for i in ids)


async def flush_llm_usage(session: AsyncSession, provider) -> int:
    """Write drained and journalled usage into the session. Returns rows added.

    The caller commits. Until it does, the records stay in the journal.
    """
    drain = getattr(provider, "drain_usage", None)
    url = db.database_url()
    records = {}
    for record in drain() if drain is not None else []:
        outbox.put(record, url)  # no-op rewrite if the provider journalled it
        records[record["id"]] = record
    for record in outbox.pending(url):
        records.setdefault(record["id"], record)
    if not records:
        return 0

    try:
        known = set((await session.execute(
            select(LlmUsage.id).where(LlmUsage.id.in_(list(records)))
        )).scalars())
    except Exception:
        logger.exception("could not read the LLM ledger; records stay journalled")
        return 0
    written, confirmed = 0, set(known)
    for record_id, record in records.items():
        if record_id in known:
            continue
        try:
            row = LlmUsage(**record)
        except TypeError:
            logger.exception("malformed LLM usage record; dropping it")
            outbox.discard(record_id, url)
            continue
        try:
            # SAVEPOINT: a bad row (or a concurrent replay of the same id) must
            # roll back only this write, never the run's real work.
            async with session.begin_nested():
                session.add(row)
        except Exception:
            logger.exception("failed to persist an LLM usage record; it stays journalled")
            continue
        confirmed.add(record_id)
        written += 1
    # Registered after the savepoints: a failed one must not clear the others.
    _acknowledge_on_commit(session, url, confirmed)
    if written:
        logger.info("recorded %d LLM usage row(s)", written)
    return written
