"""General web-search adapter — the 'anything the source list missed' agent.

Delegates to the LLM provider's web search. With a live Anthropic key this uses
Claude's server-side web_search tool to surface recent AI capability/safety
news; under the stub provider (the test suite) it returns nothing, so the rest
of the pipeline still runs without network.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections import deque
from datetime import datetime
from typing import TYPE_CHECKING

from ai_news import config
from ai_news.anomalies import note_anomaly
from ai_news.sources.base import (
    RawItem,
    SourceAdapter,
    exc_text,
    filter_since,
    parse_status_url,
    source_adapter,
)

if TYPE_CHECKING:
    from ai_news.models import Source

logger = logging.getLogger(__name__)

# Every checked scout candidate, accepted or rejected, for run reports.
scout_checks: deque[dict] = deque(maxlen=1000)


async def _check_link(item: RawItem) -> str:
    """Replace the model's words with the page's own. Returns the outcome."""
    import httpx

    from ai_news.pipeline.itemops import (
        _fetch_page_html, _fetchable_page_url, _page_quote_text,
    )
    from ai_news.sources.html import _article_metadata

    if parse_status_url(item.url):
        item.summary = None  # the X lookup reads the post later
        return "x_post_unchecked"
    if not _fetchable_page_url(item.url):
        return "rejected_refused_url"
    try:
        page = await _fetch_page_html(item.url)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (404, 410):
            return "rejected_dead_link"
        item.summary = None
        return "unverified"
    except Exception as exc:
        logger.info("Could not read scout link %s: %s", item.url, exc_text(exc))
        item.summary = None
        return "unverified"
    title, description = _page_quote_text(page, title_fallback=True)
    item.title = title or item.title
    item.summary = description or None
    item.published_at = _article_metadata(page)[0] or item.published_at
    return "verified" if description else "no_page_summary"


def _record(key: str, item: RawItem, outcome: str, reported: datetime | None) -> None:
    scout_checks.append({
        "source": key, "url": item.url, "title": item.title, "outcome": outcome,
        "reported_date": reported.isoformat() if reported else None,
        "published_at": item.published_at.isoformat() if item.published_at else None,
    })


async def _verify(items: list[RawItem], key: str, since: datetime | None) -> list[RawItem]:
    sem = asyncio.Semaphore(4)

    async def one(item):
        reported = item.published_at
        async with sem:
            outcome = await _check_link(item)
        # The page's own date can show that a result is stale.
        if not outcome.startswith("rejected") and not filter_since([item], since):
            outcome = "rejected_stale"
        _record(key, item, outcome, reported)
        return outcome, item

    checked = await asyncio.gather(*(one(i) for i in items))
    bad = sum(o in ("rejected_dead_link", "rejected_refused_url") for o, _ in checked)
    if bad:
        note_anomaly("fetch", f"web scout {key}: {bad} dead or refused link(s) rejected")
    return [item for outcome, item in checked if not outcome.startswith("rejected")]


@source_adapter
class WebSearchAdapter(SourceAdapter):
    type = "web_search"

    async def fetch_new(self, source: "Source", since: datetime | None) -> list[RawItem]:
        # Lazy import to avoid a hard dependency cycle (llm imports nothing here).
        from ai_news.llm.provider import get_provider

        provider = get_provider()
        cfg = source.config or {}
        query = cfg.get(
            "query",
            "latest AI developments relevant to AI capabilities, safety, and governance",
        )
        # Per-row search-breadth override: the scoped single-org rows set
        # config["max_uses"] (a smaller-than-general budget sized in seed.py,
        # where the 20260209 filtering-overhead history lives); the general
        # scout omits it and gets the full WEB_SEARCH_MAX_USES budget. `is not None`, not
        # truthiness — a configured 0 means "don't search this row at all",
        # never "fall back to the full default budget".
        try:
            max_uses = int(cfg["max_uses"]) if cfg.get("max_uses") is not None else None
        except (TypeError, ValueError):
            max_uses = None
        if max_uses is not None and max_uses <= 0:
            logger.info(
                "web_search source %s has max_uses=%d — skipping the search",
                source.key, max_uses,
            )
            return []
        try:
            # label: the source key rides into the provider's anomaly notes so
            # a zeroed scout is attributable ("which coverage went thin") in
            # the preview's OPERATIONAL NOTES — the provider can't know it,
            # and this adapter can't tell a failure from an empty search.
            results = await provider.search_web(
                query=query, since=since, max_uses=max_uses, label=source.key
            )
        except Exception as exc:  # never let search break a run
            logger.warning("web_search failed: %s", exc_text(exc))
            key = re.sub(r"[^a-zA-Z0-9_.-]", "?", str(source.key))[:80]
            note_anomaly("fetch", f"web scout {key} failed: {type(exc).__name__}")
            return []

        items: list[RawItem] = []
        for r in results:
            if not isinstance(r, dict):
                continue
            url = r.get("url")
            title = r.get("title")
            url = url.strip() if isinstance(url, str) else ""
            title = title.strip() if isinstance(title, str) else ""
            if not url or not title:
                continue
            published_at = r.get("published_at")
            if not isinstance(published_at, datetime):
                published_at = None
            source_name = r.get("source_name")
            author = r.get("author")
            summary = r.get("summary")
            items.append(
                RawItem(
                    url=url,
                    title=title,
                    source_key=source.key,
                    # The model's per-result publisher — credits the individual
                    # lab/outlet instead of this (possibly grouped) scout's name.
                    source_label=source_name if isinstance(source_name, str) else None,
                    author=author if isinstance(author, str) else None,
                    summary=summary if isinstance(summary, str) else None,
                    published_at=published_at,
                )
            )
        # Filter provably-stale items FIRST, then cap — capping before filtering
        # could spend the cap on stale items the model put ahead of fresh ones,
        # shrinking the fresh yield. The recency prompt in ``search_web`` is the
        # first line of defence; this is the in-code backstop (undated items are
        # kept, mirroring the RSS/X adapters — the model isn't reliable about
        # dates and ingest's global URL-dedup catches repeats).
        # The cap is the provider's: the Luna scout reads wider and keeps more
        # (SCOUT_OPENROUTER_MAX_RESULTS) than the Claude one (WEB_SEARCH_MAX_RESULTS).
        cap = getattr(provider, "scout_result_cap", None)
        limit = cap() if cap else config.WEB_SEARCH_MAX_RESULTS
        fresh = filter_since(items, since)
        key = re.sub(r"[^a-zA-Z0-9_.-]", "?", str(source.key))[:80]
        fresh_ids = {id(i) for i in fresh}
        for item in items:
            if id(item) not in fresh_ids:
                _record(key, item, "rejected_stale", item.published_at)
        for item in fresh[limit:]:
            _record(key, item, "rejected_over_cap", item.published_at)
        items = fresh[:limit]
        if config.SCOUT_VERIFY_URLS:
            items = await _verify(items, key, since)
        return items
