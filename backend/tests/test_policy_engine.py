"""Unit tests for the PolicyEngine — no DB or external services required."""
import uuid
from unittest.mock import MagicMock

import pytest

from app.agents.base import ScoreAdvisory
from app.policy.engine import PolicyEngine
from app.policy.rules import Action


def _mock_topic(auto_approve: float, reject: float):
    t = MagicMock()
    t.auto_approve_threshold = auto_approve
    t.reject_threshold = reject
    return t


@pytest.fixture
def engine():
    return PolicyEngine()


class TestEvaluateScore:
    def test_high_score_auto_approves(self, engine):
        advisory = ScoreAdvisory(score=0.90, reasoning="cosine=0.90")
        topic = _mock_topic(auto_approve=0.75, reject=0.20)
        decision = engine.evaluate_score(advisory, topic)
        assert decision.action == Action.AUTO_APPROVE

    def test_score_at_threshold_auto_approves(self, engine):
        advisory = ScoreAdvisory(score=0.75, reasoning="cosine=0.75")
        topic = _mock_topic(auto_approve=0.75, reject=0.20)
        decision = engine.evaluate_score(advisory, topic)
        assert decision.action == Action.AUTO_APPROVE

    def test_mid_score_requires_review(self, engine):
        advisory = ScoreAdvisory(score=0.50, reasoning="cosine=0.50")
        topic = _mock_topic(auto_approve=0.75, reject=0.20)
        decision = engine.evaluate_score(advisory, topic)
        assert decision.action == Action.REQUIRE_REVIEW

    def test_low_score_auto_rejects(self, engine):
        advisory = ScoreAdvisory(score=0.10, reasoning="cosine=0.10")
        topic = _mock_topic(auto_approve=0.75, reject=0.20)
        decision = engine.evaluate_score(advisory, topic)
        assert decision.action == Action.AUTO_REJECT

    def test_score_at_reject_threshold_auto_rejects(self, engine):
        advisory = ScoreAdvisory(score=0.19, reasoning="cosine=0.19")
        topic = _mock_topic(auto_approve=0.75, reject=0.20)
        decision = engine.evaluate_score(advisory, topic)
        assert decision.action == Action.AUTO_REJECT

    def test_score_just_above_reject_requires_review(self, engine):
        advisory = ScoreAdvisory(score=0.20, reasoning="cosine=0.20")
        topic = _mock_topic(auto_approve=0.75, reject=0.20)
        decision = engine.evaluate_score(advisory, topic)
        assert decision.action == Action.REQUIRE_REVIEW

    def test_custom_thresholds(self, engine):
        topic = _mock_topic(auto_approve=0.95, reject=0.50)
        assert engine.evaluate_score(ScoreAdvisory(score=0.97, reasoning=""), topic).action == Action.AUTO_APPROVE
        assert engine.evaluate_score(ScoreAdvisory(score=0.70, reasoning=""), topic).action == Action.REQUIRE_REVIEW
        assert engine.evaluate_score(ScoreAdvisory(score=0.30, reasoning=""), topic).action == Action.AUTO_REJECT

    def test_decision_contains_reason(self, engine):
        advisory = ScoreAdvisory(score=0.80, reasoning="test")
        topic = _mock_topic(auto_approve=0.75, reject=0.20)
        decision = engine.evaluate_score(advisory, topic)
        assert "0.800" in decision.reason
        assert "0.75" in decision.reason


class TestEvaluateHumanReview:
    def test_approved_maps_to_auto_approve(self, engine):
        assert engine.evaluate_human_review("approved").action == Action.AUTO_APPROVE

    def test_rejected_maps_to_auto_reject(self, engine):
        assert engine.evaluate_human_review("rejected").action == Action.AUTO_REJECT

    def test_skipped_maps_to_require_review(self, engine):
        assert engine.evaluate_human_review("skipped").action == Action.REQUIRE_REVIEW
