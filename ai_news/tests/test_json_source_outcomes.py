"""A JSON source that cannot be read is "failed", not "empty". Offline."""

import importlib
from types import SimpleNamespace

import httpx
import pytest

from ai_news.anomalies import drain_anomalies
from ai_news.sources import github_releases, hackernews, hf_papers

ingest = importlib.import_module("ai_news.pipeline.ingest")

SOURCES = [(hackernews, "hackernews", b'{"hits": []}'), (hf_papers, "hf_papers", b"[]"),
           (github_releases, "github_releases", b"[]")]


@pytest.mark.parametrize("module, kind, no_news", SOURCES)
@pytest.mark.parametrize("answer", [
    b"<html>blocked by proxy</html>", b'{"message": "rate limit"}',
    TimeoutError("slow"), None,
])
async def test_outcome_separates_failure_from_no_news(monkeypatch, module, kind, no_news, answer):
    async def get(url, **kwargs):
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(200, content=no_news if answer is None else answer)

    monkeypatch.setattr(module, "get_with_retry", get)
    source = SimpleNamespace(key=kind, type=kind, config={}, url="https://example.org/api")
    await ingest._fetch_source(source, None)
    outcome = ingest.source_outcomes[kind]
    drain_anomalies()

    if answer is None:
        assert (outcome["status"], outcome["notes"]) == ("empty", [])
    else:
        assert outcome["status"] == "failed"
        assert kind in outcome["notes"][0]
