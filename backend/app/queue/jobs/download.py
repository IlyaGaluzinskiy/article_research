"""
fetch_and_upload_pdf job — downloads a paper's PDF from arXiv and stores it in S3/MinIO.
Sets download_job.status = ready when done so the sync client can pick it up.
"""
import uuid
from datetime import datetime, timezone

from app.adapters.storage.s3 import get_storage_adapter
from app.core.models.audit_log import AuditLog
from app.core.models.download_job import DownloadJob, DownloadStatus
from app.core.models.paper import Paper
from app.core.models.topic import Topic
from app.db.session import AsyncSessionLocal


async def fetch_and_upload_pdf(ctx: dict, paper_id: str) -> dict:
    """
    Download the paper PDF from arXiv, upload to S3/MinIO,
    and mark the download job as ready for the sync client.
    """
    storage = get_storage_adapter()

    async with AsyncSessionLocal() as session:
        from sqlalchemy import select

        paper = await session.get(Paper, uuid.UUID(paper_id))
        if paper is None:
            return {"error": f"paper {paper_id} not found"}

        result = await session.execute(
            select(DownloadJob).where(DownloadJob.paper_id == paper.id)
        )
        job = result.scalar_one_or_none()
        if job is None:
            return {"error": f"no download_job for paper {paper_id}"}

        if not paper.pdf_url:
            job.status = DownloadStatus.failed
            job.error = "no pdf_url on paper"
            await session.commit()
            return {"error": "no pdf_url", "paper_id": paper_id}

        topic = await session.get(Topic, paper.topic_id)
        topic_name = topic.name if topic else "unknown"

        job.status = DownloadStatus.uploading
        await session.commit()

    # Upload outside the session to avoid long-held connections
    try:
        s3_key = storage.upload_pdf(
            arxiv_id=paper.arxiv_id,
            topic_name=topic_name,
            pdf_url=paper.pdf_url,
        )
    except Exception as exc:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(DownloadJob).where(DownloadJob.paper_id == paper.id)
            )
            job = result.scalar_one_or_none()
            if job:
                job.status = DownloadStatus.failed
                job.error = str(exc)
                await session.commit()
        return {"error": str(exc), "paper_id": paper_id}

    async with AsyncSessionLocal() as session:
        from sqlalchemy import select as sel

        result = await session.execute(
            sel(DownloadJob).where(DownloadJob.paper_id == uuid.UUID(paper_id))
        )
        job = result.scalar_one_or_none()
        if job:
            job.status = DownloadStatus.ready
            job.s3_key = s3_key

        session.add(
            AuditLog(
                id=uuid.uuid4(),
                entity_type="download_job",
                entity_id=job.id if job else None,
                action="pdf_uploaded",
                actor="download_worker",
                payload={"paper_id": paper_id, "s3_key": s3_key},
            )
        )
        await session.commit()

    return {"paper_id": paper_id, "s3_key": s3_key, "status": "ready"}
