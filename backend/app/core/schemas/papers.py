import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class PaperOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    arxiv_id: str
    title: str
    abstract: str
    authors: list[Any]
    categories: list[Any]
    published_at: datetime | None
    pdf_url: str | None
    topic_id: uuid.UUID
    created_at: datetime


class ScoreOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    score: float
    reasoning: str | None
    agent_version: str
    scored_at: datetime


class ReviewOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    status: str
    reviewer: str
    notes: str | None
    reviewed_at: datetime | None


class PaperDetail(PaperOut):
    score: ScoreOut | None = None
    review: ReviewOut | None = None


class SimilarPaper(BaseModel):
    paper: PaperOut
    similarity: float
