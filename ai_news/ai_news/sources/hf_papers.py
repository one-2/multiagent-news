"""Hugging Face Daily Papers: bounded public paper metadata, linked to arXiv."""
import json
import logging
import re
from datetime import datetime, timezone

from ai_news.sources.base import RawItem, SourceAdapter, get_with_retry, source_adapter, to_utc

logger = logging.getLogger(__name__)
_ID = re.compile(r'^\d{4}\.\d{4,5}(?:v\d+)?$')
_TERMS = re.compile(r'\b(?:multi[ -]?agent|multiple agents|agent teams?|agent coordination|swarms?|cooperat\w*|coordinat(?:ion|ing|ed)|(?:agents|robots) (?:(?:that|to|can) )?coordinate|coordinates? (?:[\w-]+ ){0,3}(?:agents|robots)|game theory|negotiat\w*|robot fleets?)\b', re.I)


def _date(value):
    try:
        return to_utc(datetime.fromisoformat(value.replace('Z', '+00:00')))
    except (AttributeError, TypeError, ValueError):
        return None


def parse_daily_papers(content, source_key='hf_papers', since=None):
    rows = json.loads(content)
    if not isinstance(rows, list):
        raise ValueError('Daily Papers response must be a list')
    out, seen = [], set()
    for row in rows[:50]:
        if not isinstance(row, dict) or not isinstance(row.get('paper'), dict):
            continue
        paper = row['paper']
        paper_id = paper.get('id')
        title = paper.get('title')
        abstract = paper.get('summary') or ''
        published = _date(paper.get('publishedAt'))
        featured = _date(paper.get('submittedOnDailyAt')) or _date(row.get('publishedAt'))
        if not isinstance(paper_id, str) or not _ID.fullmatch(paper_id) or not isinstance(title, str) or not title.strip() or not published or not featured:
            continue
        if since and featured <= to_utc(since):
            continue
        if not isinstance(abstract, str) or not _TERMS.search(title + ' ' + abstract):
            continue
        paper_id = re.sub(r'v\d+$', '', paper_id)
        if paper_id in seen:
            continue
        seen.add(paper_id)
        authors = paper.get('authors') or []
        names = [a['name'] for a in authors if isinstance(a, dict) and isinstance(a.get('name'), str)] if isinstance(authors, list) else []
        out.append(RawItem(url=f'https://arxiv.org/abs/{paper_id}', title=title.strip(),
                           source_key=source_key, source_label='arXiv', external_id=paper_id,
                           author=', '.join(names) or None, summary=abstract[:3500],
                           published_at=published, raw={'featured_at': featured.isoformat()}))
    return out


@source_adapter
class HFPapersAdapter(SourceAdapter):
    type = 'hf_papers'

    async def fetch_new(self, source, since):
        try:
            response = await get_with_retry(source.url, timeout=20.0, user_agent='multiagent-news/1.0')
            return parse_daily_papers(response.content, source.key, since)
        except Exception as exc:
            logger.warning('Hugging Face Daily Papers fetch failed for %s: %s', source.key, type(exc).__name__)
            return []
