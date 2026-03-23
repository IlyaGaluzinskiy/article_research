import uuid
from datetime import datetime, timezone

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.models.audit_log import AuditLog
from app.core.models.topic import Topic
from app.core.schemas.topics import TopicCreate, TopicOut, TopicUpdate
from app.db.session import get_db

router = APIRouter(prefix="/topics", tags=["topics"])


async def _get_redis():
    settings = get_settings()
    return await create_pool(RedisSettings.from_dsn(settings.redis_url))


@router.get("", response_model=list[TopicOut])
async def list_topics(
    active_only: bool = False,
    db: AsyncSession = Depends(get_db),
):
    q = select(Topic).order_by(Topic.created_at.desc())
    if active_only:
        q = q.where(Topic.is_active.is_(True))
    result = await db.execute(q)
    return result.scalars().all()


@router.post("", response_model=TopicOut, status_code=status.HTTP_201_CREATED)
async def create_topic(payload: TopicCreate, db: AsyncSession = Depends(get_db)):
    topic = Topic(
        id=uuid.uuid4(),
        name=payload.name,
        description=payload.description,
        query_config=payload.query_config.model_dump(),
        auto_approve_threshold=payload.auto_approve_threshold,
        reject_threshold=payload.reject_threshold,
        is_active=payload.is_active,
        updated_at=datetime.now(timezone.utc),
    )
    db.add(topic)
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            entity_type="topic",
            entity_id=topic.id,
            action="created",
            actor="user",
            payload={"name": topic.name},
        )
    )
    await db.flush()
    await db.refresh(topic)
    return topic


@router.get("/{topic_id}", response_model=TopicOut)
async def get_topic(topic_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    topic = await db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found")
    return topic


@router.put("/{topic_id}", response_model=TopicOut)
async def update_topic(
    topic_id: uuid.UUID,
    payload: TopicUpdate,
    db: AsyncSession = Depends(get_db),
):
    topic = await db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found")

    for field, value in payload.model_dump(exclude_none=True).items():
        if field == "query_config":
            setattr(topic, field, value)
        else:
            setattr(topic, field, value)
    topic.updated_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            id=uuid.uuid4(),
            entity_type="topic",
            entity_id=topic.id,
            action="updated",
            actor="user",
            payload=payload.model_dump(exclude_none=True),
        )
    )
    await db.flush()
    await db.refresh(topic)
    return topic


@router.delete("/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_topic(topic_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    topic = await db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found")
    await db.delete(topic)
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            entity_type="topic",
            entity_id=topic_id,
            action="deleted",
            actor="user",
            payload={"topic_id": str(topic_id)},
        )
    )


@router.post("/{topic_id}/ingest", status_code=status.HTTP_202_ACCEPTED)
async def trigger_ingest(topic_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    topic = await db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found")
    if not topic.is_active:
        raise HTTPException(status_code=400, detail="Topic is inactive")

    redis = await _get_redis()
    job = await redis.enqueue_job("ingest_topic", str(topic_id))
    await redis.close()

    db.add(
        AuditLog(
            id=uuid.uuid4(),
            entity_type="topic",
            entity_id=topic_id,
            action="ingest_triggered",
            actor="user",
            payload={"job_id": str(job.job_id) if job else None},
        )
    )

    return {"queued": True, "topic_id": str(topic_id)}
