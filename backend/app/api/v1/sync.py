"""
Sync endpoints — used exclusively by the local sync client.
Authentication via X-Sync-Api-Key header.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage.s3 import get_storage_adapter
from app.config import get_settings
from app.core.models.audit_log import AuditLog
from app.core.models.download_job import DownloadJob, DownloadStatus
from app.core.models.paper import Paper
from app.core.models.topic import Topic
from app.core.schemas.downloads import SyncConfirmRequest, SyncManifestItem
from app.db.session import get_db

router = APIRouter(prefix="/sync", tags=["sync"])


def _verify_key(x_sync_api_key: str = Header(...)) -> str:
    settings = get_settings()
    if x_sync_api_key != settings.sync_api_key:
        raise HTTPException(status_code=401, detail="Invalid sync API key")
    return x_sync_api_key


@router.get("/manifest", response_model=list[SyncManifestItem])
async def get_manifest(
    db: AsyncSession = Depends(get_db),
    _: str = Depends(_verify_key),
):
    """
    Returns all download jobs in READY status with a presigned S3 URL.
    The sync client polls this endpoint and downloads each item.
    """
    result = await db.execute(
        select(DownloadJob).where(DownloadJob.status == DownloadStatus.ready)
    )
    jobs = result.scalars().all()
    storage = get_storage_adapter()
    items: list[SyncManifestItem] = []

    for job in jobs:
        if not job.s3_key:
            continue
        paper = await db.get(Paper, job.paper_id)
        if paper is None:
            continue
        topic = await db.get(Topic, paper.topic_id)
        topic_name = topic.name if topic else "unknown"

        try:
            presigned_url = storage.generate_presigned_url(job.s3_key)
        except Exception:
            continue

        safe_id = paper.arxiv_id.replace("/", "_")
        items.append(
            SyncManifestItem(
                download_job_id=job.id,
                paper_id=paper.id,
                arxiv_id=paper.arxiv_id,
                title=paper.title,
                presigned_url=presigned_url,
                suggested_filename=f"{safe_id}.pdf",
                topic_name=topic_name,
            )
        )

    return items


@router.post("/confirm")
async def confirm_download(
    payload: SyncConfirmRequest,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(_verify_key),
):
    """Called by the sync client after it has saved the PDF to disk."""
    job = await db.get(DownloadJob, payload.download_job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Download job not found")

    job.status = DownloadStatus.completed
    job.local_path = payload.local_path
    job.completed_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            id=uuid.uuid4(),
            entity_type="download_job",
            entity_id=job.id,
            action="sync_confirmed",
            actor="sync_client",
            payload={"local_path": payload.local_path},
        )
    )

    return {"status": "completed", "download_job_id": str(payload.download_job_id)}
