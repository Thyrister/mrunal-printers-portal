"""Who may do what. Every role check outside the route decorators goes
through this module, so per-stage production roles can be added in one place.
"""
from collections.abc import Iterable

from app.core.errors import PermissionDenied

SUPER_ADMIN = "super_admin"
ADMIN = "admin"
MANAGER = "manager"
OPERATOR = "operator"

ADMINS: frozenset[str] = frozenset({SUPER_ADMIN, ADMIN})
OFFICE: frozenset[str] = ADMINS | {MANAGER}


def is_admin(role: str) -> bool:
    return role in ADMINS


def ensure_can_edit_job_fields(role: str, fields: Iterable[str], information_fields: Iterable[str]) -> None:
    """Operators work on Cutting & Materials and Production only; the
    Information block of a job card comes from the sales order."""
    if role != OPERATOR:
        return
    info = set(information_fields)
    forbidden = sorted(f for f in fields if f in info)
    if forbidden:
        raise PermissionDenied(f"Operators cannot modify Information fields: {', '.join(forbidden)}")


def ensure_can_cancel_job(role: str) -> None:
    if not is_admin(role):
        raise PermissionDenied("Only admin can cancel print jobs")
