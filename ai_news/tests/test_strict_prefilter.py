"""Strict prefilter: multi-agent work of every kind passes, single-agent work does not."""
from types import SimpleNamespace

import pytest

from ai_news.sources.rss import apply_prefilter

KINDS = {
    'multi-agent': [
        'Multi-agent debate', 'Multiagent pipelines', 'Multi-robot planning', 'Multiple AI agents',
        'Spawning subagents', 'Agent-to-agent protocols', 'Negotiation between LLM agents',
        'When agents collude', 'Agents that negotiate prices', 'Orchestrating agents',
        'Agent coordination at work', 'Coordination among autonomous agents',
        'Teams of coding agents', 'Two agents that negotiate', 'MARL benchmarks',
        'AI agents talk to each other',
        'Fair division of chores', 'Computing Nash equilibria', 'Zero-shot coordination',
        'Checkpoints for agent handoffs', 'Cooperative agents', 'Multi\u2013agent reinforcement learning', 'A multi-agentic system',
    ],
    'large-scale': [
        'Drone swarms', 'Agent societies', 'A society of LLM agents', 'Agent populations',
        'A population of agents', 'Thousands of AI agents online', 'We ran 1,000 agents',
        'Millions of agents', 'A fleet of agents', 'Many interacting agents',
        'Agent economies', 'Networks of autonomous agents', 'Collective intelligence',
        'Agent marketplaces', 'A social network for AI agents',
    ],
    'hybrid': [
        'Teams of humans and AI agents', 'Societies of humans and agents',
        'Humans and agents collaborating', 'Hybrid multi-agent systems',
    ],
    'single-agent': [
        'A coding agent', 'Coding agents refactor your app', 'AI agents for retail',
        'Agent security', 'Calibration for coding-agent monitoring', 'Agentic inference performance',
        'Human-agent interaction', 'Human-agent collaboration', 'Human-AI agent communication',
        'Motion coordination for humanoid robots', 'Coordinated operation of power and cooling',
        'Nemotron 3.5 agents', 'Docs for humans and agents', 'A single agent benchmark',
        'Build Nemotron 3 agents with NIM', 'In 2026 agents write most code',
        'Human\u2013agent collaboration', 'User-agent interaction design',
        'Developer-agent collaboration', 'Offline agent interactions',
        'We benchmarked 12 coding agents on SWE-bench', 'Reasoning gaps across agents',
        'Human-AI teaming', 'Human-agent teams', 'Each agent has its own sandbox',
        'Better than all agents tested before',
    ],
}


@pytest.mark.parametrize('kind,title', [(k, t) for k, titles in KINDS.items() for t in titles])
def test_strict_prefilter(kind, title):
    item = SimpleNamespace(title=title, summary='')
    assert bool(apply_prefilter([item], {'multiagent_prefilter': 'strict'})) is (kind != 'single-agent')
