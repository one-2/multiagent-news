from scripts.run_cost_report import summarise


def _run(day, cost):
    return {"generated_at": f"2026-12-{day}T21:30:00", "publish_status": "ready_to_publish",
            "summary": {"recorded_cost_usd": cost, "candidates": 10, "selected": 2}}


def test_summary_skips_runs_without_cost_and_projects_cadence():
    out = summarise([_run(21, 0.3), _run(20, 0.1), {"summary": {"failed": 3}}])
    assert [r["date"] for r in out["runs"]] == ["2026-12-20", "2026-12-21"]
    assert (out["n"], out["min_usd"], out["max_usd"]) == (2, 0.1, 0.3)
    assert round(out["monthly_usd"]["every 2 day(s)"], 6) == 3.0
    assert summarise([])["n"] == 0
