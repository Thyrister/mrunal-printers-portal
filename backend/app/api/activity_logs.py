"""Activity logs API — super_admin only.

Lists all user activity in the portal with rich filters.
"""
import math
from datetime import datetime
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.models.settings import AuditLog
from app.api.deps import require_roles

router = APIRouter(prefix="/activity-logs", tags=["Activity Logs"])

ENTITY_LABELS: dict[str, str] = {
    "users": "User",
    "customers": "Customer",
    "suppliers": "Supplier",
    "products": "Product",
    "orders": "Order",
    "order_attachments": "Order Attachment",
    "print_jobs": "Print Job",
    "inventory_items": "Inventory",
    "material_purchases": "Material Purchase",
    "material_consumption_log": "Material Consumption",
    "auth": "Authentication",
    "settings": "Setting",
}


def _serialize(log: AuditLog) -> dict:
    return {
        "id": log.id,
        "action": log.action,
        "table_name": log.table_name,
        "entity_label": ENTITY_LABELS.get(log.table_name, log.table_name),
        "record_id": log.record_id,
        "entity_name": log.entity_name,
        "user_id": log.user_id,
        "user_email": log.user_email,
        "user_role": log.user_role,
        "ip_address": log.ip_address,
        "user_agent": log.user_agent,
        "description": log.description,
        "old_values": log.old_values,
        "new_values": log.new_values,
        "created_at": log.created_at,
    }


@router.get("")
async def list_activity_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    action: str | None = Query(None, description="CREATE, UPDATE, DELETE, LOGIN, LOGOUT, LOGIN_FAILED"),
    table_name: str | None = Query(None, description="Filter by entity type"),
    user_id: int | None = Query(None),
    user_email: str | None = Query(None),
    search: str = Query("", max_length=200),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles("super_admin", "admin")),
):
    query = select(AuditLog)
    count_query = select(func.count(AuditLog.id))

    if action:
        query = query.where(AuditLog.action == action)
        count_query = count_query.where(AuditLog.action == action)
    if table_name:
        query = query.where(AuditLog.table_name == table_name)
        count_query = count_query.where(AuditLog.table_name == table_name)
    if user_id:
        query = query.where(AuditLog.user_id == user_id)
        count_query = count_query.where(AuditLog.user_id == user_id)
    if user_email:
        like = f"%{user_email.lower()}%"
        query = query.where(func.lower(AuditLog.user_email).like(like))
        count_query = count_query.where(func.lower(AuditLog.user_email).like(like))
    if search:
        like = f"%{search.lower()}%"
        cond = or_(
            func.lower(AuditLog.entity_name).like(like),
            func.lower(AuditLog.description).like(like),
            func.lower(AuditLog.user_email).like(like),
        )
        query = query.where(cond)
        count_query = count_query.where(cond)
    if date_from:
        query = query.where(AuditLog.created_at >= date_from)
        count_query = count_query.where(AuditLog.created_at >= date_from)
    if date_to:
        query = query.where(AuditLog.created_at <= date_to)
        count_query = count_query.where(AuditLog.created_at <= date_to)

    total = (await db.execute(count_query)).scalar() or 0
    result = await db.execute(
        query.order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = result.scalars().all()
    return {
        "items": [_serialize(i) for i in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total else 0,
    }


@router.get("/stats")
async def activity_stats(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles("super_admin", "admin")),
):
    """Aggregated activity counts grouped by action and entity type."""
    by_action_q = await db.execute(
        select(AuditLog.action, func.count(AuditLog.id)).group_by(AuditLog.action)
    )
    by_table_q = await db.execute(
        select(AuditLog.table_name, func.count(AuditLog.id)).group_by(AuditLog.table_name)
    )
    by_user_q = await db.execute(
        select(AuditLog.user_email, func.count(AuditLog.id))
        .where(AuditLog.user_email.is_not(None))
        .group_by(AuditLog.user_email)
        .order_by(func.count(AuditLog.id).desc())
        .limit(10)
    )
    return {
        "by_action": [{"action": a, "count": c} for a, c in by_action_q.all()],
        "by_entity": [
            {"table_name": t, "label": ENTITY_LABELS.get(t, t), "count": c}
            for t, c in by_table_q.all()
        ],
        "top_users": [{"user_email": e, "count": c} for e, c in by_user_q.all()],
    }


@router.get("/entity-types")
async def entity_types(_: User = Depends(require_roles("super_admin", "admin"))):
    return [{"value": k, "label": v} for k, v in ENTITY_LABELS.items()]
