from scripts.pages_diagnostics import make_fetch_report, add_selection_report


def test_diagnostics_distinguishes_fetch_scoring_and_editor_decisions():
    specs = {'a': {'name': 'Blog', 'type': 'html', 'category': 'research'},
             'b': {'name': 'Paper', 'type': 'rss', 'category': 'research'}}
    sources = list(specs.values())
    sources[0]['key'], sources[1]['key'] = 'a', 'b'
    d = make_fetch_report(specs, {'a': b'feed'}, {'b': {'type': 'HTTPStatusError', 'http_status': 403}}, sources)
    r = {'run_date': '2026-12-19', 'recorded_cost_usd': .2, 'selected_items': [],
         'sources': {'a': {'returned_after_date_filter': 2, 'undated': 1, 'item_statuses': {'scored': 2}}},
         'editor_passed_over': {'2': 'less consequential'},
         'candidates': [
             {'id': '1', 'source': 'a', 'title': 'Undated', 'url': 'https://example.org/p?token=secret',
              'published_at': None, 'score': 80, 'reason': 'relevant', 'status': 'scored'},
             {'id': '2', 'source': 'a', 'title': 'Dated', 'url': 'https://example.org/q',
              'published_at': '2026-12-19', 'score': 60, 'reason': 'relevant', 'status': 'scored'},
         ]}
    out = add_selection_report(d, r, specs)
    assert out['sources']['b']['error']['http_status'] == 403
    assert out['sources']['a']['returned_after_date_filter'] == 2
    assert out['candidates'][0]['outcome'] == 'held_undated_html'
    assert out['candidates'][0]['url'] == 'https://example.org/p'
    assert out['candidates'][1]['editor_passed_over_reason'] == 'less consequential'
    assert out['candidates'][1]['outcome'] == 'scored_not_selected_or_excluded'


def test_rss_validation_distinguishes_empty_feed_from_html_and_partial_feed():
    import pytest
    from scripts.daily_pages_run import InvalidFeedResponse, validate_snapshot

    spec = {'type': 'rss'}
    assert validate_snapshot(spec, b'<rss version="2.0"><channel><title>Empty</title></channel></rss>') == []
    with pytest.raises(InvalidFeedResponse):
        validate_snapshot(spec, b'<html><body>Access denied</body></html>')
    with pytest.raises(InvalidFeedResponse):
        validate_snapshot(spec, b'')
    assert validate_snapshot(spec, b'<rss version="2.0"><channel><title>Partial</title>') == ['malformed_feed_recovered']


def test_diagnostics_records_recovered_parse_warnings_separately():
    specs = {'a': {'name': 'Feed', 'type': 'rss'}}
    report = make_fetch_report(specs, {'a': b'<rss>'}, {}, [], warnings={'a': ['malformed_feed_recovered']})
    assert report['sources']['a']['fetch'] == 'ok'
    assert report['sources']['a']['warnings'] == ['malformed_feed_recovered']
