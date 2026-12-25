import json
from datetime import datetime, timezone

from ai_news.sources.hf_papers import parse_daily_papers


def _titles(*titles):
    now = datetime.now(timezone.utc).isoformat()
    rows = [{'paper': {'id': f'2612.{10000 + n}', 'title': title, 'summary': '',
                       'publishedAt': now, 'submittedOnDailyAt': now}}
            for n, title in enumerate(titles)]
    return [item.title for item in parse_daily_papers(json.dumps(rows))]


def test_spatial_coordinates_do_not_pass_the_prefilter():
    assert _titles('Words as Coordinates', 'Regress each coordinate') == []


def test_coordination_between_agents_still_passes():
    kept = ['Agent coordination at scale', 'Coordination among agents', 'Coordinating agents']
    assert _titles(*kept) == kept


def test_single_body_coordination_does_not_pass():
    assert _titles('Whole-Body Coordination', 'Coordinating tool calls') == []


def test_agents_or_robots_that_coordinate_pass():
    kept = ['GameCrafter coordinates specialist agents and tools', 'How agents coordinate',
            'Robots that coordinate', 'A planner to coordinate many robots']
    assert _titles(*kept) == kept
