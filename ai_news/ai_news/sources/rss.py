"""RSS / Atom / Substack / org-blog adapter.

Fetches the feed over async httpx, parses with feedparser (off-thread, since
feedparser is blocking), and returns items newer than the cursor. Network and
parse failures are swallowed to an empty list with a log line — one flaky feed
never breaks a daily run.
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone
from html import unescape
from time import struct_time
from typing import TYPE_CHECKING

import feedparser

from ai_news.sources.base import (
    RawItem,
    SourceAdapter,
    exc_text,
    filter_since,
    get_with_retry,
    source_adapter,
    strip_html,
)

if TYPE_CHECKING:
    from ai_news.models import Source

logger = logging.getLogger(__name__)

# A browser-like UA — several feed hosts (e.g. Substack/Cloudflare) 403 plain
# bot agents. We still identify ourselves in the comment suffix.
_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 ai_news/0.1 (+https://news.integuide.com)"
)
_FETCH_TIMEOUT = 20.0
_MAX_ENTRIES = 60  # safety cap per feed per run
# Cheap source opt-in triage only. The editorial model decides whether an
# agent story actually involves interacting agents, and rejects generic ones.
_MULTIAGENT_TERMS = re.compile(
    r"\b(?:agents?|agentic|multi[ -]?agent|swarms?|collective intelligence|"
    r"coordina\w*|cooperat\w*|negotiat\w*|game theory|robot fleets?)\b", re.I
)
# "strict" asks for a sign of more than one agent: multi-agent, large-scale or
# hybrid (humans with agent groups). A bare "agent" or "coordination" is not enough.
_INTERACTION_TERMS = re.compile(
    r"""\b(?:
      (?:multi|many)[ -]?(?:agents?|robots?) | multiple\ (?:[\w-]+\ )?agents | sub[ -]?agents?
    | swarms? | collective\ intelligence | marl | agent[ -]to[ -]agent
    | collu(?:de[sd]?|ding|sion)
    | (?:agent|robot)[ -](?:teams?|fleets?|societ\w+|econom\w+|markets?|networks?|
        populations?|collectives?|ecosystems?|orchestration)
    # Not "human-agent interaction": that is one person with one agent.
    | (?<!human[ -])(?<!human-ai\ )agent[ -](?:interactions?|coordination|collaboration|
        cooperation|negotiations?|communication)
    | (?:teams?|fleets?|societ(?:y|ies)|populations?|networks?|collectives?|ecosystems?|
        groups?)\ of\ (?:humans\ and\ )?(?:[\w-]+\ ){0,2}?(?:agents|robots)
    | (?:hundreds|thousands|millions|dozens)\ of\ (?:[\w-]+\ ){0,2}?(?:agents|robots)
    # A count of 2 or more, but not a version number such as "3.5 agents".
    | (?:two|three|four|five|(?<![\w.-])(?:[2-9]|\d{2,}|\d{1,3}(?:,\d{3})+)[km]?)[ ]
        (?:[\w-]+\ )?agents
    | (?:parallel|many|several|interacting|cooperating|collaborating|competing|negotiating|
        coordinating|orchestrating|orchestrates?)\ (?:[\w-]+\ ){0,2}agents
    | agents\ (?:that\ )?(?:collaborat|cooperat|coordinat|negotiat|compet|collud)\w*
    | (?:between|among|across)\ (?:[\w-]+\ )?agents
    | agents\ (?:(?:that|are|can)\ )?(?:talk|speak|communicat|interact|work|help|trad|deal)\w*
        \ (?:to\ |with\ )?(?:each\ other|one\ another|together|other\ agents)
    | human[ -](?:agent|ai)\ (?:teams?|teaming|collectives?|societ\w+|groups?)
    | humans\ and\ (?:[\w-]+\ )?agents\ (?:collaborat|cooperat|coordinat|negotiat|interact|work)\w*
    | (?:hybrid|mixed)\ (?:human[ -](?:agent|ai)|agent)\ (?:systems?|teams?|populations?|societ\w+)
    | cooperative\ ai | agent-based\ (?:model\w*|simulation\w*) | generative\ agents
    | game[ -]theor\w+ | multi[ -]?player | emergent\ communication | synthetic[ -]populations?
    | llm\ societ\w+ | agentic\ (?:commerce|econom\w+|markets?|web) | agent\ arenas?
    | social\ networks?\ (?:of|for)\ (?:ai\ )?agents | moltbook
    # How papers say it: game theory, fair division, coordination with partners.
    | (?:other|all|each|partner)\ agents? | n\ agents | agent\ hand-?offs? | zero-shot\ coordination
    | nash\ (?:equilibri\w+|regret) | (?:market|mixed|correlated)\ equilibri\w+
    | markov\ (?:[\w$α-]+\ )?games? | (?:zero|general)[ -]sum | fair\ division | envy-free\w*
    | maximin\ share | bidders?
    )\b""", re.I | re.X
)
# Multi-agent-focused labs and groups. Their procedural news passes too.
_LAB_NAMES = re.compile(
    r"\b(?:cooperative ai foundation|foerster lab|flair lab|prorok lab|autonomous agents research group|"
    r"ai village|ai digest|simile ai|artificial societies|farama|olas network|equilibria network|"
    r"alignment of complex systems)\b", re.I
)
_PROCEDURAL = re.compile(
    r"\b(?:launch\w*|announc\w*|introduc\w*|releas\w*|hiring|hires?|jobs?|vacanc\w*|intern(?:s|ships?)?|"
    r"fellows(?:hips?)?|phd (?:positions?|students?)|postdoc\w*|openings?|applications?|apply|"
    r"call for \w+|workshops?|conferences?|symposi\w+|seminars?|talk series|summer school|hackathons?|"
    r"events?|meet-?ups?|competitions?|challenges?|funding|funded|grants?|raises|raised|seed round|"
    r"series [a-e]|partner\w*|joins?|v?\d+\.\d+(?:\.\d+)?)\b", re.I
)


def _in_scope(item, config: dict) -> bool:
    """Multi-agent work, or procedural news of a multi-agent-focused lab."""
    if _INTERACTION_TERMS.search(f"{item.title} {item.summary or ''}"):
        return True
    if not (config.get("multiagent_lab") or _LAB_NAMES.search(item.title)):
        return False
    return bool(config.get("release_feed") or _PROCEDURAL.search(item.title))


def apply_prefilter(items: list, config: dict | None) -> list:
    """Opt-in keyword triage: ``multiagent_prefilter`` is True (broad) or "strict"."""
    mode = (config or {}).get("multiagent_prefilter")
    if not mode:
        return items
    if mode == "strict":
        return [item for item in items if _in_scope(item, config)]
    return [item for item in items if _MULTIAGENT_TERMS.search(f"{item.title} {item.summary or ''}")]


def _to_utc(parsed: struct_time | None) -> datetime | None:
    if not parsed:
        return None
    try:
        return datetime(*parsed[:6], tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def _entry_published(entry) -> datetime | None:
    return _to_utc(
        getattr(entry, "published_parsed", None)
        or getattr(entry, "updated_parsed", None)
    )


def parse_feed(content: bytes | str, source_key: str | None = None) -> list[RawItem]:
    """Parse raw feed bytes into RawItems (pure — no network). Public for tests."""
    feed = feedparser.parse(content)
    items: list[RawItem] = []
    for entry in feed.entries[:_MAX_ENTRIES]:
        url = (getattr(entry, "link", "") or "").strip()
        # Unescape-and-collapse only, NOT strip_html: its tag regex would eat
        # a literal angle-bracket token ("<thinking>" is a plausible headline
        # on an alignment blog), and headlines are the most visible carrier of
        # WordPress's double-escaped entities (the MIRI dc:creator &nbsp; case).
        title = " ".join(unescape(getattr(entry, "title", "") or "").split())
        if not url or not title:
            continue
        entry_content = entry.get("content")
        summary = strip_html(
            getattr(entry, "summary", None)
            or (entry_content[0].get("value") if entry_content else None),
            # Research abstracts often exceed the generic feed limit. Retain
            # the conclusion and limitations for the editor, with a hard cap.
            max_len=3500 if source_key in {"arxiv_ma", "arxiv_multiagent"} else 1200,
        )
        items.append(
            RawItem(
                url=url,
                title=title,
                source_key=source_key,
                external_id=(getattr(entry, "id", None) or url),
                # strip_html for the entity-unescape: MIRI's dc:creator carries
                # literal &nbsp; between coauthor names. Length is ingest's job
                # (its column clamp), hence max_len=None.
                author=strip_html(getattr(entry, "author", None), max_len=None)
                or None,
                summary=summary,
                published_at=_entry_published(entry),
            )
        )
    return items


@source_adapter
class RSSAdapter(SourceAdapter):
    type = "rss"

    def _feed_url(self, source: "Source") -> str | None:
        return (source.config or {}).get("feed_url") or source.url

    async def fetch_new(self, source: "Source", since: datetime | None) -> list[RawItem]:
        feed_url = self._feed_url(source)
        if not feed_url:
            logger.warning("RSS source %s has no feed url", source.key)
            return []
        try:
            resp = await get_with_retry(
                feed_url, timeout=_FETCH_TIMEOUT, user_agent=_USER_AGENT
            )
            items = await asyncio.to_thread(parse_feed, resp.content, source.key)
            items = filter_since(items, since)
            return apply_prefilter(items, source.config)
        except Exception as exc:  # network / HTTP / parse error — skip this source
            logger.warning("RSS fetch failed for %s (%s): %s", source.key, feed_url, exc_text(exc))
            return []
