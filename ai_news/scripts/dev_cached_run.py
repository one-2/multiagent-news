#!/usr/bin/env python3
"""Cheap dev/test harness: cache a few sources locally and run the pipeline on them.

Usage:
  python scripts/dev_cached_run.py                  # stub LLM, 3 cached sources, SQLite
  python scripts/dev_cached_run.py --refresh        # re-fetch & cache the 3 sources
  python scripts/dev_cached_run.py --live           # use real ANTHROPIC_API_KEY (Haiku)
  python scripts/dev_cached_run.py --keys a,b,c     # pick specific source keys
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CACHE_DIR = ROOT / "tests" / "fixtures" / "cached_sources"
DEFAULT_KEYS = ["aivillage_blog", "swarmchase", "las_papers"]


async def _fetch_and_cache(keys: list[str], refresh: bool) -> dict[str, bytes]:
    from ai_news.sources.base import get_with_retry
    from ai_news.sources.seed import SEED_SOURCES

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    by_key = {s["key"]: s for s in SEED_SOURCES}
    cached: dict[str, bytes] = {}
    for key in keys:
        spec = by_key.get(key)
        if not spec:
            print(f"[warn] unknown source key: {key}")
            continue
        cache_file = CACHE_DIR / f"{key}.bin"
        if cache_file.exists() and not refresh:
            cached[key] = cache_file.read_bytes()
            continue
        url = (spec.get("config") or {}).get("feed_url") or spec.get("url")
        if not url:
            continue
        print(f"[fetch] {key} <- {url}")
        resp = await get_with_retry(url, timeout=20.0, user_agent="multiagent-news-dev/0.1")
        cache_file.write_bytes(resp.content)
        cached[key] = resp.content
    return cached


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keys", default=",".join(DEFAULT_KEYS), help="Comma-separated source keys (default: 3)")
    parser.add_argument("--refresh", action="store_true", help="Re-fetch from network and update cache")
    parser.add_argument("--live", action="store_true", help="Use live Anthropic API (defaults to StubProvider)")
    args = parser.parse_args()

    keys = [k.strip() for k in args.keys.split(",") if k.strip()][:3]
    if not args.live:
        os.environ["ANTHROPIC_API_KEY"] = ""
    else:
        os.environ.setdefault("AI_DEFAULT_MODEL", "claude-haiku-5-5")

    db_path = CACHE_DIR / "dev_run.sqlite"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path}"

    cached = await _fetch_and_cache(keys, refresh=args.refresh)
    print(f"[cache] loaded {len(cached)} source(s): {list(cached.keys())}")

    from ai_news.db import create_all, init_db, session_scope
    from ai_news.models import Source
    from ai_news.pipeline.run import run_daily
    from ai_news.sources.seed import ensure_sources_seeded
    from sqlalchemy import select

    init_db(os.environ["DATABASE_URL"])
    await create_all()
    async with session_scope() as session:
        await ensure_sources_seeded(session)
        sources = (await session.execute(select(Source))).scalars().all()
        for src in sources:
            src.enabled = src.key in keys
        await session.commit()

    async with session_scope() as session:
        summary = await run_daily(session, dry_run=True)
        print(json.dumps(summary.as_dict(), indent=2))


if __name__ == "__main__":
    asyncio.run(main())
