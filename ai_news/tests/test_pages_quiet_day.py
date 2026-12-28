"""A Pages run with no selected story is not a failure; a stub edition is. Offline."""

import json
import sys

import httpx
import pytest

from scripts import daily_pages_run as pages


@pytest.mark.parametrize("stub, status", [(False, "no_stories"), (True, "blocked_fallback")])
async def test_day_without_stories(monkeypatch, tmp_path, stub, status):
    async def get(url, **kwargs):
        return httpx.Response(200, content=b"x")

    async def replay(*args):
        return {"run_date": "2026-12-28", "stub_assembled": stub, "selected_items": [],
                "candidates": [{"status": "dropped"}], "recorded_cost_usd": 0.0, "usage_records": 0}

    monkeypatch.setattr(pages, "get_with_retry", get)
    monkeypatch.setattr(pages, "validate_snapshot", lambda spec, content: [])
    monkeypatch.setattr(pages, "replay", replay)
    monkeypatch.setattr(pages, "add_selection_report", lambda *args: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-key")
    output, diagnostics = tmp_path / "report.json", tmp_path / "diagnostics.json"
    monkeypatch.setattr(sys, "argv", [
        "daily_pages_run.py", "--output", str(output),
        "--history-dir", str(tmp_path), "--diagnostics", str(diagnostics)])

    if stub:
        with pytest.raises(SystemExit, match="stub"):
            await pages.main()
    else:
        await pages.main()

    assert json.loads(diagnostics.read_text())["publish_status"] == status
    assert output.exists() is not stub
