"""
Base types for the agent pipeline.
Agents are pure functions: Input → Advisory. They never write to the database.
The policy engine decides what to do with the advisory.
"""
from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar

Input = TypeVar("Input")
Advisory = TypeVar("Advisory")


class Agent(Protocol, Generic[Input, Advisory]):
    async def run(self, input: Input) -> Advisory: ...  # noqa: A002


@dataclass
class PaperInput:
    paper_id: str
    abstract: str
    topic_description: str


@dataclass
class VectorAdvisory:
    embedding: list[float]


@dataclass
class ScorerInput:
    paper_id: str
    paper_embedding: list[float]
    topic_embedding: list[float]


@dataclass
class ScoreAdvisory:
    score: float           # 0.0–1.0 cosine similarity
    reasoning: str
    agent_version: str = "v1"
