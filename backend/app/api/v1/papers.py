import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.paper import Paper
from app.core.models.paper_score import PaperScore
from app.core.models.review import Review, ReviewStatus
from app.core.schemas.papers import PaperDetail, PaperOut, ScoreOut, ReviewOut, SimilarPaper
from app.db.session import get_db

router = APIRouter(prefix="/papers", tags=["papers"])


@router.get("", response_model=list[PaperDetail])
async def list_papers(
    topic_id: uuid.UUID | None = None,
    review_status: str | None = Query(None, description="pending|approved|rejected|skipped"),
    min_score: float | None = Query(None, ge=0.0, le=1.0),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    q = select(Paper).order_by(Paper.created_at.desc())
    if topic_id:
        q = q.where(Paper.topic_id == topic_id)
    q = q.limit(limit).offset(offset)
    result = await db.execute(q)
    papers = result.scalars().all()

    output = []
    for paper in papers:
        score_row = await _latest_score(db, paper.id)
        review_row = await _get_review(db, paper.id)

        if review_status and (review_row is None or review_row.status != review_status):
            continue
        if min_score is not None and (score_row is None or score_row.score < min_score):
            continue

        output.append(
            PaperDetail(
                **PaperOut.model_validate(paper).model_dump(),
                score=ScoreOut.model_validate(score_row) if score_row else None,
                review=ReviewOut.model_validate(review_row) if review_row else None,
            )
        )

    return output


@router.get("/{paper_id}", response_model=PaperDetail)
async def get_paper(paper_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    paper = await db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found")

    score_row = await _latest_score(db, paper_id)
    review_row = await _get_review(db, paper_id)

    return PaperDetail(
        **PaperOut.model_validate(paper).model_dump(),
        score=ScoreOut.model_validate(score_row) if score_row else None,
        review=ReviewOut.model_validate(review_row) if review_row else None,
    )


@router.get("/{paper_id}/similar", response_model=list[SimilarPaper])
async def similar_papers(
    paper_id: uuid.UUID,
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    paper = await db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found")
    if paper.abstract_embedding is None:
        return []

    # pgvector cosine distance operator: <=>
    result = await db.execute(
        select(
            Paper,
            (1 - Paper.abstract_embedding.cosine_distance(paper.abstract_embedding)).label(
                "similarity"
            ),
        )
        .where(Paper.id != paper_id)
        .where(Paper.abstract_embedding.is_not(None))
        .order_by(Paper.abstract_embedding.cosine_distance(paper.abstract_embedding))
        .limit(limit)
    )
    rows = result.all()
    return [
        SimilarPaper(paper=PaperOut.model_validate(row[0]), similarity=float(row[1]))
        for row in rows
    ]


async def _latest_score(db: AsyncSession, paper_id: uuid.UUID) -> PaperScore | None:
    result = await db.execute(
        select(PaperScore)
        .where(PaperScore.paper_id == paper_id)
        .order_by(PaperScore.scored_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def _get_review(db: AsyncSession, paper_id: uuid.UUID) -> Review | None:
    result = await db.execute(select(Review).where(Review.paper_id == paper_id))
    return result.scalar_one_or_none()
