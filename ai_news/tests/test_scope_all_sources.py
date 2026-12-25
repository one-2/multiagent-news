"""One scope rule for every source: multi-agent items, and lab procedural news."""
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from ai_news.models import Item, Source
from importlib import import_module
from ai_news.sources.base import RawItem
from ai_news.sources.rss import apply_prefilter
from ai_news.sources.seed import SEED_SOURCES

ingest = import_module('ai_news.pipeline.ingest')
SEEDED = {s['key']: s['config'] for s in SEED_SOURCES}


def test_every_seeded_source_has_the_scope_rule():
    assert {c.get('multiagent_prefilter') for c in SEEDED.values()} == {'strict'}


def _passes(title, key):
    item = SimpleNamespace(title=title, summary='')
    return bool(apply_prefilter([item], SEEDED[key]))


@pytest.mark.parametrize('title,key', [
    ('We are hiring a research engineer', 'cooperative_ai'),
    ('Announcing our 2027 summer school', 'cooperative_ai'),
    ('New funding for the lab', 'ntu_agents_lab'),
    ('Introducing our latest platform', 'simile'),
    ('1.25.0', 'farama_pettingzoo'),
    ('Cooperative AI Foundation opens applications', 'hackernews'),
    ('AI Village launches a new season', 'lesswrong_top'),
])
def test_procedural_news_of_multiagent_labs_passes(title, key):
    assert _passes(title, key)


@pytest.mark.parametrize('title,key', [
    ('A note on single-model calibration', 'cooperative_ai'),
    ('We are hiring a research engineer', 'openai'),
    ('Announcing a faster coding agent', 'hackernews'),
    ('v2.11.0', 'bytedance_deerflow'),
    ('A new funding round', 'venturebeat_ai'),
])
def test_other_items_do_not_pass(title, key):
    assert not _passes(title, key)


@pytest.mark.parametrize('kind,config', [
    ('web_search', SEEDED['web_search']), ('hackernews', SEEDED['hackernews']), ('x', {}),
])
async def test_ingest_applies_the_rule_to_every_adapter(session, monkeypatch, kind, config):
    session.add(Source(key=kind, name=kind, type=kind, config=config))
    await session.flush()

    class Adapter:
        async def fetch_new(self, source, since):
            return [RawItem(url=f'https://example.org/{n}', title=title, source_key=source.key)
                    for n, title in enumerate(['A coding agent', 'Agent swarms in the wild'])]

    monkeypatch.setattr(ingest, 'get_adapter', lambda kind: Adapter())
    monkeypatch.setattr(ingest, 'has_adapter', lambda kind: True)
    await ingest.ingest(session)
    assert (await session.execute(select(Item.title))).scalars().all() == ['Agent swarms in the wild']
