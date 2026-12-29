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
from collections import deque
from datetime import datetime, timezone
from html import unescape
from time import struct_time
from typing import TYPE_CHECKING

import feedparser

from ai_news.anomalies import note_anomaly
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
# "strict" asks for agents that interact, or a large agent population. A bare
# "agent", a count of separate agents and one person with one agent do not pass.
_INTERACTION_TERMS = re.compile(
    r"""(?:\$[nkm]\$[ -]agents?|\b(?:
      (?:multi|many)[ -]?(?:agent(?:s|ic)?|robots?) | inter[ -]?agent | agent[ -]agent
    | multiple\ (?:[\w-]+\ )?agents | sub[ -]?agents? | (?<!docker[ -])(?<!particle[ -])swarms? | collective\ intelligence | marl
    | agent[ -]to[ -]agent | collu(?:de[sd]?|ding|sion)
    # Groups of agents. Not "human-agent teams": that can be one person, one agent.
    | (?<!human-)(?<!user-)(?<!human\ )(?<!user\ )(?<!human-ai\ )
        (?:agent|robot)[ -](?:teams?|fleets?|societ\w+|econom\w+|market(?:place)?s?|networks?|
        populations?|collectives?|ecosystems?|orchestration)
    # Activities between agents. Not after "<word>-" (user-agent, developer-agent).
    | (?<!\w-)(?<!human\ )(?<!user\ )(?<!human-ai\ )(?<!offline\ )
        agent[ -](?:coordination|collaboration|cooperation|negotiations?|communication)
    | (?:coordination|collaboration|cooperation|communication|negotiation|competition|
        interaction|trust|influence|conflict|hand-?off|debate|protocol|consensus|agreement)s?\ (?:between|among)\ 
        (?:[\w-]+\ ){0,2}(?:agents|robots)
    | (?:teams?|fleets?|societ(?:y|ies)|populations?|networks?|collectives?|ecosystems?|
        market(?:place)?s?|groups?)\ of\ (?:humans\ and\ )?(?:[\w-]+\ ){0,2}?(?:agents|robots)
    | social\ networks?\ (?:of|for)\ (?:[\w-]+\ )?agents
    # Large scale: in words, or 100 and more (a year is not a count).
    | (?:hundreds|thousands|millions|dozens)\ of\ (?!(?:dollars|pounds|euros|users|people)\b)
        (?:(?!(?:for|to|in|on|from|by|with|into|about|using)\b)(?:[\w-]+|\([\w-]+\))\ ){0,5}?(?:agents|robots)
    | (?:hundred|thousand|million|billion)-agents?
    | (?:a|one|two|three|five|ten)\ (?:hundred|thousand|million)\ (?!(?:dollars?|for|to|in)\b)
        (?:[\w-]+\ ){0,2}?agents
    | price\ of\ anarchy
    | (?<![\w.,-])(?!(?:19|20)\d\d\ )(?:\d{3,}|\d{1,3}(?:,\d{3})+|\d+[km])\ (?:[\w-]+\ )?agents
    | (?:interacting|cooperating|collaborating|competing|negotiating|coordinating|orchestrating|
        orchestrates?|parallel)\ (?:[\w-]+\ ){0,2}agents
    | agents\ (?:(?:that|who|can|to)\ )?(?:collaborat\w*|cooperat\w*|coordinat\w*|negotiat\w*|
        compet(?:e[sd]?|ing)|collud\w*)
    | agents\ (?:(?:that|are|can)\ )?(?:talk|speak|communicat|interact|work|help|trad|deal)\w*
        \ (?:to\ |with\ )?(?:each\ other|one\ another|together|other\ agents)
    | humans\ and\ (?:[\w-]+\ )?agents\ (?:collaborat|cooperat|coordinat|negotiat|interact|work)\w*
    | cooperative\ (?:ai|(?:[\w-]+\ )?agents) | agent-based\ (?:model\w*|simulation\w*)
    | generative\ agents | emergent\ communication
    | synthetic[ -]populations? | llm\ societ\w+ | agentic\ (?:econom\w+|markets?)
    | agent\ arenas? | moltbook
    # How papers say it: game theory, fair division, coordination with partners.
    | partner\ agents? | n\ agents | agent\ hand-?offs? | zero-shot\ coordination
    | nash\ (?:equilibri\w+|regret) | (?:market|mixed|correlated)\ equilibri\w+
    | markov\ (?:[\w$α-]+\ )?games? | (?:zero|general)[ -]sum\ (?:[\w-]+\ ){0,2}games? | fair\ division | envy-free\w*
    | maximin\ share | bidders?
    | coordinates?\ (?:[\w-]+\ ){0,3}(?:agents|robots)
    | robots\ (?:(?:that|to|can)\ )?coordinat\w*
    )\b)""", re.I | re.X
)
_DASHES = re.compile("[\u2010-\u2015\u2212]")


# Multi-agent-focused labs and groups. Their procedural news passes too.
_LAB_NAMES = re.compile(
    r"\b(?:cooperative ai foundation|foerster lab|flair lab|prorok lab|autonomous agents research group|"
    r"ai village|simile ai|artificial societies|olas network|equilibria network|"
    r"alignment of complex systems)\b", re.I
)
_PROCEDURAL = re.compile(
    r"\b(?:launch\w*|announc\w*|introduc\w*|releas\w*|hiring|hires?|jobs?|vacanc\w*|intern(?:s|ships?)?|"
    r"fellows(?:hips?)?|phd (?:positions?|students?)|postdoc\w*|openings?|applications?|apply|"
    r"call for \w+|workshops?|conferences?|symposi\w+|seminars?|talk series|summer school|hackathons?|"
    r"events?|meet-?ups?|competitions?|challenges?|funding|funded|grants?|raises|raised|seed round|"
    r"series [a-e]|partner\w*|joins?)\b", re.I
)


def _in_scope(item, config: dict) -> bool:
    """Multi-agent work, or procedural news of a multi-agent-focused lab."""
    if _INTERACTION_TERMS.search(_DASHES.sub("-", f"{item.title} {item.summary or ''}")):
        return True
    # A web search can return another organisation's news, so a search source of a
    # lab names it in ``lab_name``; other lab sources publish only their own.
    if config.get("lab_name"):
        named = re.search(config["lab_name"], item.title, re.I)
    else:
        named = config.get("multiagent_lab") or _LAB_NAMES.search(item.title)
    if not named:
        return False
    return bool(config.get("release_feed") or _PROCEDURAL.search(item.title))


def is_roundup_issue(item, config: dict | None) -> bool:
    """A newsletter issue that ``explode_roundups`` unpacks into stories."""
    config = config or {}
    if not config.get("roundup"):
        return False
    pattern = config.get("roundup_title_pattern")
    if not pattern:
        return True
    # The title or the subtitle: Transformer moved its marker between the two.
    try:
        return any(re.search(pattern, text or "") for text in (item.title, item.summary))
    except re.error:
        logger.warning("Bad roundup_title_pattern %r, treating the item as a roundup", pattern)
        return True


# Items the scope rule dropped, with their evidence and dates, for run reports.
scope_rejects: deque[dict] = deque(maxlen=2000)


def record_scope_reject(item, source_key: str | None) -> None:
    # Tip extracts and editor-found stories carry no date.
    published = getattr(item, 'published_at', None)
    scope_rejects.append({
        "source": source_key, "url": getattr(item, 'url', None), "title": item.title,
        "summary": (item.summary or "")[:500] or None,
        "published_at": published.isoformat() if published else None,
    })


def apply_prefilter(items: list, config: dict | None) -> list:
    """Opt-in keyword triage: ``multiagent_prefilter`` is True (broad) or "strict"."""
    mode = (config or {}).get("multiagent_prefilter")
    if not mode:
        return items
    # A roundup issue is kept whatever its short feed summary says: the stories
    # it links are gated one by one after extraction.
    kept = []
    for item in items:
        if is_roundup_issue(item, config) or matches_scope(item, config):
            kept.append(item)
        else:
            record_scope_reject(item, getattr(item, "source_key", None))
    return kept


def matches_scope(item, config: dict) -> bool:
    """The scope rule for one story, with no roundup exemption."""
    if config["multiagent_prefilter"] == "strict":
        return _in_scope(item, config)
    return bool(_MULTIAGENT_TERMS.search(f"{item.title} {item.summary or ''}"))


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
            # HTTP 200 can carry a challenge or login page: not "no news".
            if not items and not (await asyncio.to_thread(feedparser.parse, resp.content)).get("version"):
                note_anomaly("fetch", f"source {source.key} returned no recognisable feed")
            items = filter_since(items, since)
            return apply_prefilter(items, source.config)
        except Exception as exc:  # network / HTTP / parse error — skip this source
            logger.warning("RSS fetch failed for %s (%s): %s", source.key, feed_url, exc_text(exc))
            note_anomaly("fetch", f"source {source.key} failed: {type(exc).__name__}")
            return []
