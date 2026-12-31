"""Bounded, first-party GitHub release metadata for multi-agent software."""
import json
import logging
import re
from datetime import datetime
from urllib.parse import urlsplit

from ai_news.anomalies import note_anomaly
from ai_news.sources.base import RawItem, SourceAdapter, get_with_retry, note_too_old, source_adapter, to_utc

logger = logging.getLogger(__name__)
_TERMS = re.compile(r'\b(?:sub[ -]?agents?|multi[ -]?agents?|agent[ -]?swarms?|agent[ -]?orchestrat\w*|agent[ -]?teams?)\b', re.I)


def parse_releases(content, source_key='kimi_code', since=None):
    rows = json.loads(content)
    if not isinstance(rows, list):
        raise ValueError('GitHub releases response must be a list')
    items, seen = [], set()
    for row in rows[:40]:
        if not isinstance(row, dict) or row.get('draft') is not False or row.get('prerelease') is not False:
            continue
        body = row.get('body')
        title = row.get('name')
        url = row.get('html_url')
        if not isinstance(body, str) or not isinstance(title, str) or not isinstance(url, str):
            continue
        match = _TERMS.search(title + '\n' + body)
        if not match:
            continue
        try:
            parsed_url = urlsplit(url)
            published = to_utc(datetime.fromisoformat(row['published_at'].replace('Z', '+00:00')))
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
        if (parsed_url.scheme != 'https' or parsed_url.hostname != 'github.com'
                or parsed_url.username is not None or parsed_url.password is not None
                or not parsed_url.path.startswith('/MoonshotAI/kimi-code/releases/tag/')
                or parsed_url.query or parsed_url.fragment or not title.strip() or url in seen):
            continue
        if since and published <= to_utc(since):
            note_too_old()
            continue
        seen.add(url)
        # Preserve the relevant changelog lines for the editor, with a hard cap.
        lines = [line.strip() for line in body.splitlines() if _TERMS.search(line)]
        summary = '\n'.join(lines)[:3500]
        items.append(RawItem(url=url, title=title.strip(), source_key=source_key,
                             external_id=url, summary=summary or None, published_at=published))
    return items


@source_adapter
class GitHubReleasesAdapter(SourceAdapter):
    type = 'github_releases'

    async def fetch_new(self, source, since):
        try:
            response = await get_with_retry(source.url, timeout=20.0, user_agent='multiagent-news/1.0')
            return parse_releases(response.content, source.key, since)
        except Exception as exc:
            logger.warning('GitHub releases fetch failed for %s: %s', source.key, type(exc).__name__)
            note_anomaly("fetch", f"source {source.key} failed: {type(exc).__name__}")
            return []
