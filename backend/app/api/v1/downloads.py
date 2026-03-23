import uuid

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.models.download_job import DownloadJob, DownloadStatus
from app.core.models.paper import Paper
from app.core.models.review import Review, ReviewStatus
from app.core.schemas.downloads import DownloadJobOut
from app.db.session import get_db

router = APIRouter(prefix="/downloads", tags=["downloads"])


@router.get("", response_model=list[DownloadJobOut])
async def list_downloads(
    status_filter: str | None = None,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    q = select(DownloadJob).order_by(DownloadJob.requested_at.desc()).limit(limit)
    if status_filter:
        q = q.where(DownloadJob.status == status_filter)
    result = await db.execute(q)
    return result.scalars().all()


@router.post("", response_model=DownloadJobOut, status_code=status.HTTP_201_CREATED)
async def queue_download(paper_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Manually queue a download for an approved paper."""
    paper = await db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found")

    review_result = await db.execute(select(Review).where(Review.paper_id == paper_id))
    review = review_result.scalar_one_or_none()
    if review is None or review.status != ReviewStatus.approved:
        raise HTTPException(status_code=400, detail="Paper must be approved before downloading")

    existing = await db.execute(
        select(DownloadJob).where(DownloadJob.paper_id == paper_id)
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Download job already exists for this paper")

    job = DownloadJob(id=uuid.uuid4(), paper_id=paper_id, status=DownloadStatus.queued)
    db.add(job)
    await db.flush()
    await db.refresh(job)

    settings = get_settings()
    redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    await redis.enqueue_job("fetch_and_upload_pdf", str(paper_id))
    await redis.close()

    return job


@router.get("/{job_id}", response_model=DownloadJobOut)
async def get_download(job_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    job = await db.get(DownloadJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Download job not found")
    return job
