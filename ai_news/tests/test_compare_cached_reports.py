import pytest
from scripts.compare_cached_reports import compare


def test_compare_exposes_candidates_editions_and_cost_caveat():
    a = {'candidates': [{'url': 'https://a', 'score': 30, 'status': 'rejected'}, {'url': 'https://b', 'score': 80}], 'selected_items': [{'url': 'https://b', 'title': 'B'}], 'recorded_cost_usd': 0.1}
    b = {'candidates': [{'url': 'https://a', 'score': 90, 'status': 'selected'}, {'url': 'https://c'}], 'selected_items': [{'url': 'https://a', 'title': 'A'}], 'recorded_cost_usd': 0.2}
    result = compare(a, b)
    assert not result['candidate_urls_match']
    assert result['candidate_only_left'] == ['https://b']
    assert result['candidate_only_right'] == ['https://c']
    assert result['selected_only_right'][0]['title'] == 'A'
    assert result['candidate_verdict_differences'][0]['left']['score'] == 30
    assert 'do not verify' in result['warning'] and 'issue #4' in result['warning']


def test_duplicate_or_missing_candidates_are_rejected():
    a = {'candidates': [{'url': 'x'}, {'url': 'x'}], 'selected_items': []}
    with pytest.raises(ValueError, match='duplicate'):
        compare(a, {'candidates': [], 'selected_items': []})
    with pytest.raises(ValueError, match='must be a list'):
        compare({}, {'candidates': [], 'selected_items': []})


def test_manifests_show_whether_inputs_are_the_same():
    base = {'candidates': [], 'selected_items': []}
    a = {**base, 'manifest': {'snapshots_sha256': {'x': '1'}}}
    assert compare(a, a)['same_input_snapshots'] is True
    assert compare(a, {**base, 'manifest': {'snapshots_sha256': {'x': '2'}}})['same_input_snapshots'] is False
    assert compare(a, base)['same_input_snapshots'] is None
