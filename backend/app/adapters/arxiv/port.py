"""
ArxivPort — the protocol (interface) that all arXiv data sources must implement.
Services depend only on this protocol; the concrete adapter is injected at runtime.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass
class ArxivPaper:
    arxiv_id: str
    title: str
    abstract: str
    authors: list[str]
    categories: list[str]
    published_at: datetime | None
    pdf_url: str | None


@dataclass
class ArxivQuery:
    keywords: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    max_results: int = 50
    days_back: int = 7


class ArxivPort(Protocol):
    async def search(self, query: ArxivQuery) -> list[ArxivPaper]: ...
