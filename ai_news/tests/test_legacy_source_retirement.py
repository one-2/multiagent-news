"""Upgrades retire old defaults while preserving current and custom sources."""

from sqlalchemy import select

from ai_news.models import Source
from ai_news.sources.seed import RETIRED_SOURCE_KEYS, SEED_SOURCES, ensure_sources_seeded


async def test_legacy_defaults_retired_without_touching_custom_sources(session):
    assert not RETIRED_SOURCE_KEYS.intersection(s["key"] for s in SEED_SOURCES)
    for key, source_type in [("las_papers", "rss"), ("china_labs", "web_search"), ("arxiv", "rss"),
                             ("anthropic_news", "html"), ("my_custom_source", "rss")]:
        session.add(Source(key=key, name=key, type=source_type, enabled=True))
    await session.flush()

    await ensure_sources_seeded(session)
    await ensure_sources_seeded(session)
    rows = {s.key: s for s in (await session.execute(select(Source))).scalars()}
    assert all(not rows[key].enabled for key in ("las_papers", "china_labs", "arxiv", "anthropic_news"))
    assert rows["my_custom_source"].enabled
    assert rows["arxiv_ma"].enabled
