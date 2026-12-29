#!/usr/bin/env python3
"""Replay RSS/HTML source snapshots against an isolated database."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CACHE_DIR = ROOT / "tests" / "fixtures" / "cached_sources"
DEFAULT_KEYS = ("aivillage_blog", "swarmchase")


def source_url(spec) -> str:
    cfg = spec.get("config") or {}
    if str(spec.get("type")) == "hackernews":
        from datetime import datetime, timedelta, timezone
        from types import SimpleNamespace

        from ai_news.sources.hackernews import HackerNewsAdapter

        adapter = HackerNewsAdapter()
        source = SimpleNamespace(config=cfg)
        points, cap = adapter._bounds(source)
        return adapter._search_url(points, datetime.now(timezone.utc) - timedelta(days=3),
                                   adapter._hits_per_page(source, cap))
    return cfg.get("feed_url") or cfg.get("index_url") or spec["url"]


async def load_snapshots(keys, specs, cache_dir, *, refresh):
    from ai_news.sources.base import get_with_retry

    snapshots = {}
    for key in keys:
        path = cache_dir / f"{key}.bin"
        # A scout snapshot is recorded results; --refresh never buys a search.
        if refresh and str(specs[key].get("type")) != "web_search":
            response = await get_with_retry(
                source_url(specs[key]), timeout=20.0, user_agent="multiagent-news-dev/0.1"
            )
            # Replace an existing snapshot only after the download completes.
            with tempfile.NamedTemporaryFile(dir=cache_dir, delete=False) as temp:
                temp_path = Path(temp.name)
                try:
                    temp.write(response.content)
                    temp.close()
                    temp_path.replace(path)
                finally:
                    temp_path.unlink(missing_ok=True)
        snapshots[key] = path.read_bytes()
    return snapshots


def _usage_by_stage(rows) -> list[dict]:
    totals: dict[tuple, dict] = {}
    for row in rows:
        total = totals.setdefault((row.stage, row.model), {
            "stage": row.stage, "model": row.model, "requests": 0,
            "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0})
        total["requests"] += 1
        total["input_tokens"] += row.input_tokens
        total["output_tokens"] += row.output_tokens
        total["cost_usd"] += row.cost_usd
    return [totals[key] for key in sorted(totals)]


async def replay(args, keys, snapshots, specs, database_url):
    from sqlalchemy import select

    from ai_news.db import create_all, dispose_db, init_db, session_scope
    from ai_news.llm.provider import StubProvider, get_provider
    from ai_news.models import Item, ItemStatus, Issue, IssueStatus, LlmUsage, Source
    from ai_news.anomalies import stub_assembled
    from datetime import date
    from ai_news.pipeline.run import run_daily
    from ai_news.sources import github_releases, hackernews, hf_papers, html, rss
    from ai_news.sources.web_search import scout_checks
    from ai_news.sources.rss import scope_rejects
    from ai_news.pipeline import itemops
    from ai_news.pipeline.ingest import source_outcomes
    from datetime import datetime
    from types import SimpleNamespace
    from ai_news.sources.seed import ensure_sources_seeded

    adapter_counts = {}
    original_rss_fetch = rss.RSSAdapter.fetch_new
    original_html_fetch = html.HTMLAdapter.fetch_new
    original_hn_fetch = hackernews.HackerNewsAdapter.fetch_new
    original_hf_fetch = hf_papers.HFPapersAdapter.fetch_new
    original_releases_fetch = github_releases.GitHubReleasesAdapter.fetch_new

    async def measured_fetch(original, adapter, source, since):
        items = await original(adapter, source, since)
        adapter_counts[source.key] = {
            "returned_after_date_filter": len(items),
            "undated": sum(item.published_at is None for item in items),
        }
        return items

    async def measured_rss(adapter, source, since):
        return await measured_fetch(original_rss_fetch, adapter, source, since)

    async def measured_html(adapter, source, since):
        return await measured_fetch(original_html_fetch, adapter, source, since)

    async def measured_hn(adapter, source, since):
        return await measured_fetch(original_hn_fetch, adapter, source, since)

    async def measured_hf(adapter, source, since):
        return await measured_fetch(original_hf_fetch, adapter, source, since)

    async def measured_releases(adapter, source, since):
        return await measured_fetch(original_releases_fetch, adapter, source, since)

    scout_keys = {key for key in keys if str(specs[key].get("type")) == "web_search"}
    scout_rows = {key: json.loads(snapshots[key]) for key in scout_keys}
    pages = {row["url"]: row["page_html"] for rows in scout_rows.values()
             for row in rows if row.get("page_html")}
    responses = {source_url(specs[key]): snapshots[key] for key in keys if key not in scout_keys}

    async def cached_search(query, since, *, max_uses=None, label=None):
        out = []
        for row in scout_rows.get(label, []):
            published = row.get("published_at")
            out.append({**row, "published_at": datetime.fromisoformat(published) if published else None})
        return out

    async def cached_page(url):
        if url not in pages:
            raise RuntimeError("no cached page")
        return pages[url]

    async def cached_hn_get(url, **kwargs):
        if 'hackernews' not in snapshots:
            raise RuntimeError("No Hacker News snapshot")
        return httpx.Response(200, content=snapshots['hackernews'], request=httpx.Request("GET", url))

    async def cached_get(url, **kwargs):
        if url not in responses:
            raise RuntimeError(f"No snapshot for {url}")
        return httpx.Response(200, content=responses[url], request=httpx.Request("GET", url))

    def reject_network(event, arguments):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            raise RuntimeError(f"Network access disabled for cached replay ({event})")

    # The command is a short-lived process. An audit hook covers alternate
    # HTTP clients as well as httpx and is enabled only after explicit refresh.
    if not args.live:
        sys.addaudithook(reject_network)

    init_db(database_url)
    try:
        await create_all()
        async with session_scope() as session:
            await ensure_sources_seeded(session)
            # Rehydrate published editions for cross-day dedup in the isolated
            # database. Only the public, minimal archive is imported.
            history_dir = getattr(args, "history_dir", None)
            seen_urls = set()
            if history_dir:
                from ai_news import config
                for path in sorted(history_dir.glob("*.json"))[-30:]:
                    prior = json.loads(path.read_text(encoding="utf-8"))
                    prior_date = date.fromisoformat(prior["run_date"])
                    if prior_date >= config.editorial_today():
                        continue
                    issue = Issue(run_date=prior_date, status=IssueStatus.SENT,
                                  subject=prior.get("subject") or "Digest")
                    session.add(issue)
                    await session.flush()
                    for position, row in enumerate(prior.get("selected_items", [])):
                        url = row.get("url")
                        if not isinstance(url, str) or not url.startswith(("https://", "http://")) or url in seen_urls:
                            continue
                        seen_urls.add(url)
                        session.add(Item(url=url, title=(row.get("title") or url)[:2000],
                                         # An abstract is third-party text and prompts
                                         # read a blurb as ours: load none.
                                         blurb="" if row.get("abstract") else row.get("blurb") or "",
                                         position=position,
                                         issue_id=issue.id, status=ItemStatus.INCLUDED, categories={}))
                await session.flush()
            sources = (await session.execute(select(Source))).scalars().all()
            for source in sources:
                source.enabled = source.key in keys
            await session.commit()

        provider = get_provider() if args.live else StubProvider()
        scout_checks.clear()
        scope_rejects.clear()
        # Offline, the scout adapter reads the recorded results and pages.
        scout_patches = [] if args.live or not scout_keys else [
            patch("ai_news.llm.provider.get_provider", lambda: SimpleNamespace(search_web=cached_search)),
            patch.object(itemops, "_fetch_page_html", cached_page),
        ]
        for scout_patch in scout_patches:
            scout_patch.start()
        with patch.object(rss, "get_with_retry", cached_get), patch.object(
            html, "get_with_retry", cached_get
        ), patch.object(rss.RSSAdapter, "fetch_new", measured_rss), patch.object(
            html.HTMLAdapter, "fetch_new", measured_html
        ), patch.object(hackernews, "get_with_retry", cached_hn_get), patch.object(
            hackernews.HackerNewsAdapter, "fetch_new", measured_hn
        ), patch.object(github_releases, "get_with_retry", cached_get), patch.object(
            github_releases.GitHubReleasesAdapter, "fetch_new", measured_releases
        ), patch.object(hf_papers, "get_with_retry", cached_get), patch.object(
            hf_papers.HFPapersAdapter, "fetch_new", measured_hf
        ):
            async with session_scope() as session:
                summary = await run_daily(session, provider=provider, dry_run=True)
                rows = (await session.execute(
                    select(Source.key, Item).select_from(Item).outerjoin(Source, Item.source_id == Source.id)
                    .order_by(Item.relevance_score.desc(), Item.url)
                )).all()
                usage = (await session.execute(select(LlmUsage))).scalars().all()
                issue = await session.get(Issue, __import__("uuid").UUID(summary.issue_id)) if summary.issue_id else None
                current = [(key, item) for key, item in rows if issue and item.issue_id == issue.id]
                current.sort(key=lambda pair: pair[1].position if pair[1].position is not None else 99999)
                drafted = (issue.draft_snapshot or {}).get("items", []) if issue else []
                abstracts = {row["url"]: row["abstract"] for row in drafted if row.get("abstract")}
                return {
                    **summary.as_dict(),
                    "source_outcomes": dict(source_outcomes),
                    "scout_checks": list(scout_checks),
                    "scope_rejects": list(scope_rejects),
                    "provider": provider.name,
                    "lookback_days": args.lookback_days,
                    "usage_records": len(usage),
                    "recorded_cost_usd": round(sum(row.cost_usd for row in usage), 6),
                    "stub_assembled": stub_assembled(issue.ops_notes if issue else []),
                    "editor_passed_over": (issue.draft_snapshot or {}).get("passed_over", {}) if issue else {},
                    "ops_notes": issue.ops_notes or [] if issue else [],
                    "sources": {
                        key: {
                            "bytes": len(snapshots[key]),
                            **adapter_counts.get(key, {}),
                            "item_statuses": dict(Counter(
                                str(item.status) for source, item in rows if source == key
                            )),
                        }
                        for key in keys
                    },
                    "selected_items": [
                        {"source": key, "source_name": item.source_label or specs.get(key, {}).get("publication_name") or specs.get(key, {}).get("name", ""),
                         "publication_type": specs.get(key, {}).get("publication_type", ""),
                         "title": item.title, "url": item.url,
                         "published_at": item.published_at.isoformat() if item.published_at else None,
                         "score": item.relevance_score,
                         "blurb": abstracts.get(item.url) or item.blurb,
                         **({"abstract": abstracts[item.url]} if item.url in abstracts else {})}
                        for key, item in current
                    ],
                    "usage_by_stage": _usage_by_stage(usage),
                    # Two reports compare the same inputs only if these match.
                    "manifest": {"snapshots_sha256": {
                        key: hashlib.sha256(snapshots[key]).hexdigest() for key in keys}},
                    "candidates": [
                        {"id": str(item.id), "source": key, "title": item.title, "url": item.url,
                         "published_at": item.published_at.isoformat() if item.published_at else None,
                         "score": item.relevance_score, "reason": item.relevance_reason,
                         "status": str(item.status), "summary": item.summary}
                        for key, item in rows if not item.issue_id or (issue and item.issue_id == issue.id)
                    ],
                }
    finally:
        patch.stopall()
        await dispose_db()


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", default=",".join(DEFAULT_KEYS), help="Comma-separated RSS/HTML source keys")
    parser.add_argument("--cache-dir", type=Path, default=CACHE_DIR)
    parser.add_argument("--history-dir", type=Path, default=None,
                        help="Import prior public editions for deduplication")
    parser.add_argument("--refresh", action="store_true", help="Download and replace the selected snapshots")
    parser.add_argument("--live", action="store_true", help="Use Anthropic for paid scoring and assembly")
    parser.add_argument("--lookback-days", type=int, default=3,
                        help="First-read window. Increase it to audit older snapshots.")
    args = parser.parse_args()
    keys = list(dict.fromkeys(k.strip() for k in args.keys.split(",") if k.strip()))
    if not keys:
        parser.error("--keys must contain at least one source key")
    if not 1 <= args.lookback_days <= 36500:
        parser.error("--lookback-days must be between 1 and 36500")
    if args.live and not os.environ.get("ANTHROPIC_API_KEY"):
        parser.error("--live requires ANTHROPIC_API_KEY")

    # Restrict the replay to the selected sources. These optional stages can
    # contact other sources or buy model calls even during a pipeline dry run.
    os.environ.update(
        MANIFOLD_ENABLED="false", ENGAGEMENT_ENRICH_ENABLED="false",
        AI_FUNDING_ENABLED="false", ROUNDUP_EXTRACT_ENABLED="false",
        FIRST_RUN_LOOKBACK_DAYS=str(args.lookback_days), OPENROUTER_API_KEY="",
    )
    if args.live:
        os.environ.setdefault("AI_DEFAULT_MODEL", "claude-haiku-5-5")
    else:
        os.environ["ANTHROPIC_API_KEY"] = ""

    from ai_news.sources.seed import SEED_SOURCES

    specs = {s["key"]: s for s in SEED_SOURCES
             if str(s["type"]) in ("rss", "html", "hackernews", "web_search")}
    unsupported = [key for key in keys if key not in specs]
    if unsupported:
        parser.error("Unknown or unsupported source: " + ", ".join(unsupported))
    if args.refresh:
        args.cache_dir.mkdir(parents=True, exist_ok=True)
    try:
        snapshots = await load_snapshots(keys, specs, args.cache_dir, refresh=args.refresh)
    except FileNotFoundError as exc:
        parser.error(f"{exc.filename} is missing. Use --refresh to download the selected sources.")

    with tempfile.TemporaryDirectory(prefix="ai-news-cached-") as temp_dir:
        database_url = f"sqlite+aiosqlite:///{Path(temp_dir) / 'run.sqlite'}"
        report = await replay(args, keys, snapshots, specs, database_url)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
