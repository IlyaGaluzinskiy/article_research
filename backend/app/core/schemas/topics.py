import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class QueryConfig(BaseModel):
    keywords: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    max_results: int = Field(50, ge=1, le=200)
    days_back: int = Field(7, ge=1, le=365)


class TopicCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    query_config: QueryConfig = Field(default_factory=QueryConfig)
    auto_approve_threshold: float = Field(0.75, ge=0.0, le=1.0)
    reject_threshold: float = Field(0.20, ge=0.0, le=1.0)
    is_active: bool = True


class TopicUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = None
    query_config: QueryConfig | None = None
    auto_approve_threshold: float | None = Field(None, ge=0.0, le=1.0)
    reject_threshold: float | None = Field(None, ge=0.0, le=1.0)
    is_active: bool | None = None


class TopicOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    name: str
    description: str | None
    query_config: dict[str, Any]
    auto_approve_threshold: float
    reject_threshold: float
    is_active: bool
    created_at: datetime
    updated_at: datetime
