"""Safe, source-level diagnostics for an automated Pages run."""
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit


def public_url(url):
    """Do not publish URL query strings or fragments, which may carry tokens."""
    try:
        parsed = urlsplit(url or '')
        if parsed.scheme not in ('https', 'http') or not parsed.hostname:
            return None
        return urlunsplit((parsed.scheme, parsed.hostname, parsed.path, '', ''))
    except ValueError:
        return None


def make_fetch_report(specs, snapshots, failures, all_sources, *, warnings=None):
    sources = {}
    warnings = warnings or {}
    for key, spec in specs.items():
        info = {'name': spec['name'], 'type': str(spec['type']), 'category': spec.get('category'),
                'fetch': 'ok' if key in snapshots else 'failed'}
        if key in failures:
            info['error'] = failures[key]
        if key in snapshots:
            info['bytes'] = len(snapshots[key])
        if key in warnings:
            info['warnings'] = warnings[key]
        sources[key] = info
    omitted = [{'key': s['key'], 'name': s['name'], 'type': str(s['type']),
                'reason': 'not included in Pages source run'}
               for s in all_sources if s['key'] not in specs]
    return {'generated_at': datetime.now(timezone.utc).isoformat(), 'sources': sources,
            'not_attempted': omitted, 'summary': {'attempted': len(specs),
            'fetched': len(snapshots), 'failed': len(failures)}}


def add_selection_report(diagnostic, report, specs):
    passed_over = report.get('editor_passed_over') or {}
    rows = []
    for row in report.get('candidates', []):
        key = row.get('source')
        state = row.get('status')
        # SCORED means it remained in the pool, not necessarily that the editor
        # saw it: the freshness gate and other exclusions run before assembly.
        if state == 'included':
            outcome = 'selected'
        elif state == 'scored' and str(specs.get(key, {}).get('type')) == 'html' and not row.get('published_at'):
            outcome = 'held_undated_html'
        elif state == 'scored':
            outcome = 'scored_not_selected_or_excluded'
        elif state == 'dropped':
            outcome = 'dropped'
        else:
            outcome = 'unscored_or_other'
        rows.append({'source': key, 'title': row.get('title'), 'url': public_url(row.get('url')),
                     'published_at': row.get('published_at'), 'score': row.get('score'),
                     'scorer_reason': row.get('reason'), 'outcome': outcome,
                     'editor_passed_over_reason': passed_over.get(row.get('id'))})
    for key, data in report.get('sources', {}).items():
        if key in diagnostic['sources']:
            diagnostic['sources'][key].update({k: data[k] for k in
                ('returned_after_date_filter', 'undated', 'item_statuses') if k in data})
    for key, outcome in report.get('source_outcomes', {}).items():
        if key in diagnostic['sources']:
            diagnostic['sources'][key]['outcome'] = outcome
    diagnostic['scout_checks'] = [{**row, 'url': public_url(row.get('url'))}
                                  for row in report.get('scout_checks', [])]
    diagnostic['scope_rejects'] = [{**row, 'url': public_url(row.get('url'))}
                                   for row in report.get('scope_rejects', [])]
    diagnostic['run_date'] = report.get('run_date')
    diagnostic['summary'].update({'candidates': len(rows), 'outcomes': dict(Counter(r['outcome'] for r in rows)),
                                  'selected': len(report.get('selected_items', [])),
                                  'recorded_cost_usd': report.get('recorded_cost_usd'),
                                  'stub_assembled': report.get('stub_assembled', False)})
    diagnostic['candidates'] = rows
    diagnostic['notes'] = ['Scorer reasons are not necessarily the editor’s rejection reasons.',
                           'An absent editor reason means the editor gave no recorded reason.',
                           'Counts after filtering exclude source entries outside the ingest window.']
    return diagnostic
