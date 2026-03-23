"""
arXiv HTTP adapter — implements ArxivPort using the arXiv Atom feed API.
All arXiv-specific logic is contained here; nothing outside this module imports from it.
"""
import asyncio
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.adapters.arxiv.port import ArxivPaper, ArxivPort, ArxivQuery

ARXIV_API_BASE = "https://export.arxiv.org/api/query"
ATOM_NS = "http://www.w3.org/2005/Atom"
ARXIV_NS = "http://arxiv.org/schemas/atom"


def _build_search_query(query: ArxivQuery) -> str:
    """
    Build an arXiv search query string.
    Uses `all:keyword` (searches all fields) which is the most reliable arXiv operator.
    Date filtering is done post-fetch against `published_at` to avoid arXiv 500 errors
    that occur with complex submittedDate + boolean combinations.
    """
    parts: list[str] = []

    if query.keywords:
        # Use unquoted terms; httpx will URL-encode spaces correctly
        kw_clause = " OR ".join(f"all:{kw}" for kw in query.keywords)
        parts.append(f"({kw_clause})")

    if query.categories:
        cat_clause = " OR ".join(f"cat:{c}" for c in query.categories)
        parts.append(f"({cat_clause})")

    return " AND ".join(parts) if parts else "all:*"


def _parse_arxiv_id(raw_id: str) -> str:
    """Extract just the versioned ID from a full arXiv URI."""
    match = re.search(r"(\d{4}\.\d{4,5}(v\d+)?|[a-z\-]+/\d{7}(v\d+)?)$", raw_id)
    return match.group(0) if match else raw_id.split("/")[-1]


def _parse_feed(xml_text: str) -> list[ArxivPaper]:
    root = ET.fromstring(xml_text)
    papers: list[ArxivPaper] = []

    for entry in root.findall(f"{{{ATOM_NS}}}entry"):
        raw_id = (entry.findtext(f"{{{ATOM_NS}}}id") or "").strip()
        arxiv_id = _parse_arxiv_id(raw_id)

        title = (entry.findtext(f"{{{ATOM_NS}}}title") or "").strip().replace("\n", " ")
        abstract = (entry.findtext(f"{{{ATOM_NS}}}summary") or "").strip().replace("\n", " ")

        authors = [
            (a.findtext(f"{{{ATOM_NS}}}name") or "").strip()
            for a in entry.findall(f"{{{ATOM_NS}}}author")
        ]

        categories = [
            t.get("term", "")
            for t in entry.findall(f"{{{ATOM_NS}}}category")
        ]

        published_str = entry.findtext(f"{{{ATOM_NS}}}published") or ""
        try:
            published_at = datetime.fromisoformat(published_str.replace("Z", "+00:00"))
        except ValueError:
            published_at = None

        # PDF link
        pdf_url = None
        for link in entry.findall(f"{{{ATOM_NS}}}link"):
            if link.get("title") == "pdf":
                pdf_url = link.get("href")
                break

        if arxiv_id and title:
            papers.append(
                ArxivPaper(
                    arxiv_id=arxiv_id,
                    title=title,
                    abstract=abstract,
                    authors=authors,
                    categories=categories,
                    published_at=published_at,
                    pdf_url=pdf_url,
                )
            )
    return papers


class ArxivHttpAdapter:
    """Implements ArxivPort using the public arXiv Atom API."""

    def __init__(self, rate_limit_delay: float = 3.0) -> None:
        self._delay = rate_limit_delay
        self._last_request: float = 0.0

    async def _throttle(self) -> None:
        """Enforce arXiv's recommended 3-second between-request delay."""
        import time
        elapsed = time.monotonic() - self._last_request
        if elapsed < self._delay:
            await asyncio.sleep(self._delay - elapsed)
        self._last_request = time.monotonic()

    @retry(
        wait=wait_exponential(multiplier=2, min=5, max=60),
        stop=stop_after_attempt(3),
        reraise=True,
    )
    async def _fetch(self, params: dict) -> str:
        await self._throttle()
        async with httpx.AsyncClient(timeout=90.0, follow_redirects=True) as client:
            resp = await client.get(ARXIV_API_BASE, params=params)
            resp.raise_for_status()
            return resp.text

    async def search(self, query: ArxivQuery) -> list[ArxivPaper]:
        search_query = _build_search_query(query)
        # Fetch more than needed so post-date-filter still returns enough results
        fetch_count = min(query.max_results * 3, 200)
        params = {
            "search_query": search_query,
            "start": 0,
            "max_results": fetch_count,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        xml_text = await self._fetch(params)
        papers = _parse_feed(xml_text)

        # Post-fetch date filter (avoids arXiv 500s from complex submittedDate queries)
        if query.days_back > 0:
            cutoff = datetime.now(timezone.utc) - timedelta(days=query.days_back)
            papers = [p for p in papers if p.published_at is None or p.published_at >= cutoff]

        return papers[: query.max_results]


# Singleton so the worker reuses one adapter instance per process
_adapter: ArxivPort | None = None


def get_arxiv_adapter() -> ArxivPort:
    global _adapter
    if _adapter is None:
        _adapter = ArxivHttpAdapter()
    return _adapter
