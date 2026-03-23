import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # arXiv query configuration stored as JSONB:
    # {
    #   "keywords": ["machine learning", "transformers"],
    #   "categories": ["cs.AI", "cs.LG"],
    #   "max_results": 50,
    #   "days_back": 7
    # }
    query_config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    # Policy thresholds (per-topic, tunable from UI)
    auto_approve_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.75)
    reject_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.20)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
