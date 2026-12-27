"""Paper abstracts: readers see the authors' text, not a model-written summary."""
from __future__ import annotations

import re

_ARXIV_URL = re.compile(
    r"^https?://(?:www\.|export\.)?arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?/?(?:[?#].*)?$")


def arxiv_id(url: str | None) -> str | None:
    """The arXiv identifier (no version) of a paper link, else None."""
    match = _ARXIV_URL.match(url or "")
    return match[1] if match else None


def stored_abstract(source_key: str | None, url: str | None, summary: str | None) -> str | None:
    """The abstract an item already holds, else None.

    Only a preprint source stores the abstract as its summary. The summary of
    any other source can be model-written, even beside an arXiv link.
    """
    from ai_news.sources.seed import SEED_SOURCES

    preprints = {s["key"] for s in SEED_SOURCES if s.get("publication_type") == "preprint"}
    if source_key not in preprints or not arxiv_id(url):
        return None
    # las-new-papers appends its own model-written line after the abstract.
    abstract = (summary or "").split("Scraper summary (model-written):")[0]
    return " ".join(abstract.split()) or None
