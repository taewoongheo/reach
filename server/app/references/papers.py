"""Finds studies in PubMed, which gives their abstracts away for free."""

import asyncio
import xml.etree.ElementTree as ElementTree
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import batched

import httpx

API = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
# More than three requests in a second are refused.
PAUSE_SECONDS = 0.4
PAPERS_PER_REQUEST = 100
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


@dataclass(frozen=True)
class Paper:
    id: str
    title: str
    abstract: str
    published_at: datetime | None

    @property
    def url(self) -> str:
        return f"https://pubmed.ncbi.nlm.nih.gov/{self.id}"


async def search(queries: Iterable[str], *, limit: int) -> list[Paper]:
    """The best matches for each query, at most `limit` each. Each of them has an abstract."""
    async with httpx.AsyncClient(base_url=API, timeout=60) as client:
        ids: dict[str, None] = {}
        for query in queries:
            ids |= dict.fromkeys(await _find(client, query, limit))
        papers = []
        for some in batched(ids, PAPERS_PER_REQUEST):
            papers += await _read(client, some)
    return papers


async def _find(client: httpx.AsyncClient, query: str, limit: int) -> list[str]:
    parameters = {"db": "pubmed", "term": query, "retmax": limit, "sort": "relevance"}
    response = await client.get("/esearch.fcgi", params={**parameters, "retmode": "json"})
    response.raise_for_status()
    await asyncio.sleep(PAUSE_SECONDS)
    return response.json()["esearchresult"]["idlist"]


async def _read(client: httpx.AsyncClient, ids: Sequence[str]) -> list[Paper]:
    parameters = {"db": "pubmed", "retmode": "xml"}
    # So many ids can be too long for an address, so they go in the body.
    response = await client.post("/efetch.fcgi", params=parameters, data={"id": ",".join(ids)})
    response.raise_for_status()
    await asyncio.sleep(PAUSE_SECONDS)
    return list(parse_papers(response.text))


def parse_papers(xml: str) -> Iterator[Paper]:
    for article in ElementTree.fromstring(xml).iter("PubmedArticle"):
        abstract = " ".join(_abstract_parts(article))
        if abstract:
            yield Paper(
                id=article.findtext("MedlineCitation/PMID", ""),
                title=_text(article.find(".//ArticleTitle")),
                abstract=abstract,
                published_at=_published_at(article),
            )


def _abstract_parts(article: ElementTree.Element) -> Iterator[str]:
    """Many abstracts come in parts with a name, such as METHODS."""
    for part in article.iterfind(".//Article/Abstract/AbstractText"):
        label, text = part.get("Label"), _text(part)
        yield f"{label}: {text}" if label else text


def _text(element: ElementTree.Element | None) -> str:
    """Everything inside an element, also what is in italics."""
    return "" if element is None else " ".join("".join(element.itertext()).split())


def _published_at(article: ElementTree.Element) -> datetime | None:
    date = article.find(".//JournalIssue/PubDate")
    if date is None or not (year := date.findtext("Year")):
        return None
    month = date.findtext("Month", "")
    if month in MONTHS:
        return datetime(int(year), MONTHS.index(month) + 1, 1, tzinfo=UTC)
    # Some journals only name a season. No date is better than a wrong one.
    return datetime(int(year), int(month), 1, tzinfo=UTC) if month.isdecimal() else None
