"""
Declarative policy action types.
Agents produce Advisories; the PolicyEngine maps them to Actions.
"""
import enum
from dataclasses import dataclass


class Action(str, enum.Enum):
    AUTO_APPROVE = "auto_approve"
    AUTO_REJECT = "auto_reject"
    REQUIRE_REVIEW = "require_review"


@dataclass
class PolicyDecision:
    action: Action
    reason: str
