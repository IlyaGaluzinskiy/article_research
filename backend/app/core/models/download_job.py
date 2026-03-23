import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class DownloadStatus(str, enum.Enum):
    queued = "queued"
    uploading = "uploading"
    ready = "ready"
    downloading = "downloading"
    completed = "completed"
    failed = "failed"


class DownloadJob(Base):
    __tablename__ = "download_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    paper_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("papers.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,  # one download job per paper
        index=True,
    )
    status: Mapped[DownloadStatus] = mapped_column(
        Enum(DownloadStatus, name="downloadstatus"),
        nullable=False,
        default=DownloadStatus.queued,
        index=True,
    )
    s3_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    local_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    paper: Mapped["Paper"] = relationship("Paper", lazy="select")  # type: ignore[name-defined]
