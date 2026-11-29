"""Activity logging service.

Centralized audit/activity log helper. Records user actions across the portal
with request context (IP, user-agent) so super-admins can audit system usage.

Backward-compatible signature — older callers that pass positional args still work.
"""
from dataclasses import dataclass
from typing import Any
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.settings import AuditLog
from app.models.user import User


@dataclass(frozen=True)
class Actor:
    """The signed-in user and where the request came from."""

    user: User
    ip_address: str | None = None
    user_agent: str | None = None

    @classmethod
    def from_request(cls, user: User, request: Request | None) -> "Actor":
        return cls(user, *_request_origin(request))


def _request_origin(request: Request | None) -> tuple[str | None, str | None]:
    if request is None:
        return None, None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
    else:
        ip = request.client.host if request.client else None
    return ip, (request.headers.get("user-agent") or "")[:500] or None


def _safe_json(value: Any) -> Any:
    """Convert non-JSON-serializable values (Decimal, datetime) to strings recursively."""
    from datetime import datetime, date
    from decimal import Decimal
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: _safe_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe_json(v) for v in value]
    return str(value)


async def log_audit(
    db: AsyncSession,
    table_name: str,
    record_id: int,
    action: str,
    user_id: int | None = None,
    old_values: dict | None = None,
    new_values: dict | None = None,
    *,
    user: User | None = None,
    request: Request | None = None,
    entity_name: str | None = None,
    description: str | None = None,
    user_email: str | None = None,
    user_role: str | None = None,
    actor: Actor | None = None,
) -> None:
    """Persist an activity log entry.

    Pass either ``user_id`` (legacy) or ``user`` (preferred — captures email/role).
    Pass ``request`` to capture IP and user-agent.
    Explicit ``user_email``/``user_role`` overrides take precedence over values
    derived from ``user`` (useful for failed-login attempts where the user
    object may not exist but the entered email should still be recorded).
    """
    if actor is not None:
        user = actor.user
        ip_address, user_agent = actor.ip_address, actor.user_agent
    else:
        ip_address, user_agent = _request_origin(request)
    if user is not None:
        user_id = user.id
        if user_email is None:
            user_email = user.email
        if user_role is None:
            user_role = user.role

    entry = AuditLog(
        table_name=table_name,
        record_id=record_id,
        action=action,
        old_values=_safe_json(old_values) if old_values else None,
        new_values=_safe_json(new_values) if new_values else None,
        user_id=user_id,
        user_email=user_email,
        user_role=user_role,
        entity_name=entity_name,
        ip_address=ip_address,
        user_agent=user_agent,
        description=description,
    )
    db.add(entry)
