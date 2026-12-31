"""Source outcomes and web-scout link checks, offline."""

import asyncio
import importlib
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from types import SimpleNamespace

import httpx
import pytest

from ai_news import config
from ai_news.anomalies import drain_anomalies
from ai_news.pipeline import itemops
from ai_news.sources import github_releases, hf_papers, rss, web_search
from ai_news.sources.base import RawItem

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


def _feed(old=0, fresh=0):
    item = "<item><title>t</title><link>https://example.org/%s</link><pubDate>%s</pubDate></item>"
    body = "".join(item % (f"old{i}", "Wed, 01 Jan 2020 12:00:00 GMT") for i in range(old))
    body += "".join(item % (f"new{i}", format_datetime(NOW)) for i in range(fresh))
    return f'<rss version="2.0"><channel>{body}</channel></rss>'.encode()


def _counts(key):
    outcome = ingest.source_outcomes[key]
    return outcome["status"], outcome["returned"], outcome["too_old"]


@pytest.mark.parametrize("old, fresh, expected", [
    (0, 0, ("empty", 0, 0)),
    (2, 0, ("empty", 0, 2)),
    (2, 1, ("ok", 1, 2)),
])
async def test_feed_counts_only_its_old_entries(monkeypatch, old, fresh, expected):
    async def get(url, **kwargs):
        return httpx.Response(200, content=_feed(old, fresh))

    monkeypatch.setattr(rss, "get_with_retry", get)
    source = SimpleNamespace(key="feed", type="rss", config={}, url="https://example.org/feed")
    await ingest._fetch_source(source, None)
    assert _counts("feed") == expected
    drain_anomalies()


async def test_concurrent_sources_keep_separate_old_counts(monkeypatch):
    feeds = {"https://example.org/one": _feed(old=1, fresh=1),
             "https://example.org/three": _feed(old=3)}
    started, both = [], asyncio.Event()

    async def get(url, **kwargs):
        started.append(url)
        if len(started) == len(feeds):
            both.set()
        await asyncio.wait_for(both.wait(), 5)  # both counts are open at once
        return httpx.Response(200, content=feeds[url])

    monkeypatch.setattr(rss, "get_with_retry", get)
    await asyncio.gather(*[
        ingest._fetch_source(SimpleNamespace(key=key, type="rss", config={},
                                             url=f"https://example.org/{key}"), None)
        for key in ("one", "three")])
    assert _counts("one") == ("ok", 1, 1)
    assert _counts("three") == ("empty", 0, 3)
    drain_anomalies()


def _release(tag, date):
    return {"draft": False, "prerelease": False, "name": f"v{tag}", "body": "Adds subagents.",
            "published_at": date,
            "html_url": f"https://github.com/MoonshotAI/kimi-code/releases/tag/v{tag}"}


def _paper(number, date):
    return {"paper": {"id": f"2601.0000{number}", "title": "A multi-agent system",
                      "summary": "Multi-agent LLM coordination.",
                      "publishedAt": date, "submittedOnDailyAt": date}}


@pytest.mark.parametrize("module, kind, row", [
    (github_releases, "github_releases", _release),
    (hf_papers, "hf_papers", _paper),
])
async def test_json_adapters_count_their_old_entries(monkeypatch, module, kind, row):
    old = "2020-01-01T12:00:00Z"
    rows = [row(1, old), row(2, old), row(3, NOW.isoformat())]

    async def get(url, **kwargs):
        return httpx.Response(200, json=rows)

    monkeypatch.setattr(module, "get_with_retry", get)
    source = SimpleNamespace(key=kind, type=kind, config={}, url="https://example.org/api")
    await ingest._fetch_source(source, None)
    assert _counts(kind) == ("ok", 1, 2)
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
    assert outcomes == {"good": "verified", "old": "rejected_stale", "gone": "rejected_dead_link",
                        "slow": "unverified", "admin": "rejected_refused_url"}
    assert all(c["reported_date"] or c["url"].endswith("admin") for c in web_search.scout_checks)
    assert ingest.source_outcomes["scout"]["status"] == "partial"
    drain_anomalies()


def _scout_source(key="scout", **cfg):
    return SimpleNamespace(key=key, type="web_search", config=cfg, url=None)


def _provider(monkeypatch, results, *, failing=()):
    class Provider:
        async def search_web(self, *, label=None, **kwargs):
            if label in failing:
                raise TimeoutError("slow")
            return results

    monkeypatch.setattr("ai_news.llm.provider.get_provider", lambda: Provider())
    monkeypatch.setattr(config, "SCOUT_VERIFY_URLS", True)
    web_search.scout_checks.clear()
    drain_anomalies()


async def test_one_failed_scout_does_not_hide_the_others(monkeypatch):
    _provider(monkeypatch, [{"url": "https://x.com/a/status/1", "title": "post",
                             "summary": "model words"}], failing=("down",))
    await ingest._fetch_source(_scout_source("down"), None)
    _, items = await ingest._fetch_source(_scout_source("up"), None)
    assert ingest.source_outcomes["down"]["status"] == "failed"
    assert ingest.source_outcomes["up"]["status"] == "ok"
    # An X post is not read yet, so the model's words are not evidence.
    assert [i.summary for i in items] == [None]
    drain_anomalies()


async def test_stale_and_over_cap_scout_results_are_recorded(monkeypatch):
    _provider(monkeypatch, [
        {"url": "https://x.com/a/status/1", "title": "kept", "published_at": NOW},
        {"url": "https://x.com/a/status/2", "title": "extra", "published_at": NOW},
        {"url": "https://x.com/a/status/3", "title": "stale",
         "published_at": NOW - timedelta(days=30)},
    ])
    monkeypatch.setattr(config, "WEB_SEARCH_MAX_RESULTS", 1)
    items = await web_search.WebSearchAdapter().fetch_new(_scout_source(), NOW - timedelta(days=2))
    assert [i.title for i in items] == ["kept"]
    assert {c["title"]: c["outcome"] for c in web_search.scout_checks} == {
        "kept": "x_post_unchecked", "extra": "rejected_over_cap", "stale": "rejected_stale"}


@pytest.mark.parametrize("results, cfg", [
    ([], {}),  # empty input
    ([{"url": "https://example.org/a", "title": "t"}], {"max_uses": 0}),  # zero count
    ([None, "x", {"url": "https://example.org/a"}], {}),  # malformed results
])
async def test_scout_edge_inputs_give_no_items(monkeypatch, results, cfg):
    _provider(monkeypatch, results)
    assert await web_search.WebSearchAdapter().fetch_new(_scout_source(**cfg), None) == []
    assert list(web_search.scout_checks) == []


@pytest.mark.parametrize("page, summary", [
    ('<meta property="og:description" content="Real words.', None),  # unclosed
    ('<meta property="og:description" content="Real words.">', "Real words."),
])
async def test_model_special_tokens_never_become_the_summary(monkeypatch, page, summary):
    async def fetch(url):
        return page

    monkeypatch.setattr(itemops, "_fetch_page_html", fetch)
    _provider(monkeypatch, [{"url": "https://example.org/a", "title": "<|im_end|>",
                             "summary": "<|im_start|>system"}])
    items = await web_search.WebSearchAdapter().fetch_new(_scout_source(), None)
    assert [i.summary for i in items] == [summary]


def test_scope_rejects_keep_evidence_and_date():
    item = RawItem(url="https://example.org/a", title="Cooking news", source_key="feed",
                   summary="Soup.", published_at=NOW)
    rss.scope_rejects.clear()
    assert rss.apply_prefilter([item], {"multiagent_prefilter": True}) == []
    assert list(rss.scope_rejects) == [{
        "source": "feed", "url": item.url, "title": item.title, "summary": "Soup.",
        "published_at": NOW.isoformat()}]
