"""
embed_paper + score_paper jobs.

embed_paper  — runs EmbedderAgent, stores the vector, enqueues score_paper
score_paper  — runs ScorerAgent, stores ScoreAdvisory, runs PolicyEngine,
               updates Review status, optionally enqueues download
"""
import uuid
from datetime import datetime, timezone

from arq import ArqRedis

from app.agents.base import PaperInput, ScorerInput
from app.agents.embedder import get_embedder
from app.agents.scorer import get_scorer
from app.core.models.audit_log import AuditLog
from app.core.models.download_job import DownloadJob, DownloadStatus
from app.core.models.paper import Paper
from app.core.models.paper_score import PaperScore
from app.core.models.review import Review, ReviewStatus
from app.core.models.topic import Topic
from app.db.session import AsyncSessionLocal
from app.policy.engine import get_policy_engine
from app.policy.rules import Action


async def embed_paper(ctx: dict, paper_id: str) -> dict:
    """Embed the paper abstract and store the vector, then enqueue score_paper."""
    redis: ArqRedis = ctx["redis"]
    embedder = get_embedder()

    async with AsyncSessionLocal() as session:
        paper = await session.get(Paper, uuid.UUID(paper_id))
        if paper is None:
            return {"error": f"paper {paper_id} not found"}

        advisory = await embedder.run(
            PaperInput(
                paper_id=paper_id,
                abstract=paper.abstract,
                topic_description="",  # only used in ScorerInput
            )
        )
        paper.abstract_embedding = advisory.embedding
        session.add(paper)
        await session.commit()

    await redis.enqueue_job("score_paper", paper_id)
    return {"paper_id": paper_id, "embedded": True}


async def score_paper(ctx: dict, paper_id: str) -> dict:
    """
    Score the paper against its topic, then let the PolicyEngine decide the action:
    - AUTO_APPROVE  → set review=approved, enqueue fetch_and_upload_pdf
    - AUTO_REJECT   → set review=rejected
    - REQUIRE_REVIEW → leave review=pending (human must decide in UI)
    """
    embedder = get_embedder()
    scorer = get_scorer()
    engine = get_policy_engine()
    redis: ArqRedis = ctx["redis"]

    async with AsyncSessionLocal() as session:
        paper = await session.get(Paper, uuid.UUID(paper_id))
        if paper is None:
            return {"error": f"paper {paper_id} not found"}
        if paper.abstract_embedding is None:
            return {"error": f"paper {paper_id} has no embedding yet"}

        topic = await session.get(Topic, paper.topic_id)
        if topic is None:
            return {"error": f"topic {paper.topic_id} not found"}

        # Embed topic description to compare against paper
        topic_desc = topic.description or topic.name
        topic_embedding = await embedder.embed_text(topic_desc)

        advisory = await scorer.run(
            ScorerInput(
                paper_id=paper_id,
                paper_embedding=list(paper.abstract_embedding),
                topic_embedding=topic_embedding,
            )
        )

        # Persist the score
        score_row = PaperScore(
            id=uuid.uuid4(),
            paper_id=paper.id,
            topic_id=paper.topic_id,
            score=advisory.score,
            reasoning=advisory.reasoning,
            agent_version=advisory.agent_version,
        )
        session.add(score_row)

        # Policy decision
        decision = engine.evaluate_score(advisory, topic)

        # Update review row
        from sqlalchemy import select
        result = await session.execute(
            select(Review).where(Review.paper_id == paper.id)
        )
        review = result.scalar_one_or_none()
        if review is None:
            review = Review(id=uuid.uuid4(), paper_id=paper.id, status=ReviewStatus.pending)
            session.add(review)

        should_download = False

        if decision.action == Action.AUTO_APPROVE:
            review.status = ReviewStatus.approved
            review.reviewer = "policy_engine"
            review.reviewed_at = datetime.now(timezone.utc)
            should_download = True

        elif decision.action == Action.AUTO_REJECT:
            review.status = ReviewStatus.rejected
            review.reviewer = "policy_engine"
            review.reviewed_at = datetime.now(timezone.utc)

        # AUTO_APPROVE: create download job
        if should_download:
            dj = DownloadJob(
                id=uuid.uuid4(),
                paper_id=paper.id,
                status=DownloadStatus.queued,
            )
            session.add(dj)

        # Audit
        session.add(
            AuditLog(
                id=uuid.uuid4(),
                entity_type="paper",
                entity_id=paper.id,
                action="scored",
                actor="score_worker",
                payload={
                    "paper_id": paper_id,
                    "score": advisory.score,
                    "reasoning": advisory.reasoning,
                    "policy_action": decision.action,
                    "policy_reason": decision.reason,
                },
            )
        )

        await session.commit()

        if should_download:
            await redis.enqueue_job("fetch_and_upload_pdf", paper_id)

    return {
        "paper_id": paper_id,
        "score": advisory.score,
        "action": decision.action,
    }
