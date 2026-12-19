from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from ai_news.pipeline.assemble import _confirmed_recent


def test_automatic_news_needs_a_recent_publication_date():
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=2)
    make = lambda published, pick=False: SimpleNamespace(published_at=published, maintainer_pick=pick, source=SimpleNamespace(type="html"))
    assert _confirmed_recent(make(now), cutoff)
    assert _confirmed_recent(make(now.replace(tzinfo=None)), cutoff)
    assert not _confirmed_recent(make(now - timedelta(days=3)), cutoff)
    assert not _confirmed_recent(make(None), cutoff)
    assert _confirmed_recent(make(None, pick=True), cutoff)


async def test_editor_can_decline_all_candidates(monkeypatch):
    from unittest.mock import AsyncMock
    from ai_news import config
    from ai_news.llm.provider import AssembleCandidate, ClaudeProvider

    monkeypatch.setattr(config, 'ASSEMBLY_WEB_SEARCH', False)
    provider = ClaudeProvider(api_key='sk-ant-test')
    provider._complete = AsyncMock(return_value='{"subject":"No suitable news", "items": []}')
    candidates = [AssembleCandidate('1', 'Unrelated news', 'https://example.org', relevance_score=50)]
    result = await provider.assemble(candidates, recent=[], target=3)
    assert result.items == []
