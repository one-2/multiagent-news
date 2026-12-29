"""On-disk outbox for LLM usage records: one JSON file per record.

A record is written here before it goes to the database, and deleted only after
the transaction that holds its row commits. A rollback or a crash leaves the
file, and the next flush writes it again. The record ``id`` is the primary key
of the row, so a replay never bills a call twice. A record that cannot be
written to disk stays in memory until its row commits; it does not survive the
process.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import uuid
from datetime import date
from pathlib import Path

from ai_news import config

logger = logging.getLogger(__name__)

# Records whose disk write failed, by (database URL, record id).
_unstored: dict[tuple[str, str], dict] = {}


def directory(database_url: str) -> Path:
    """One outbox per database, so a replay never lands in another ledger."""
    name = hashlib.sha256(database_url.encode()).hexdigest()[:12]
    return Path(config.LLM_USAGE_OUTBOX_DIR) / name


def put(record: dict, database_url: str) -> bool:
    """Give ``record`` an ``id`` and store it. False if the disk write failed."""
    record.setdefault("id", uuid.uuid4())
    try:
        folder = directory(database_url)
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / f"{record['id']}.tmp"
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(record, fh, default=str)
            fh.flush()
            os.fsync(fh.fileno())
        tmp.replace(tmp.with_suffix(".json"))
    except Exception:
        logger.exception("could not journal an LLM usage record (continuing)")
        _unstored[database_url, str(record["id"])] = dict(record)
        return False
    _unstored.pop((database_url, str(record["id"])), None)
    return True


def pending(database_url: str) -> list[dict]:
    """Records not yet confirmed as committed."""
    records = []
    for path in sorted(directory(database_url).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            record["id"] = uuid.UUID(record["id"])
            if "run_date" in record:
                record["run_date"] = date.fromisoformat(record["run_date"])
        except FileNotFoundError:
            continue  # another process just acknowledged it
        except Exception:
            logger.exception("unreadable usage record %s; set aside", path.name)
            path.replace(path.with_suffix(".bad"))
            continue
        records.append(record)
    records.extend(dict(r) for (url, _), r in list(_unstored.items()) if url == database_url)
    return records


def discard(record_id: str, database_url: str) -> None:
    _unstored.pop((database_url, str(record_id)), None)
    try:
        (directory(database_url) / f"{record_id}.json").unlink(missing_ok=True)
    except OSError:
        logger.exception("could not remove a journalled usage record")
