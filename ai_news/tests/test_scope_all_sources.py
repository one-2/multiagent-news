"""One scope rule for every source: multi-agent items, and lab procedural news."""
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from ai_news.llm.provider import RoundupExtract, StubProvider
from ai_news.models import Item, ItemStatus, Source
from ai_news.pipeline.roundups import explode_roundups
from importlib import import_module
from ai_news.sources.base import RawItem
from ai_news.sources.rss import apply_prefilter, scope_rejects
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
    ('Simile introduces its latest platform', 'simile'),
    ('Olas announces a funding round', 'olas_network'),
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
    ('OpenAI announces a funding round', 'olas_network'),
    ('OpenAI announces a funding round', 'simile'),
    ('Weekly AI Digest: OpenAI announces a funding round', 'venturebeat_ai'),
    ('Farama announces Gymnasium 1.3 for single-agent RL', 'hackernews'),
    ('Why GPT-4.5 refuses to write poetry', 'aivillage_blog'),
    ('EPFL drone perches on branches: new funding', 'epfl_lis'),
    ('The agentic web browser ships today', 'hackernews'),
    ('Agentic commerce: your assistant buys shoes for you', 'hackernews'),
    ('A game-theoretic approach to feature attribution', 'hf_papers'),
    ('A multiplayer game update', 'hackernews'),
    ('Zero-sum ideals in commutative rings', 'hf_papers'),
    ('Docker Swarm 28.0 released', 'hackernews'),
    ('Particle swarm optimisation for antenna design', 'hackernews'),
    ('Raises $10 million to build AI agents', 'venturebeat_ai'),
    ('Thousands of tasks for agents', 'hf_papers'),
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


@pytest.mark.parametrize('title', [
    'Scheduling for hundreds of large language model (LLM) agents',
    'Million-agent social simulation', 'Simulating one million agents', 'A thousand agents',
    'Allocation with $n$ agents', 'Consensus among LLM agents',
    'Personal AI Agents in Ride-Hailing Markets: Alignment, Autonomy, and the Price of Anarchy',
    'Solving zero-sum stochastic games',
])
def test_large_scale_and_interaction_titles_pass(title):
    assert _passes(title, 'hf_papers')


async def test_roundup_issue_is_unpacked_and_only_its_stories_are_gated(session, monkeypatch):
    """The short feed summary of an issue names no agents; its stories do."""
    config = SEEDED['importai']
    session.add(Source(key='importai', name='Import AI', type='rss', config=config))
    await session.flush()

    class Adapter:
        async def fetch_new(self, source, since):
            return apply_prefilter([RawItem(url='https://example.org/478', title='Import AI 478',
                                            source_key=source.key, summary='Evals and policy.')],
                                   source.config)

    class Provider(StubProvider):
        async def extract_roundup_items(self, roundup):
            return [RoundupExtract(url=f'https://example.org/story-{n}', title=title, summary='',
                                   source_name='Lab', author=None)
                    for n, title in enumerate(['A team of AI agents', 'A robot vacuum'])]

    monkeypatch.setattr(ingest, 'get_adapter', lambda kind: Adapter())
    monkeypatch.setattr(ingest, 'has_adapter', lambda kind: True)
    await ingest.ingest(session)
    scope_rejects.clear()
    await explode_roundups(session, Provider())
    assert [(r['source'], r['url'], r['title']) for r in scope_rejects] == [
        ('importai', 'https://example.org/story-1', 'A robot vacuum')]
    rows = dict((await session.execute(select(Item.title, Item.status))).all())
    # The issue itself is out of scope: stored for extraction, never a candidate.
    assert rows == {'Import AI 478': ItemStatus.DROPPED, 'A team of AI agents': ItemStatus.NEW}


def test_a_non_roundup_article_of_a_mixed_feed_is_gated():
    assert not _passes('A note on chip policy', 'transformer')
    assert _passes('Transformer Weekly: chip policy', 'transformer')
