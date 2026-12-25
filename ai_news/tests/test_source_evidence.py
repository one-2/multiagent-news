"""Source outcomes and web-scout link checks, offline."""

import importlib
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest

from ai_news import config
from ai_news.anomalies import drain_anomalies
from ai_news.pipeline import itemops
from ai_news.sources import rss, web_search

ingest = importlib.import_module("ai_news.pipeline.ingest")

NOW = datetime.now(timezone.utc)


def _status_error(code):
    request = httpx.Request("GET", "https://example.org/x")
    return httpx.HTTPStatusError("boom", request=request,
                                 response=httpx.Response(code, request=request))


@pytest.mark.parametrize("answer, status", [
    (_status_error(403), "failed"),
    (TimeoutError("slow"), "failed"),
    (b"<html>blocked by proxy</html>", "failed"),
    (b'<rss version="2.0"><channel></channel></rss>', "empty"),
    (b'<rss version="2.0"><channel><item><title>t</title>'
     b'<link>https://example.org/a</link></item></channel></rss>', "ok"),
])
async def test_rss_outcome_separates_failure_from_no_news(monkeypatch, answer, status):
    async def get(url, **kwargs):
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(200, content=answer)

    monkeypatch.setattr(rss, "get_with_retry", get)
    source = SimpleNamespace(key="feed", type="rss", config={}, url="https://example.org/feed")
    await ingest._fetch_source(source, None)
    outcome = ingest.source_outcomes["feed"]
    assert outcome["status"] == status
    assert outcome["undated"] == (1 if status == "ok" else 0)  # missing date is counted
    drain_anomalies()


async def test_scout_links_are_checked_before_summaries_count(monkeypatch):
    pages = {
        "https://example.org/good": '<meta property="og:title" content="Real title">'
                                    '<meta property="og:description" content="Real words.">',
        "https://example.org/old": '<meta property="article:published_time" content="2020-01-01">',
    }

    async def fetch(url):
        if url in pages:
            return pages[url]
        if url.endswith("/gone"):
            raise _status_error(404)
        raise TimeoutError("slow")

    class Provider:
        async def search_web(self, **kwargs):
            return [{"url": f"https://example.org/{name}", "title": name,
                     "summary": "model words", "published_at": NOW}
                    for name in ("good", "old", "gone", "slow")] + [
                {"url": "http://127.0.0.1/admin", "title": "private"}]

    monkeypatch.setattr(config, "SCOUT_VERIFY_URLS", True)
    monkeypatch.setattr(config, "WEB_SEARCH_MAX_RESULTS", 10)
    monkeypatch.setattr(itemops, "_fetch_page_html", fetch)
    monkeypatch.setattr("ai_news.llm.provider.get_provider", lambda: Provider())
    web_search.scout_checks.clear()
    drain_anomalies()

    source = SimpleNamespace(key="scout", type="web_search", config={}, url=None)
    _, items = await ingest._fetch_source(source, SimpleNamespace(last_seen_at=NOW - timedelta(days=2)))

    got = {i.url.rsplit("/", 1)[-1]: (i.title, i.summary) for i in items}
    assert got == {"good": ("Real title", "Real words."), "slow": ("slow", None)}
    outcomes = {c["url"].rsplit("/", 1)[-1]: c["outcome"] for c in web_search.scout_checks}
    assert outcomes == {"good": "verified", "old": "no_page_summary", "gone": "rejected_dead_link",
                        "slow": "unverified", "admin": "rejected_refused_url"}
    assert all(c["reported_date"] or c["url"].endswith("admin") for c in web_search.scout_checks)
    assert ingest.source_outcomes["scout"]["status"] == "partial"
    drain_anomalies()
