"""Paper abstracts: readers see the authors' text, not a model-written summary."""
from __future__ import annotations

import http.client
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urlencode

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


def fetch_abstracts(ids: list[str]) -> dict[str, str]:
    """{arXiv id: abstract} from the free arXiv metadata API.

    A failed request prints a warning and returns what earlier requests gave:
    the story keeps its summary.
    """
    found: dict[str, str] = {}
    for start in range(0, len(ids), 100):
        batch = ids[start:start + 100]
        query = urlencode({"id_list": ",".join(batch), "max_results": len(batch)})
        request = urllib.request.Request(f"https://export.arxiv.org/api/query?{query}",
                                         headers={"User-Agent": "multiagent-news-pages/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=30) as reply:
                found.update(parse_abstracts(reply.read(5_000_000)))
        # RuntimeError: the cached replay blocks the network this way.
        except (OSError, RuntimeError, http.client.HTTPException, ET.ParseError) as error:
            print(f"arXiv abstracts not fetched: {type(error).__name__}", file=sys.stderr)
            break
    return found


def parse_abstracts(content: bytes) -> dict[str, str]:
    """{arXiv id: abstract} from an arXiv Atom reply."""
    atom = "{http://www.w3.org/2005/Atom}"
    found = {}
    for entry in ET.fromstring(content).iter(f"{atom}entry"):
        paper = arxiv_id(entry.findtext(f"{atom}id"))
        abstract = " ".join((entry.findtext(f"{atom}summary") or "").split())
        if paper and abstract:
            found[paper] = abstract[:5000]
    return found
