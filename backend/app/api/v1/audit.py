import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.audit_log import AuditLog
from app.db.session import get_db

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditLogOut:
    pass


from pydantic import BaseModel
from datetime import datetime
from typing import Any


class AuditLogOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID | None
    action: str
    actor: str
    payload: dict[str, Any]
    created_at: datetime


@router.get("", response_model=list[AuditLogOut])
async def list_audit(
    entity_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    action: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    q = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if action:
        q = q.where(AuditLog.action == action)
    result = await db.execute(q)
    return result.scalars().all()
