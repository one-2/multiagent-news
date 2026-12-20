from datetime import datetime, timezone

import pytest

from ai_news.anomalies import drain_anomalies
from ai_news.sources.web_search import WebSearchAdapter


class Source:
    key = 'scout_networks'
    config = {'query': 'multi-agent systems'}
    url = None


@pytest.mark.asyncio
async def test_failed_scout_recorded_and_distinguished_from_empty(monkeypatch):
    class Provider:
        async def search_web(self, **kwargs):
            raise TimeoutError('secret response details')
    drain_anomalies()
    monkeypatch.setattr('ai_news.llm.provider.get_provider', lambda: Provider())
    assert await WebSearchAdapter().fetch_new(Source(), None) == []
    notes = drain_anomalies()
    assert any(n['stage'] == 'fetch' and n['message'] == 'web scout scout_networks failed: TimeoutError' for n in notes)
    assert all('secret response details' not in n['message'] for n in notes)

    class Empty:
        async def search_web(self, **kwargs):
            return []
    monkeypatch.setattr('ai_news.llm.provider.get_provider', lambda: Empty())
    assert await WebSearchAdapter().fetch_new(Source(), None) == []
    assert drain_anomalies() == []


@pytest.mark.asyncio
async def test_malformed_scout_hit_does_not_discard_later_results(monkeypatch):
    class Provider:
        async def search_web(self, **kwargs):
            return [{'url': [], 'title': 'broken'}, {'url': 'https://example.org/a', 'title': {'oops': 1}},
                    {'url': 'https://example.org/b', 'title': 'good', 'summary': [], 'source_name': {}, 'author': [], 'published_at': datetime(2026, 1, 1, tzinfo=timezone.utc)}]
    monkeypatch.setattr('ai_news.llm.provider.get_provider', lambda: Provider())
    result = await WebSearchAdapter().fetch_new(Source(), None)
    assert [i.url for i in result] == ['https://example.org/b']
    assert result[0].summary is None and result[0].source_label is None and result[0].author is None


@pytest.mark.asyncio
async def test_unexpected_adapter_failure_and_missing_adapter_are_visible(monkeypatch):
    import importlib
    ingest_module = importlib.import_module("ai_news.pipeline.ingest")
    _fetch_source = ingest_module._fetch_source
    from types import SimpleNamespace
    source = SimpleNamespace(key='broken_feed', type='rss')
    class Broken:
        async def fetch_new(self, source, since):
            raise ValueError('private details')
    drain_anomalies()
    monkeypatch.setattr(ingest_module, 'has_adapter', lambda _: True)
    monkeypatch.setattr(ingest_module, 'get_adapter', lambda _: Broken())
    assert await _fetch_source(source, None) == (source, [])
    notes = drain_anomalies()
    assert any(n['message'] == 'source broken_feed adapter failed: ValueError' for n in notes)
    assert all('private details' not in n['message'] for n in notes)

    monkeypatch.setattr(ingest_module, 'has_adapter', lambda _: False)
    assert await _fetch_source(source, None) == (source, [])
    assert any(n['message'] == 'source broken_feed has no adapter' for n in drain_anomalies())
