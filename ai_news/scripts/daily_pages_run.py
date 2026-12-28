#!/usr/bin/env python3
"""Fetch current source snapshots and assemble a dry-run edition for Pages."""
import argparse
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import uuid
import feedparser
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

# A public Pages run uses a bounded, known model configuration and never sends.
os.environ.update({
    'MANIFOLD_ENABLED': 'false', 'ENGAGEMENT_ENRICH_ENABLED': 'false',
    'AI_FUNDING_ENABLED': 'false', 'ROUNDUP_EXTRACT_ENABLED': 'false',
    'FIRST_RUN_LOOKBACK_DAYS': '3', 'OPENROUTER_API_KEY': '',
    'AI_DEFAULT_MODEL': 'claude-haiku-5-5', 'AI_ASSEMBLY_MODEL': 'claude-sonnet-5-5',
    'AI_ASSEMBLY_WEB_SEARCH': '0', 'AI_SCORING_USE_BATCH': '0',
})

from ai_news.llm import outbox  # noqa: E402
from ai_news.sources.base import get_with_retry  # noqa: E402
from ai_news.sources.seed import SEED_SOURCES  # noqa: E402
from dev_cached_run import replay, source_url as snapshot_url  # noqa: E402
from pages_diagnostics import make_fetch_report, add_selection_report  # noqa: E402


def pages_specs():
    return {s['key']: s for s in SEED_SOURCES
            if str(s['type']) in ('rss', 'html', 'hackernews', 'hf_papers', 'github_releases', 'las_papers')}


def validate_snapshot(spec, content):
    warnings = []
    if str(spec['type']) == 'hf_papers':
        if not isinstance(json.loads(content), list):
            raise ValueError('invalid Daily Papers response')
    if str(spec['type']) == 'github_releases':
        if not isinstance(json.loads(content), list):
            raise ValueError('invalid GitHub releases response')
    if str(spec['type']) == 'hackernews':
        payload = json.loads(content)
        if not isinstance(payload, dict) or not isinstance(payload.get('hits'), list):
            raise ValueError('invalid Hacker News response')
    if str(spec['type']) == 'rss':
        parsed = feedparser.parse(content)
        # HTTP 200 can still carry a login page, challenge page or an empty
        # response.  Do not label that a successful feed with zero news.
        if not parsed.get('version'):
            raise InvalidFeedResponse('response is not a recognised RSS or Atom feed')
        # feedparser can recover entries from malformed XML. Keep the usable
        # snapshot but make that partial coverage visible to operators.
        if parsed.get('bozo'):
            warnings.append('malformed_feed_recovered')
    return warnings


class InvalidFeedResponse(ValueError):
    """Successful HTTP response did not contain a recognizable feed."""


def recorded_usage(database, database_url):
    """Model spend of a run that raised: ledger rows plus journalled records.

    The database and the usage outbox do not outlive the runner, so the
    diagnostics file is the only record of this spend.
    """
    costs = {}
    try:
        connection = sqlite3.connect(f'file:{database}?mode=ro', uri=True)
        try:
            for record_id, cost in connection.execute('SELECT id, cost_usd FROM llm_usage'):
                costs[uuid.UUID(record_id)] = cost
        finally:
            connection.close()
    except (sqlite3.Error, ValueError):
        print('Could not read the usage ledger', file=sys.stderr)
    for record in outbox.pending(database_url):
        costs[record['id']] = record['cost_usd']
    return {'recorded_cost_usd': round(sum(costs.values()), 6), 'usage_records': len(costs)}


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--history-dir', type=Path, required=True)
    parser.add_argument('--diagnostics', type=Path, required=True)
    args = parser.parse_args()
    if not os.getenv('ANTHROPIC_API_KEY'):
        raise SystemExit('ANTHROPIC_API_KEY is required; no edition generated')
    specs = pages_specs()
    snapshots, failures, warnings = {}, {}, {}
    sem = asyncio.Semaphore(5)

    async def fetch(key):
        if str(specs[key]['type']) == 'las_papers':
            snapshots[key] = b''  # several day files: the adapter reads them itself
            return
        async with sem:
            try:
                response = await asyncio.wait_for(get_with_retry(
                    snapshot_url(specs[key]), timeout=15.0,
                    user_agent='multiagent-news-pages/1.0'), timeout=40.0)
                source_warnings = validate_snapshot(specs[key], response.content)
                if source_warnings:
                    warnings[key] = source_warnings
                snapshots[key] = response.content
            except Exception as exc:
                response = getattr(exc, 'response', None)
                failures[key] = {'type': type(exc).__name__,
                                 'http_status': response.status_code if response is not None else None}

    await asyncio.gather(*(fetch(k) for k in specs))
    keys = [k for k in specs if k in snapshots]
    diagnostic = make_fetch_report(specs, snapshots, failures, SEED_SOURCES, warnings=warnings)
    args.diagnostics.write_text(json.dumps(diagnostic, indent=2), encoding='utf-8')
    print(f'Fetched {len(keys)}/{len(specs)} sources; failed: {sorted(failures)}', file=sys.stderr)
    baseline = {k for k, s in specs.items() if str(s['type']) in ('rss', 'html')}
    if len(baseline & set(keys)) < len(baseline) // 2 or not ({'arxiv_ma', 'arxiv_multiagent'} & set(keys)):
        diagnostic['publish_status'] = 'blocked_insufficient_source_coverage'
        args.diagnostics.write_text(json.dumps(diagnostic, indent=2), encoding='utf-8')
        raise SystemExit('Too many sources unavailable; preserving the existing edition')
    with tempfile.TemporaryDirectory(prefix='ai-news-pages-') as td:
        database = Path(td) / 'run.sqlite'
        database_url = f'sqlite+aiosqlite:///{database}'
        try:
            report = await replay(SimpleNamespace(live=True, lookback_days=3, history_dir=args.history_dir),
                                  keys, snapshots, specs, database_url)
        except Exception as exc:
            diagnostic['publish_status'] = 'processing_failed'
            diagnostic['error_type'] = type(exc).__name__
            usage = recorded_usage(database, database_url)
            diagnostic['summary'].update(usage)
            args.diagnostics.write_text(json.dumps(diagnostic, indent=2), encoding='utf-8')
            print(f"Recorded model cost before the failure: ${usage['recorded_cost_usd']:.4f}; "
                  f"usage records: {usage['usage_records']}", file=sys.stderr)
            raise
    add_selection_report(diagnostic, report, specs)
    args.diagnostics.write_text(json.dumps(diagnostic, indent=2), encoding='utf-8')
    print(f"Recorded model cost: ${report['recorded_cost_usd']:.4f}; usage records: {report['usage_records']}", file=sys.stderr)
    if report['stub_assembled']:
        diagnostic['publish_status'] = 'blocked_fallback'
        args.diagnostics.write_text(json.dumps(diagnostic, indent=2), encoding='utf-8')
        raise SystemExit('The editor fell back to a stub; preserving the existing edition')
    if not report['candidates']:
        diagnostic['publish_status'] = 'blocked_no_candidates'
        args.diagnostics.write_text(json.dumps(diagnostic, indent=2), encoding='utf-8')
        raise SystemExit('No source gave a candidate; preserving the existing edition')
    unscored = sum(1 for item in report['candidates'] if item['status'] == 'new')
    if unscored:
        diagnostic['publish_status'] = 'blocked_unscored_candidates'
        args.diagnostics.write_text(json.dumps(diagnostic, indent=2), encoding='utf-8')
        raise SystemExit(f'{unscored} candidates remain unscored; preserving the existing edition')
    # A quiet day is no failure: publish_pages.py adds no edition for it and refreshes the archive.
    diagnostic['publish_status'] = 'ready_to_publish' if report['selected_items'] else 'no_stories'
    if not report['selected_items']:
        print('::notice::No story selected today; no new edition', file=sys.stderr)
    args.diagnostics.write_text(json.dumps(diagnostic, indent=2), encoding='utf-8')
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    asyncio.run(main())
