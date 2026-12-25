#!/usr/bin/env python3
"""Evaluate the las-new-papers adapter on a local clone of the scraper. No
network, no model calls.

    python scripts/eval_las_papers.py /path/to/las-new-papers
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_news.sources.las_papers import parse_day  # noqa: E402

LABELS = ROOT / "tests" / "fixtures" / "las_papers_labels.json"


def main(repo: str) -> None:
    days = sorted(Path(repo, "data").glob("20*.json"))
    emitted, total, screened_out, filtered = {}, 0, 0, {}
    for path in days:
        content = path.read_bytes()
        data = json.loads(content)
        total += len(data["papers"])
        screened_out += sum(not row.get("kept") for row in data.get("screened", []))
        emitted.update((item.external_id, item) for item in parse_day(content))
        filtered.update((item.external_id, item)
                        for item in parse_day(content, large_scale_only=True))
    print(f"day files {len(days)} ({days[0].stem} to {days[-1].stem}); retained rows {total}; "
          f"unique items {len(emitted)}; after large-scale filter {len(filtered)}; screened rows not retained {screened_out}")
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    for split in ("dev", "test", "rejected"):
        rows = [r for r in labels if r["split"] == split]
        for name, items in (("unfiltered", emitted), ("filtered", filtered)):
            kept = [r for r in rows if r["arxiv_id"] in items]
            print(f"{split} {name}: n={len(rows)} emitted={len(kept)} "
                  f"large-scale among emitted={sum(r['large_scale'] for r in kept)} "
                  f"large-scale total={sum(r['large_scale'] for r in rows)}")


if __name__ == "__main__":
    main(sys.argv[1])
