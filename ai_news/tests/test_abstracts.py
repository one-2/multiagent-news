import json
import urllib.request

from ai_news.abstracts import arxiv_id, stored_abstract
from ai_news.llm import prompts
from scripts.publish_pages import fetch_abstracts, parse_abstracts, publish

URL = "https://arxiv.org/abs/2612.31265"


def test_only_a_preprint_source_holds_an_abstract():
    assert arxiv_id(URL + "v2") == arxiv_id("https://arxiv.org/pdf/2612.31265.pdf") == "2612.31265"
    assert arxiv_id("https://example.org/abs/2612.31265") is None
    assert stored_abstract("arxiv_ma", URL, "Agents\n talk.") == "Agents talk."
    assert stored_abstract("las_new_papers", URL,
                           "Agents talk.\n\nScraper summary (model-written): x") == "Agents talk."
    assert stored_abstract("hackernews", URL, "a model-written line") is None
    assert stored_abstract("arxiv_ma", "https://example.org/a", "text") is None
    assert stored_abstract("arxiv_ma", URL, "") is None


def test_the_editor_is_told_to_write_no_blurb_for_a_stored_abstract():
    candidate = {"item_id": "a", "title": "t", "url": URL, "summary": "s", "relevance_score": 80}
    mark = 'blurb: not needed \u2014 return "blurb": ""'
    assert mark in prompts.format_assembly_user_prompt([{**candidate, "has_abstract": True}], [], 3)
    assert mark not in prompts.format_assembly_user_prompt([candidate], [], 3)


def test_arxiv_reply_gives_abstracts_and_skips_errors():
    reply = (b'<feed xmlns="http://www.w3.org/2005/Atom">'
             b'<entry><id>http://arxiv.org/abs/2612.31265v2</id><summary>  A &lt;b&gt;\n text. </summary></entry>'
             b'<entry><id>http://arxiv.org/api/errors#x</id><summary>bad id</summary></entry></feed>')
    assert parse_abstracts(reply) == {"2612.31265": "A <b> text."}


def test_failed_request_gives_no_abstracts(monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    assert fetch_abstracts(["2612.31265"]) == {}


def test_publish_shows_escaped_abstracts_in_old_and_new_editions(tmp_path):
    site = tmp_path / "site"
    path = tmp_path / "report.json"
    story = {"title": "Paper", "url": URL, "blurb": "machine summary", "source": "arxiv_ma"}
    post = {"title": "Post", "url": "https://example.org/a", "blurb": "post summary"}
    asked = []

    def publish_day(day, fetch):
        path.write_text(json.dumps({"run_date": day, "selected_items": [story, post]}))
        publish(path, site, fetch=fetch)

    publish_day("2026-12-19", lambda ids: {})
    assert "machine summary" in (site / "editions/2026-12-19.html").read_text()

    def fetch(ids):
        asked.append(ids)
        return {"2612.31265": "<script>alert(1)</script> & abstract"}

    publish_day("2026-12-20", fetch)
    assert asked == [["2612.31265"]]
    for name in ("index.html", "editions/2026-12-19.html", "editions/2026-12-20.html", "feed.xml"):
        text = (site / name).read_text()
        assert "<script>alert" not in text and "machine summary" not in text
        assert "post summary" in text and "abstract" in text
    assert "&lt;script&gt;" in (site / "index.html").read_text()

    # A stored abstract is not asked for again.
    publish_day("2026-12-20", fetch)
    saved = json.loads((site / "editions/2026-12-19.json").read_text())
    assert saved["selected_items"][0]["abstract"].endswith("& abstract")
    assert len(asked) == 2  # only the story of the rewritten report


async def test_assembly_stores_the_abstract_and_marks_the_candidate(session):
    from datetime import datetime, timezone

    from sqlalchemy import select

    from ai_news.llm.provider import StubProvider
    from ai_news.models import Item, ItemStatus, Source
    from ai_news.pipeline.assemble import assemble_issue

    class Recording(StubProvider):
        async def assemble(self, candidates, *args, **kwargs):
            self.marks = {c.title: c.has_abstract for c in candidates}
            return await super().assemble(candidates, *args, **kwargs)

    source = Source(key="arxiv_ma", name="arXiv", type="rss", config={})
    session.add(source)
    await session.flush()
    common = {"status": ItemStatus.SCORED, "relevance_score": 90, "categories": {},
              "published_at": datetime.now(timezone.utc)}
    session.add_all([
        Item(url=URL, title="Paper on agent teams", summary="The abstract of the paper.",
             source_id=source.id, **common),
        Item(url="https://example.org/a", title="A post on agent swarms", summary="Post text.", **common),
    ])
    await session.commit()
    provider = Recording()
    await assemble_issue(session, provider=provider)
    await session.commit()

    assert provider.marks == {"Paper on agent teams": True, "A post on agent swarms": False}
    stored = dict((await session.execute(select(Item.url, Item.blurb))).all())
    assert stored[URL] == "The abstract of the paper."
    assert stored["https://example.org/a"] != stored[URL]
