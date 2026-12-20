import json
from unittest.mock import AsyncMock

import pytest

from ai_news.llm import ScoreInput
from ai_news.llm.provider import ClaudeProvider, LLMAccountError


def candidates(n):
    return [ScoreInput(item_id=str(i), title='title', url=f'https://example.test/{i}') for i in range(n)]


def rows(*ids):
    return json.dumps([{'item_id': str(i), 'relevance_score': 70} for i in ids])


def test_missing_and_ambiguous_ids_are_not_zero_scores():
    p = ClaudeProvider.__new__(ClaudeProvider)
    data = '[{"item_id":"0","relevance_score":0},{"item_id":"1","relevance_score":90},{"item_id":"1","relevance_score":10},{"item_id":"2","relevance_score":"bad"},{"item_id":"unexpected","relevance_score":99}]'
    result = p._parse_score_group(candidates(4), data)
    assert [(r.item_id, r.relevance_score) for r in result] == [('0', 0)]


async def test_retry_only_missing_rows_and_ignore_unexpected_ids():
    p = ClaudeProvider(api_key='sk-ant-test', use_batch=False)
    p.scoring_openrouter_model = None
    p._score_groups_sync = AsyncMock(side_effect=[[rows(0, 1)], [rows(2, 3, 99)]])
    result = await p.score_items(candidates(4))
    assert {r.item_id for r in result} == {'0', '1', '2', '3'}
    assert [i.item_id for i in p._score_groups_sync.await_args_list[1].args[0][0]] == ['2', '3']


async def test_malformed_response_retried_in_small_bounded_groups():
    p = ClaudeProvider(api_key='sk-ant-test', use_batch=False)
    p.scoring_openrouter_model = None
    # Three initial 12-item groups; cap retry to eight four-item requests.
    p._score_groups_sync = AsyncMock(side_effect=[['broken'] * 3, [rows()] * 8])
    assert await p.score_items(candidates(36)) == []
    retry = p._score_groups_sync.await_args_list[1].args[0]
    assert len(retry) == 8 and all(len(batch) == 4 for batch in retry)


async def test_transport_outage_does_not_fan_out_and_account_error_propagates():
    p = ClaudeProvider(api_key='sk-ant-test', use_batch=False)
    p.scoring_openrouter_model = None
    p._score_groups_sync = AsyncMock(return_value=[None])
    assert await p.score_items(candidates(2)) == []
    assert p._score_groups_sync.await_count == 1
    p._score_groups_sync = AsyncMock(side_effect=[[rows(0)], LLMAccountError('account')])
    with pytest.raises(LLMAccountError):
        await p.score_items(candidates(2))
