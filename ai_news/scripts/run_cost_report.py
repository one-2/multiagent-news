#!/usr/bin/env python3
"""Cost and yield of past Pages runs, and the projected monthly cost. No model
calls. Input: ``news-diagnostics.json`` files from the daily workflow.

    gh run download <run-id> -D diag/<run-id>     # once per run
    python scripts/run_cost_report.py diag/*/*/news-diagnostics.json
"""
import json
import statistics
import sys
from pathlib import Path


def summarise(diagnostics: list[dict]) -> dict:
    runs = sorted(
        (d for d in diagnostics if d.get("summary", {}).get("recorded_cost_usd") is not None),
        key=lambda d: d.get("generated_at", ""))
    costs = [d["summary"]["recorded_cost_usd"] for d in runs]
    if not costs:
        return {"runs": [], "n": 0}
    mean = statistics.fmean(costs)
    return {
        "runs": [{"date": d.get("generated_at", "")[:10], "status": d.get("publish_status"),
                  "candidates": d["summary"].get("candidates"),
                  "selected": d["summary"].get("selected"),
                  "cost_usd": d["summary"]["recorded_cost_usd"]} for d in runs],
        "n": len(costs), "mean_usd": mean, "min_usd": min(costs), "max_usd": max(costs),
        "sd_usd": statistics.stdev(costs) if len(costs) > 1 else None,
        # Per-run cost is taken as unchanged: each run has no database and
        # scores its whole lookback window again.
        "monthly_usd": {f"every {days} day(s)": mean * 30 / days for days in (1, 2)},
    }


if __name__ == "__main__":
    print(json.dumps(summarise(
        [json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:]]), indent=2))
