"""Tests for the public 'Our sources' page (routes + templates + nav)."""

import re
from types import SimpleNamespace as NS

from server import sources_routes, templates


def _body(resp) -> str:
    return resp.body.decode("utf-8")


# --- catalog assembly (pure) ------------------------------------------------


def test_homepage_derives_site_root_from_feed_url():
    # Feed URLs (…/feed.xml) collapse to the readable site root.
    assert sources_routes._homepage("https://metr.org/feed.xml") == "https://metr.org/"
    assert (
        sources_routes._homepage("https://www.lesswrong.com/feed.xml")
        == "https://www.lesswrong.com/"
    )
    # No / odd url → safe fallback, never a feed-only dead end.
    assert sources_routes._homepage(None) == "#"
    assert sources_routes._homepage("not-a-url") == "#"


def test_rss_groups_canonical_category_order_and_drop_web_search():
    groups = sources_routes.rss_groups()
    labels = [label for label, _ in groups]
    assert labels == [
        "Frontier & multi-agent labs",
        "LargeAgentSystems.org & research orgs",
        "Agent governance & protocols",
        "Papers, forums & discussion",
        "Newsletters, Substacks & media",
    ]
    flat = {name: url for _, rows in groups for name, url in rows}
    for name in ("Anthropic", "OpenAI", "Artificial Societies", "Andon Labs",
                 "GovAI", "arXiv (cs.MA · cs.GT)", "Hacker News",
                 "Astral Codex Ten"):
        assert name in flat, name
    assert flat["OpenAI"] == "https://openai.com/"
    assert flat["Anthropic"] == "https://www.anthropic.com/"
    assert "Web search" not in flat

def test_real_seed_homepages_are_clean():
    """Lock the link-derivation invariant against the *real* seed list.

    RSS rows store a machine feed URL, so their link must collapse to a clean
    https site root on the feed's own domain (guards against an off-domain
    aggregator feed deriving a wrong homepage). html/web_search rows store a real
    human page, so their link is shown as-is and only needs to be a valid http(s)
    URL on the source's own host.
    """
    from urllib.parse import urlparse

    from ai_news.models import SourceType
    from ai_news.sources.seed import SEED_SOURCES, SOURCE_ORG_LABELS

    by_name = {s["name"]: s for s in SEED_SOURCES}
    # Collapsed multi-blog companies render a curated (label, link) instead of a
    # single seed row, so validate those against the org table, not a per-blog spec.
    org_links = {label: link for label, link in SOURCE_ORG_LABELS.values()}
    # A grouped scout split into per-lab lines (the Chinese labs) renders its own
    # curated (name, link) pairs — validate those as clean https, not per-spec.
    explicit = {name: url for s in SEED_SOURCES for name, url in (s.get("display_rows") or [])}
    for _, rows in sources_routes.rss_groups():
        for name, url in rows:
            parsed = urlparse(url)
            assert parsed.scheme == "https" and parsed.netloc, url
            if name in org_links:
                assert url == org_links[name], name  # the curated company page
                assert "feed" not in url and "rss" not in url, url
                continue
            if name in explicit:
                assert url == explicit[name], name  # the curated per-lab page
                continue
            spec = by_name[name]
            # link lives on the source's own host
            assert parsed.netloc == urlparse(spec["url"]).netloc, name
            has_feed_url = bool((spec.get("config") or {}).get("feed_url"))
            if str(spec["type"]) == str(SourceType.RSS) and not has_feed_url:
                assert parsed.path == "/" and url.endswith("/"), url  # collapsed to root
                assert "feed" not in url and "rss" not in url, url
            else:
                # html / web_search / RSS-with-feed_url rows are shown as-is
                # (their url already is the human page)
                assert url == spec["url"], (name, url)


def test_x_accounts_excludes_disabled_adversarial_handle():
    people = sources_routes.x_accounts()
    names = {n for n, _ in people}
    urls = {u for _, u in people}
    assert "Andrej Karpathy" in names
    # frontier-lab CEOs/CTOs were added as individuals
    assert {"Demis Hassabis", "Dario Amodei"} <= names
    assert all(u.startswith("https://x.com/") for u in urls)
    # @elder_plinius (X_ACCOUNTS_DISABLED) must not be advertised publicly.
    assert not any("elder_plinius" in u for u in urls)
    assert "Pliny the Liberator" not in names
    # @sama / @elonmusk were removed (X_RETIRED_SOURCE_KEYS) — not advertised;
    # @DavidSKrueger likewise since the 2026-09-11 retro.
    assert not {"Sam Altman", "Elon Musk", "David Krueger"} & names


def test_x_org_accounts_lists_official_company_handles():
    orgs = sources_routes.x_org_accounts()
    by_name = dict(orgs)
    assert by_name["Anthropic"] == "https://x.com/AnthropicAI"
    assert by_name["OpenAI"] == "https://x.com/OpenAI"
    assert by_name["NVIDIA"] == "https://x.com/nvidia"
    # orgs and individuals are disjoint sets (no company listed as a person)
    people_names = {n for n, _ in sources_routes.x_accounts()}
    assert not (set(by_name) & people_names)


def test_wordpress_com_blocked_rows_read_their_reachable_feeds():
    """WordPress.com has bot-challenged every client since 2026-10-06 (curl
    and its REST API included): Zvi reads his LessWrong author feed while
    /sources keeps linking his own site, SemiAnalysis its newsletter feed.
    A row quietly pointed back at a *.wordpress.com feed polls a 403."""
    from urllib.parse import urlparse

    from ai_news.sources.rss import RSSAdapter
    from ai_news.sources.seed import SEED_SOURCES

    by_key = {s["key"]: s for s in SEED_SOURCES}
    feed = lambda key: RSSAdapter()._feed_url(  # noqa: E731 — what the adapter polls
        NS(url=by_key[key]["url"], config=by_key[key].get("config") or {}))
    assert feed("thezvi").startswith("https://www.lesswrong.com/feed.xml?userId=")
    assert urlparse(by_key["thezvi"]["url"]).hostname == "thezvi.substack.com"
    assert "semianalysis" not in by_key  # retired in the multi-agent retarget


def test_lesswrong_karma_feed_is_the_current_lesswrong_row():
    """The current catalog polls the community karma-threshold feed."""
    from urllib.parse import parse_qs, urlparse

    from ai_news.sources.rss import RSSAdapter
    from ai_news.sources.seed import SEED_SOURCES

    by_key = {s["key"]: s for s in SEED_SOURCES}
    top = by_key["lesswrong_top"]
    feed = urlparse(RSSAdapter()._feed_url(
        NS(url=top["url"], config=top.get("config") or {})))
    assert feed.hostname == "www.lesswrong.com" and feed.path == "/feed.xml"
    assert parse_qs(feed.query) == {"view": ["community-rss"], "karmaThreshold": ["75"]}
    forums = dict(sources_routes.rss_groups())["Papers, forums & discussion"]
    assert [name for name, _ in forums if name.startswith("LessWrong")] == [
        "LessWrong (posts past 75 karma)", "LessWrong (posts past 30 karma)",
        "LessWrong (recent posts)"]


def test_x_org_accounts_carry_the_2026_11_20_additions():
    """Goodfire and Epoch are polled at their sites; their X accounts carry
    the launch threads and benchmark posts the site rows cannot."""
    by_name = dict(sources_routes.x_org_accounts())
    assert by_name["Goodfire"] == "https://x.com/GoodfireAI"
    assert by_name["Epoch AI"] == "https://x.com/EpochAIResearch"


def test_seed_list_integrity():
    """Mechanical invariants over the whole seed list — with ~80 rows, eyeballs
    no longer catch a duplicated key, a missing config, or a typo'd type."""
    import re

    from ai_news.models import SourceType
    from ai_news.sources.seed import RETIRED_SOURCE_KEYS, SEED_SOURCES

    keys = [s["key"] for s in SEED_SOURCES]
    names = [s["name"] for s in SEED_SOURCES]
    assert len(keys) == len(set(keys)), "duplicate seed keys"
    assert len(names) == len(set(names)), "duplicate seed names"
    # A retired key must never reappear in the seed list: the force-disable
    # pass reads the pre-insert snapshot, so a re-added key would seed enabled
    # on fresh DBs but stay disabled on provisioned ones — divergent behaviour.
    assert not (RETIRED_SOURCE_KEYS & set(keys)), "retired key back in seed list"

    known_types = {str(t) for t in SourceType}
    for spec in SEED_SOURCES:
        t = str(spec["type"])
        assert t in known_types, (spec["key"], t)
        cfg = spec.get("config") or {}
        if t == str(SourceType.RSS):
            # a fetchable feed: either the url itself or an explicit feed_url
            assert spec.get("url") or cfg.get("feed_url"), spec["key"]
        elif t == str(SourceType.HTML):
            assert spec.get("url"), spec["key"]
            # every html row scopes what counts as a post — and compiles
            if cfg.get("index_format"):
                assert cfg["index_format"] in {"apollo", "iiia", "palisade", "transluce"}, spec["key"]
            else:
                assert cfg.get("link_pattern"), spec["key"]
                re.compile(cfg["link_pattern"])
        elif t == str(SourceType.WEB_SEARCH) and spec["key"] != "web_search":
            # every scoped search says what it's looking for, with a bounded
            # per-run search budget (the general scout keeps the full default)
            assert cfg.get("query"), spec["key"]
            assert isinstance(cfg.get("max_uses"), int) and cfg["max_uses"] >= 1, spec["key"]
        # a second feed of a publication names a row that exists, not itself
        alias = cfg.get("same_publication_as")
        if alias is not None:
            assert alias in keys and alias != spec["key"], spec["key"]


# --- route ------------------------------------------------------------------


async def test_sources_page_renders_known_sources_and_groups():
    resp = await sources_routes.sources_page()
    html = _body(resp)
    assert resp.status_code == 200
    # a source from each editorial group + an X account (org + person merged)
    assert "LessWrong" in html
    assert "Astral Codex Ten" in html
    assert "Anthropic" in html  # frontier-lab company (collapsed labs row)
    assert "GovAI" in html  # current governance source
    assert "Andrej Karpathy" in html  # a person
    # group headers for the 5 canonical sections (AISI/benchmarks/papers folded in)
    assert "Frontier &amp; multi-agent labs" in html
    assert "Agent governance &amp; protocols" in html
    assert "Newsletters, Substacks &amp; media" in html
    assert "On X / Twitter" in html  # single merged X section
    # RSS rows link to the site root, not the raw feed
    assert 'href="https://www.lesswrong.com/"' in html
    assert not re.search(r'href="https?://[^"]*feed\.xml', html)
    # Companies we poll across several blogs collapse to one entry linking to the
    # company page; the per-blog names/links are gone from the public page.
    assert 'href="https://www.anthropic.com/"' in html
    assert "Anthropic Research" not in html and "Anthropic Engineering" not in html
    assert 'href="https://www.anthropic.com/news"' not in html
    assert 'href="https://deepmind.google/"' in html  # Google collapsed to one row


async def test_sources_page_carries_canonical(monkeypatch):
    """/sources is in the sitemap, so it names its canonical URL like the archive."""
    from ai_news import config

    monkeypatch.setattr(config, "APP_BASE_URL", "https://news.example", raising=False)
    html = _body(await sources_routes.sources_page())
    assert '<link rel="canonical" href="https://news.example/sources">' in html


async def test_sources_page_notes_the_broader_search():
    """The user-facing promise: we also search beyond the named list."""
    html = _body(await sources_routes.sources_page())
    assert "Wide net" in html
    assert "web search" in html.lower()
    assert "Google" in html
    assert "trend" in html.lower()
    assert "prediction market" in html.lower()
    assert "manifold.markets" in html


# --- templates (pure) -------------------------------------------------------


def test_render_sources_page_escapes_names():
    groups = [("Bad &<group>", [('Evil <script>alert(1)</script>', "https://e.test/")])]
    html = templates.render_sources_page(groups, [])
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    assert "&lt;group&gt;" in html


def test_render_sources_page_neutralises_non_http_url():
    groups = [("Group", [("Sneaky", "javascript:alert(1)")])]
    html = templates.render_sources_page(groups, [])
    assert "javascript:alert(1)" not in html
    assert 'href="#"' in html
    assert "Sneaky" in html  # name still renders


def test_render_sources_page_counts_named_sources_in_lede():
    groups = [("A", [("one", "https://1.test/"), ("two", "https://2.test/")])]
    html = templates.render_sources_page(groups, [("three", "https://x.com/three")])
    assert "3+ hand-picked sources" in html


def test_render_sources_page_omits_x_section_when_empty():
    html = templates.render_sources_page([("A", [("one", "https://1.test/")])], [])
    assert "On X / Twitter" not in html


def test_render_sources_page_merges_orgs_and_people_in_one_x_section():
    # The route concatenates org + individual accounts into a single list; the
    # template renders exactly one X section for all of them.
    html = templates.render_sources_page(
        [("A", [("one", "https://1.test/")])],
        [("Anthropic", "https://x.com/AnthropicAI"), ("Jane Doe", "https://x.com/jane")],
    )
    assert html.count("On X / Twitter") == 1
    assert 'href="https://x.com/AnthropicAI"' in html
    assert "Anthropic" in html and "Jane Doe" in html


# --- nav wiring -------------------------------------------------------------


def test_sources_in_page_shell_nav():
    html = templates.page_shell("T", "<p>x</p>", active="sources")
    assert 'href="/sources"' in html
    # active styling applied to the Sources link
    assert 'href="/sources" class="active"' in html


def test_landing_page_links_to_sources():
    from pathlib import Path

    from server import STATIC_DIR

    index_html = Path(STATIC_DIR, "index.html").read_text()
    assert 'href="/sources"' in index_html


# --- HTTP wiring via the app ------------------------------------------------


def test_sources_endpoint_wired(client):
    r = client.get("/sources")
    assert r.status_code == 200
    assert "Our Sources" in r.text
    assert "Andrej Karpathy" in r.text
