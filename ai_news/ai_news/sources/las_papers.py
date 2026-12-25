"""Individual papers from Gigascale-Labs/las-new-papers ``data/<date>.json``.

One item per retained paper, linked to arXiv. The scraper rewrites a day file
when it retries an empty day, so every run reads the last ``_WINDOW_DAYS``
files again, whatever the cursor says. The ingest URL dedup drops repeats.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, timedelta, timezone

import httpx

from ai_news.anomalies import note_anomaly
from ai_news.sources.base import (
    RawItem, SourceAdapter, get_with_retry, source_adapter, to_utc,
)

logger = logging.getLogger(__name__)

_ID = re.compile(r"^(\d{4}\.\d{4,5})(?:v\d+)?$")
_WINDOW_DAYS = 5

# "Many agents that interact": swarms, agent societies, agent markets and
# commercial agents. Plural "AI/LLM agents" counts; one agent does not.
# Measured with scripts/eval_las_papers.py.
_AI = r"(?:AI|LLM|generative|autonomous|language[- ]model|trading|coding|personal)"
LARGE_SCALE = re.compile("|".join((
    r"\bswarms?\b",
    r"\bmulti-?agent (?:LLM|AI)",
    r"\bLLM(?:-based)? multi-?agent",
    rf"\b{_AI}[- ]agents\b",
    r"\bagent[- ](?:society|societies|populations?|collectives?|market|economy|networks?|arena)\b",
    r"\b(?:society|societies|populations?|collectives?|economy|market) of (?:\w+ )?agents\b",
    r"\bpopulations? of (?:\w+ ){0,2}agents\b",
    r"\bLLM societ",
    r"\bagentic (?:commerce|web|economy|market)",
    r"\bgenerative (?:\w+ )?simulat",
    r"\bsynthetic[- ]population",
    r"\bgenerative agent",
    r"\b(?:AI|LLM) twins?\b",
    r"\bLLM personas\b",
)), re.IGNORECASE)


def _text(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def parse_day(content, source_key: str = "las_new_papers",
              large_scale_only: bool = False) -> list[RawItem]:
    """Items for one day file. Raises ``ValueError`` when the file is malformed;
    a malformed paper is skipped."""
    data = json.loads(content)
    papers = data.get("papers") if isinstance(data, dict) else None
    if not isinstance(papers, list):
        raise ValueError("day file has no papers list")
    items = []
    for paper in papers:
        if not isinstance(paper, dict):
            continue
        match = _ID.match(_text(paper.get("arxiv_id")))
        title = _text(paper.get("title"))
        try:
            published = to_utc(datetime.fromisoformat(paper["published"].replace("Z", "+00:00")))
        except (KeyError, AttributeError, ValueError):
            published = None
        if not match or not title or published is None:
            continue
        if large_scale_only and not LARGE_SCALE.search(
                f"{title} {_text(paper.get('abstract'))}"):
            continue
        authors = paper.get("authors")
        names = [_text(a) for a in authors if _text(a)] if isinstance(authors, list) else []
        summary = _text(paper.get("abstract"))[:2800]
        if note := _text(paper.get("one_sentence")):
            summary += f"\n\nScraper summary (model-written): {note[:600]}"
        items.append(RawItem(
            url=f"https://arxiv.org/abs/{match[1]}", title=title, source_key=source_key,
            source_label="arXiv", external_id=match[1], author=", ".join(names) or None,
            summary=summary.strip() or None, published_at=published,
        ))
    return items


@source_adapter
class LasPapersAdapter(SourceAdapter):
    type = "las_papers"

    async def fetch_new(self, source, since):
        today: date = datetime.now(timezone.utc).date()
        items: dict[str, RawItem] = {}
        skipped = 0
        for back in range(_WINDOW_DAYS, -1, -1):
            day = today - timedelta(days=back)
            try:
                response = await get_with_retry(
                    f"{source.url.rstrip('/')}/{day.isoformat()}.json", timeout=20.0,
                    user_agent="multiagent-news/1.0", note_failures=False)
                # A later file wins: it holds the newer version of a paper.
                items.update((i.url, i) for i in parse_day(
                    response.content, source.key,
                    bool((source.config or {}).get("large_scale_only"))))
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code != 404:  # 404: no run for that day
                    skipped += 1
            except Exception as exc:
                logger.warning("las-new-papers %s unreadable: %s", day, type(exc).__name__)
                skipped += 1
        if skipped:
            note_anomaly("fetch", f"source {source.key}: {skipped} day file(s) unreadable")
        return list(items.values())
