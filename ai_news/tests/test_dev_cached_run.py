"""Offline replay contract and its bounded live-score retry."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from scripts.dev_cached_run import score_missing_once


def test_score_retries_only_missing_ids_once():
    items = [SimpleNamespace(item_id=str(i)) for i in range(7)]
    calls = []

    async def score(batch, **kwargs):
        calls.append([item.item_id for item in batch])
        if len(calls) == 1:
            return [SimpleNamespace(item_id="0")]
        return [SimpleNamespace(item_id=item.item_id) for item in batch]

    results = asyncio.run(score_missing_once(score, items))
    assert calls == [[str(i) for i in range(7)], ["1", "2", "3", "4"], ["5", "6"]]
    assert [result.item_id for result in results] == [str(i) for i in range(7)]


def test_offline_replay_reports_fixture_candidates(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.update(ANTHROPIC_API_KEY="", DATABASE_URL="invalid://must-not-use")
    result = subprocess.run(
        [sys.executable, str(root / "scripts/dev_cached_run.py"), "--lookback-days", "36500"],
        cwd=root, env=env, capture_output=True, text=True, timeout=90, check=True,
    )
    report = json.loads(result.stdout)
    assert set(report["sources"]) == {"aivillage_blog", "swarmchase"}
    assert all(source["bytes"] > 0 for source in report["sources"].values())
    assert all("returned_after_date_filter" in source for source in report["sources"].values())
    assert all("publication_type" in item for item in report["selected_items"])
    assert report["ingested"] == len(report["candidates"]) > 0
    assert report["sent_to"] == 0
    assert report["provider"] == "stub"


def test_public_history_is_imported_for_duplicate_suppression(tmp_path):
    from datetime import date, timedelta
    from ai_news.sources.rss import parse_feed

    root = Path(__file__).resolve().parents[1]
    feed = (root / 'tests/fixtures/cached_sources/aivillage_blog.bin').read_bytes()
    items = parse_feed(feed, 'aivillage_blog')
    assert items
    old_url = items[0].url
    history = tmp_path / 'history'
    history.mkdir()
    (history / 'old.json').write_text(json.dumps({
        'run_date': (date.today() - timedelta(days=1)).isoformat(),
        'subject': 'Digest: previously covered',
        'selected_items': [{'title': items[0].title, 'url': old_url, 'blurb': 'covered'}],
    }))
    env = os.environ.copy()
    env.update(ANTHROPIC_API_KEY='', DATABASE_URL='invalid://must-not-use')
    result = subprocess.run(
        [sys.executable, str(root / 'scripts/dev_cached_run.py'), '--keys', 'aivillage_blog',
         '--lookback-days', '36500', '--history-dir', str(history)],
        cwd=root, env=env, capture_output=True, text=True, timeout=90, check=True,
    )
    report = json.loads(result.stdout)
    assert all(x['url'] != old_url for x in report['selected_items'])
