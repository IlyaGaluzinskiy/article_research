"""Unit tests for the ScorerAgent — pure math, no external deps."""
import math

import numpy as np
import pytest

from app.agents.base import ScorerInput
from app.agents.scorer import ScorerAgent


@pytest.fixture
def scorer():
    return ScorerAgent()


def _unit_vec(dim: int, value: float = 1.0) -> list[float]:
    """Return a normalised vector pointing in the first dimension."""
    v = np.zeros(dim, dtype=np.float32)
    v[0] = value
    return (v / np.linalg.norm(v)).tolist()


class TestScorerAgent:
    @pytest.mark.asyncio
    async def test_identical_vectors_give_maximum_score(self, scorer):
        vec = _unit_vec(384, 1.0)
        result = await scorer.run(ScorerInput(paper_id="x", paper_embedding=vec, topic_embedding=vec))
        assert math.isclose(result.score, 1.0, abs_tol=1e-4)

    @pytest.mark.asyncio
    async def test_orthogonal_vectors_give_midpoint_score(self, scorer):
        """Orthogonal normalised vectors → cosine=0 → normalised score=0.5."""
        v1 = np.zeros(384, dtype=np.float32)
        v1[0] = 1.0
        v2 = np.zeros(384, dtype=np.float32)
        v2[1] = 1.0
        result = await scorer.run(ScorerInput(paper_id="x", paper_embedding=v1.tolist(), topic_embedding=v2.tolist()))
        assert math.isclose(result.score, 0.5, abs_tol=1e-4)

    @pytest.mark.asyncio
    async def test_opposite_vectors_give_minimum_score(self, scorer):
        """Opposite normalised vectors → cosine=-1 → normalised score=0.0."""
        v1 = _unit_vec(384, 1.0)
        v2 = [-x for x in v1]
        result = await scorer.run(ScorerInput(paper_id="x", paper_embedding=v1, topic_embedding=v2))
        assert math.isclose(result.score, 0.0, abs_tol=1e-4)

    @pytest.mark.asyncio
    async def test_score_always_in_unit_interval(self, scorer):
        rng = np.random.default_rng(42)
        for _ in range(20):
            a = rng.standard_normal(384).astype(np.float32)
            b = rng.standard_normal(384).astype(np.float32)
            a /= np.linalg.norm(a)
            b /= np.linalg.norm(b)
            result = await scorer.run(ScorerInput(paper_id="x", paper_embedding=a.tolist(), topic_embedding=b.tolist()))
            assert 0.0 <= result.score <= 1.0

    @pytest.mark.asyncio
    async def test_advisory_contains_reasoning(self, scorer):
        vec = _unit_vec(384, 1.0)
        result = await scorer.run(ScorerInput(paper_id="x", paper_embedding=vec, topic_embedding=vec))
        assert "cosine_raw" in result.reasoning
        assert result.agent_version == "v1"
