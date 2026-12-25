"""Apollo and Palisade keep only items with a sign of agent interaction."""
import asyncio
from types import SimpleNamespace

import pytest

from ai_news.sources import html
from scripts.daily_pages_run import pages_specs


def _apollo(title, slug):
    return ('<div class="fidings_card w-dyn-item"><div><div>'
            '<p class="text-size-small text-color-secondary">17 December 2026</p>'
            f'<p fs-cmsfilter-field="name">{title}</p></div>'
            f'<a class="press_link-full" href="/science/{slug}"></a></div></div>')


def _palisade(title, slug):
    return (f'<article class="blog-post-card" data-date="2026-12-09">'
            f'<h2 class="blog-post-card__title"><a href="/blog/{slug}">{title}</a></h2></article>')


@pytest.mark.parametrize('key,card', [('apollo', _apollo), ('palisade', _palisade)])
def test_single_agent_safety_items_are_filtered_out(monkeypatch, key, card):
    page = ''.join(card(title, str(n)) for n, title in enumerate([
        'Models covertly resist correction', 'Calibration for coding-agent monitoring',
        'Covert collusion in multi-agent pipelines']))

    async def get(*args, **kwargs):
        return SimpleNamespace(text=page)

    monkeypatch.setattr(html, 'get_with_retry', get)
    spec = pages_specs()[key]
    source = SimpleNamespace(key=key, url=spec['url'], config=spec['config'])
    items = asyncio.run(html.HTMLAdapter().fetch_new(source, None))
    assert [item.title for item in items] == ['Covert collusion in multi-agent pipelines']
