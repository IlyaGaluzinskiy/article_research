"""
ingest_topic job — fetches papers from arXiv and persists them,
then enqueues embed_paper for each new paper.
"""
import uuid
from datetime import datetime, timezone

from arq import ArqRedis
from sqlalchemy import select

from app.adapters.arxiv.client import get_arxiv_adapter
from app.adapters.arxiv.port import ArxivQuery
from app.config import get_settings
from app.core.models.paper import Paper
from app.core.models.review import Review, ReviewStatus
from app.core.models.audit_log import AuditLog
from app.core.models.topic import Topic
from app.db.session import AsyncSessionLocal


async def ingest_topic(ctx: dict, topic_id: str) -> dict:
    """
    ARQ job: fetch arXiv papers for a topic and persist any new ones.
    Enqueues embed_paper for each new paper.
    """
    redis: ArqRedis = ctx["redis"]
    adapter = get_arxiv_adapter()

    async with AsyncSessionLocal() as session:
        topic = await session.get(Topic, uuid.UUID(topic_id))
        if topic is None:
            return {"error": f"topic {topic_id} not found"}

        qc = topic.query_config or {}
        query = ArxivQuery(
            keywords=qc.get("keywords", []),
            categories=qc.get("categories", []),
            max_results=int(qc.get("max_results", 50)),
            days_back=int(qc.get("days_back", 7)),
        )

        papers = await adapter.search(query)
        new_count = 0

        for ap in papers:
            # Skip if already ingested
            existing = await session.execute(
                select(Paper).where(Paper.arxiv_id == ap.arxiv_id)
            )
            if existing.scalar_one_or_none() is not None:
                continue

            paper = Paper(
                id=uuid.uuid4(),
                arxiv_id=ap.arxiv_id,
                title=ap.title,
                abstract=ap.abstract,
                authors=ap.authors,
                categories=ap.categories,
                published_at=ap.published_at,
                pdf_url=ap.pdf_url,
                topic_id=topic.id,
            )
            session.add(paper)

            review = Review(
                id=uuid.uuid4(),
                paper_id=paper.id,
                status=ReviewStatus.pending,
                reviewer="system",
            )
            session.add(review)

            audit = AuditLog(
                id=uuid.uuid4(),
                entity_type="paper",
                entity_id=paper.id,
                action="ingested",
                actor="ingest_worker",
                payload={"arxiv_id": ap.arxiv_id, "topic_id": topic_id},
            )
            session.add(audit)
            new_count += 1

            await session.flush()
            # Chain: embed then score
            await redis.enqueue_job("embed_paper", str(paper.id))

        await session.commit()

        # Audit the ingest run
        async with AsyncSessionLocal() as audit_session:
            audit_session.add(
                AuditLog(
                    id=uuid.uuid4(),
                    entity_type="topic",
                    entity_id=uuid.UUID(topic_id),
                    action="ingest_completed",
                    actor="ingest_worker",
                    payload={
                        "topic_id": topic_id,
                        "fetched": len(papers),
                        "new": new_count,
                    },
                )
            )
            await audit_session.commit()

    return {"topic_id": topic_id, "fetched": len(papers), "new": new_count}
