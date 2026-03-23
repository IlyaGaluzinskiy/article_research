"""
PolicyEngine — the single authority that converts agent advisories into actions.
Agents never trigger state changes directly; they return advisories.
This engine reads per-topic thresholds and produces a PolicyDecision.
"""
from app.agents.base import ScoreAdvisory
from app.core.models.topic import Topic
from app.policy.rules import Action, PolicyDecision


class PolicyEngine:
    def evaluate_score(
        self, advisory: ScoreAdvisory, topic: Topic
    ) -> PolicyDecision:
        """
        Map a relevance score to an action using the topic's configured thresholds.

        score >= auto_approve_threshold  → AUTO_APPROVE  (queue download immediately)
        score <  reject_threshold        → AUTO_REJECT   (no further action)
        otherwise                        → REQUIRE_REVIEW (show in review queue)
        """
        score = advisory.score

        if score >= topic.auto_approve_threshold:
            return PolicyDecision(
                action=Action.AUTO_APPROVE,
                reason=(
                    f"score {score:.3f} >= auto_approve_threshold "
                    f"{topic.auto_approve_threshold}"
                ),
            )

        if score < topic.reject_threshold:
            return PolicyDecision(
                action=Action.AUTO_REJECT,
                reason=(
                    f"score {score:.3f} < reject_threshold "
                    f"{topic.reject_threshold}"
                ),
            )

        return PolicyDecision(
            action=Action.REQUIRE_REVIEW,
            reason=(
                f"score {score:.3f} between thresholds "
                f"[{topic.reject_threshold}, {topic.auto_approve_threshold})"
            ),
        )

    def evaluate_human_review(self, reviewer_status: str) -> PolicyDecision:
        """
        Convert a human reviewer decision to an action.
        Called when a user approves/rejects/skips a paper in the UI.
        """
        if reviewer_status == "approved":
            return PolicyDecision(
                action=Action.AUTO_APPROVE,
                reason="human reviewer approved",
            )
        if reviewer_status == "rejected":
            return PolicyDecision(
                action=Action.AUTO_REJECT,
                reason="human reviewer rejected",
            )
        return PolicyDecision(
            action=Action.REQUIRE_REVIEW,
            reason=f"human reviewer status: {reviewer_status}",
        )


_engine: PolicyEngine | None = None


def get_policy_engine() -> PolicyEngine:
    global _engine
    if _engine is None:
        _engine = PolicyEngine()
    return _engine
