"""Unit tests for the arXiv adapter — all HTTP calls are mocked."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.adapters.arxiv.client import _build_search_query, _parse_arxiv_id, _parse_feed
from app.adapters.arxiv.port import ArxivQuery

SAMPLE_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2401.12345v1</id>
    <title>Test Paper: A Study of Things</title>
    <summary>This paper studies various things in depth.</summary>
    <author><name>Alice Smith</name></author>
    <author><name>Bob Jones</name></author>
    <category term="cs.AI"/>
    <category term="cs.LG"/>
    <published>2024-01-15T10:00:00Z</published>
    <link title="pdf" href="https://arxiv.org/pdf/2401.12345v1"/>
  </entry>
</feed>"""


class TestParseArxivId:
    def test_extracts_id_from_full_url(self):
        assert _parse_arxiv_id("http://arxiv.org/abs/2401.12345v1") == "2401.12345v1"

    def test_handles_old_style_id(self):
        assert _parse_arxiv_id("http://arxiv.org/abs/cs/0612026v2") == "cs/0612026v2"

    def test_handles_bare_id(self):
        assert _parse_arxiv_id("2401.12345") == "2401.12345"


class TestBuildSearchQuery:
    def test_keywords_only(self):
        q = ArxivQuery(keywords=["machine learning"], categories=[], days_back=0)
        result = _build_search_query(q)
        assert "machine learning" in result
        assert "ti:" in result or "abs:" in result

    def test_categories_only(self):
        q = ArxivQuery(keywords=[], categories=["cs.AI", "cs.LG"], days_back=0)
        result = _build_search_query(q)
        assert "cat:cs.AI" in result
        assert "cat:cs.LG" in result

    def test_keywords_and_categories_joined_with_and(self):
        q = ArxivQuery(keywords=["transformers"], categories=["cs.LG"], days_back=0)
        result = _build_search_query(q)
        assert " AND " in result

    def test_empty_query_returns_all(self):
        q = ArxivQuery(keywords=[], categories=[], days_back=0)
        assert _build_search_query(q) == "all:*"

    def test_days_back_adds_date_filter(self):
        q = ArxivQuery(keywords=[], categories=[], days_back=7)
        result = _build_search_query(q)
        assert "submittedDate" in result


class TestParseFeed:
    def test_parses_paper_fields(self):
        papers = _parse_feed(SAMPLE_ATOM)
        assert len(papers) == 1
        p = papers[0]
        assert p.arxiv_id == "2401.12345v1"
        assert "Test Paper" in p.title
        assert "things in depth" in p.abstract
        assert "Alice Smith" in p.authors
        assert "Bob Jones" in p.authors
        assert "cs.AI" in p.categories
        assert p.pdf_url == "https://arxiv.org/pdf/2401.12345v1"
        assert p.published_at is not None

    def test_empty_feed_returns_empty_list(self):
        empty = """<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom"></feed>"""
        assert _parse_feed(empty) == []


class TestArxivHttpAdapter:
    @pytest.mark.asyncio
    async def test_search_returns_parsed_papers(self):
        from app.adapters.arxiv.client import ArxivHttpAdapter

        adapter = ArxivHttpAdapter(rate_limit_delay=0.0)
        with patch.object(adapter, "_fetch", new=AsyncMock(return_value=SAMPLE_ATOM)):
            papers = await adapter.search(ArxivQuery(keywords=["test"], days_back=0))
        assert len(papers) == 1
        assert papers[0].arxiv_id == "2401.12345v1"

    @pytest.mark.asyncio
    async def test_search_respects_max_results(self):
        from app.adapters.arxiv.client import ArxivHttpAdapter

        adapter = ArxivHttpAdapter(rate_limit_delay=0.0)
        captured = {}

        async def fake_fetch(params):
            captured["max_results"] = params["max_results"]
            return SAMPLE_ATOM

        with patch.object(adapter, "_fetch", new=fake_fetch):
            await adapter.search(ArxivQuery(max_results=25, days_back=0))
        assert captured["max_results"] == 25
