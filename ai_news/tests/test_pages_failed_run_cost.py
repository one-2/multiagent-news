"""A Pages run that raises still reports the model spend. Offline."""

import json
import sys
from datetime import date

import httpx
import pytest

from ai_news import db
from ai_news.llm import outbox
from ai_news.models import LlmUsage
from scripts import daily_pages_run as pages


def _record(cost):
    return {"run_date": date(2026, 12, 25), "stage": "scoring", "model": "claude-haiku-5-5",
            "batch": False, "input_tokens": 1, "output_tokens": 1, "cache_read_tokens": 0,
            "cache_write_tokens": 0, "web_search_requests": 0, "web_fetch_requests": 0,
            "cost_usd": cost}


async def test_failed_run_reports_committed_and_journalled_spend(monkeypatch, tmp_path):
    async def get(url, **kwargs):
        return httpx.Response(200, content=b"x")

    async def replay(args, keys, snapshots, specs, database_url):
        db.init_db(database_url)
        try:
            await db.create_all()
            committed, journalled = _record(0.25), _record(0.5)
            url = db.database_url()
            outbox.put(committed, url)
            outbox.put(journalled, url)
            # The committed record is also still journalled: it counts once.
            async with db.session_scope() as session:
                session.add(LlmUsage(**committed))
            raise RuntimeError("assembly failed")
        finally:
            await db.dispose_db()

    monkeypatch.setattr(pages, "get_with_retry", get)
    monkeypatch.setattr(pages, "validate_snapshot", lambda spec, content: [])
    monkeypatch.setattr(pages, "replay", replay)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-key")
    diagnostics = tmp_path / "diagnostics.json"
    monkeypatch.setattr(sys, "argv", [
        "daily_pages_run.py", "--output", str(tmp_path / "report.json"),
        "--history-dir", str(tmp_path), "--diagnostics", str(diagnostics)])

    with pytest.raises(RuntimeError, match="assembly failed"):
        await pages.main()

    out = json.loads(diagnostics.read_text())
    assert out["publish_status"] == "processing_failed"
    assert out["summary"]["recorded_cost_usd"] == 0.75
    assert out["summary"]["usage_records"] == 2
    assert not (tmp_path / "report.json").exists()
