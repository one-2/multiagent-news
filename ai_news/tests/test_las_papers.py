"""Per-paper ingestion from las-new-papers day files, offline."""

import importlib
import json
from datetime import datetime, timezone

import httpx
import pytest
from sqlalchemy import select

from ai_news.anomalies import drain_anomalies
from ai_news.models import Item, Source
from ai_news.sources import las_papers

ingest_module = importlib.import_module("ai_news.pipeline.ingest")


def _paper(**over):
    return {"arxiv_id": "2612.00001v2", "title": "Agent  swarms", "authors": ["A", "B"],
            "published": "2026-12-17T08:00:00Z", "abstract": "Many agents.",
            "one_sentence": "Studies swarms.", **over}


def test_parse_day_keeps_evidence_and_skips_bad_papers():
    content = json.dumps({"papers": [_paper(), _paper(arxiv_id="x"), _paper(title=""),
                                     _paper(published=None), "junk"]})
    (item,) = las_papers.parse_day(content)
    assert item.url == "https://arxiv.org/abs/2612.00001"
    assert (item.title, item.author) == ("Agent swarms", "A, B")
    assert item.published_at.date().isoformat() == "2026-12-17"
    assert item.summary.startswith("Many agents.") and "model-written" in item.summary


@pytest.mark.parametrize("abstract, kept", [
    ("A swarm of agents forms conventions.", True),
    ("Populations of LLM agents trade in a market.", True),
    ("We train one LLM agent to use tools.", False),
    ("A matching market with many human buyers.", False),
])
def test_large_scale_filter(abstract, kept):
    content = json.dumps({"papers": [_paper(title="Paper", abstract=abstract)]})
    assert bool(las_papers.parse_day(content, large_scale_only=True)) is kept


@pytest.mark.parametrize("content", ["not json", "[]", '{"papers": 3}'])
def test_parse_day_rejects_a_malformed_file(content):
    with pytest.raises(ValueError):
        las_papers.parse_day(content)


async def test_rerun_and_old_roundups_do_not_duplicate(session, monkeypatch):
    calls = []

    async def get(url, **kwargs):
        calls.append(url)
        request = httpx.Request("GET", url)
        if len(calls) % 6 == 1:  # one broken file
            return httpx.Response(200, content=b"<html>", request=request)
        if len(calls) % 6 == 2:  # one day without a run
            raise httpx.HTTPStatusError("gone", request=request,
                                        response=httpx.Response(404, request=request))
        return httpx.Response(200, content=json.dumps({"papers": [_paper()]}).encode(),
                              request=request)

    monkeypatch.setattr(las_papers, "get_with_retry", get)
    source = Source(key="las_new_papers", name="papers", type="las_papers",
                    url="https://example.org/data/", config={})
    roundup = Item(url="https://largeagentsystems.org/papers#2026-12-17",
                   title="old daily roundup", categories={},
                   published_at=datetime(2026, 12, 17, tzinfo=timezone.utc))
    session.add_all([source, roundup])
    await session.flush()
    drain_anomalies()

    assert len(await ingest_module.ingest(session)) == 1
    assert await ingest_module.ingest(session) == []  # incremental rerun
    urls = sorted((await session.execute(select(Item.url))).scalars())
    assert urls == ["https://arxiv.org/abs/2612.00001",
                    "https://largeagentsystems.org/papers#2026-12-17"]
    (note,) = drain_anomalies()
    assert note["message"] == "source las_new_papers: 1 day file(s) unreadable"
