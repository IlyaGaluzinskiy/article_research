import uuid
from datetime import datetime, timezone

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.models.audit_log import AuditLog
from app.core.models.download_job import DownloadJob, DownloadStatus
from app.core.models.paper import Paper
from app.core.models.review import Review, ReviewStatus
from app.core.schemas.papers import ReviewOut
from app.core.schemas.reviews import ReviewRequest
from app.db.session import get_db
from app.policy.engine import get_policy_engine
from app.policy.rules import Action

router = APIRouter(prefix="/papers", tags=["reviews"])


@router.post("/{paper_id}/review", response_model=ReviewOut)
async def submit_review(
    paper_id: uuid.UUID,
    payload: ReviewRequest,
    db: AsyncSession = Depends(get_db),
):
    if payload.status not in ("approved", "rejected", "skipped"):
        raise HTTPException(status_code=422, detail="status must be approved|rejected|skipped")

    paper = await db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found")

    result = await db.execute(select(Review).where(Review.paper_id == paper_id))
    review = result.scalar_one_or_none()
    if review is None:
        review = Review(id=uuid.uuid4(), paper_id=paper_id)
        db.add(review)

    review.status = ReviewStatus(payload.status)
    review.reviewer = payload.reviewer
    review.notes = payload.notes
    review.reviewed_at = datetime.now(timezone.utc)

    engine = get_policy_engine()
    decision = engine.evaluate_human_review(payload.status)

    should_download = decision.action == Action.AUTO_APPROVE

    if should_download:
        existing = await db.execute(
            select(DownloadJob).where(DownloadJob.paper_id == paper_id)
        )
        if existing.scalar_one_or_none() is None:
            db.add(DownloadJob(id=uuid.uuid4(), paper_id=paper_id, status=DownloadStatus.queued))

    db.add(
        AuditLog(
            id=uuid.uuid4(),
            entity_type="paper",
            entity_id=paper_id,
            action="reviewed",
            actor=payload.reviewer,
            payload={
                "status": payload.status,
                "notes": payload.notes,
                "policy_action": decision.action,
            },
        )
    )

    await db.flush()
    await db.refresh(review)

    if should_download:
        settings = get_settings()
        redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        await redis.enqueue_job("fetch_and_upload_pdf", str(paper_id))
        await redis.close()

    return review
