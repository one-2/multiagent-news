#!/usr/bin/env python3
"""Compare two cached replay reports offline; no network or model calls."""
import argparse
import json
from pathlib import Path


def _index(rows, name):
    if not isinstance(rows, list):
        raise ValueError(f'{name} must be a list')
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('url'), str) or not row['url']:
            raise ValueError(f'{name} contains an item without a URL')
        if row['url'] in result:
            raise ValueError(f'{name} contains duplicate URL: {row["url"]}')
        result[row['url']] = row
    return result


def compare(left, right):
    lc, rc = _index(left.get('candidates'), 'left candidates'), _index(right.get('candidates'), 'right candidates')
    ls, rs = _index(left.get('selected_items'), 'left selected_items'), _index(right.get('selected_items'), 'right selected_items')
    diffs = []
    for url in sorted(lc.keys() & rc.keys()):
        a, b = lc[url], rc[url]
        if (a.get('score'), a.get('status')) != (b.get('score'), b.get('status')):
            diffs.append({'url': url, 'title': a.get('title'), 'left': {k: a.get(k) for k in ('score', 'status', 'reason')}, 'right': {k: b.get(k) for k in ('score', 'status', 'reason')}})
    return {
        'warning': 'Candidate URLs alone do not verify identical cache contents, prompts, model versions or configuration. Check experiment manifests. Recorded costs may omit rolled-back usage (issue #4); zero is not proof of no charge.',
        'same_input_snapshots': (left['manifest'] == right['manifest']
                                 if left.get('manifest') and right.get('manifest') else None),
        'candidate_urls_match': lc.keys() == rc.keys(), 'candidate_only_left': sorted(lc.keys() - rc.keys()), 'candidate_only_right': sorted(rc.keys() - lc.keys()),
        'selected_both': sorted(ls.keys() & rs.keys()), 'selected_only_left': [v for k, v in ls.items() if k not in rs], 'selected_only_right': [v for k, v in rs.items() if k not in ls], 'candidate_verdict_differences': diffs,
        'left': {**{k: left.get(k) for k in ('provider', 'recorded_cost_usd', 'usage_records', 'usage_by_stage', 'stub_assembled')}, 'edition': list(ls.values())},
        'right': {**{k: right.get(k) for k in ('provider', 'recorded_cost_usd', 'usage_records', 'usage_by_stage', 'stub_assembled')}, 'edition': list(rs.values())},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('left', type=Path)
    parser.add_argument('right', type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(json.loads(args.left.read_text()), json.loads(args.right.read_text())), indent=2))


if __name__ == '__main__':
    main()
