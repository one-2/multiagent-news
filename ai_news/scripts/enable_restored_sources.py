#!/usr/bin/env python3
"""Explicitly re-enable selected restored sources in an existing database.

Run source seeding first, then pass one or more exact source keys. The database
cannot distinguish past automatic retirement from an operator's manual disable,
so this command never runs automatically and changes only the named rows.
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from ai_news import db  # noqa: E402
from ai_news.models import Source  # noqa: E402

RESTORED_KEYS = frozenset({'apollo', 'palisade', 'hf_papers', 'nvidia_developer', 'transluce'})


async def enable_selected(session, keys):
    keys = set(keys)
    if not keys or not keys <= RESTORED_KEYS:
        raise ValueError('select one or more supported restored source keys')
    rows = (await session.execute(select(Source).where(Source.key.in_(keys)))).scalars().all()
    missing = keys - {row.key for row in rows}
    if missing:
        raise ValueError('source rows missing; run normal source seeding first: ' + ', '.join(sorted(missing)))
    for row in rows:
        row.enabled = True
    return sorted(keys)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('keys', nargs='+', choices=sorted(RESTORED_KEYS))
    args = parser.parse_args()
    db.init_db()
    try:
        async with db.session_scope() as session:
            selected = await enable_selected(session, args.keys)
        print('Enabled: ' + ', '.join(selected))
    finally:
        await db.dispose_db()


if __name__ == '__main__':
    asyncio.run(main())
