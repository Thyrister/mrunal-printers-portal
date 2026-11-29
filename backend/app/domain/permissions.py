"""Who may do what. Every role check outside the route decorators goes
through this module.

Production access: admins and managers see every job card. An operator is
assigned production stages (printing, lamination, ...) and sees and edits only
the job cards that are currently waiting on one of them, changing only that
stage's own fields.
"""
from collections.abc import Iterable
from typing import TYPE_CHECKING

from app.core.errors import PermissionDenied
from app.domain.production import DERIVED_QTY_FIELDS, PRODUCTION_SECTIONS
from app.domain.workflows import EDITABLE_JOB_STATUSES

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.user import User

SUPER_ADMIN = "super_admin"
ADMIN = "admin"
MANAGER = "manager"
OPERATOR = "operator"

ADMINS: frozenset[str] = frozenset({SUPER_ADMIN, ADMIN})
OFFICE: frozenset[str] = ADMINS | {MANAGER}


def is_admin(role: str) -> bool:
    return role in ADMINS


def is_operator(user: "User") -> bool:
    return user.role == OPERATOR


def operator_stages(user: "User") -> frozenset[str]:
    """The stages an operator works on; only stages that exist are honoured."""
    return frozenset(s for s in (user.production_stages or []) if s in PRODUCTION_SECTIONS)


def can_view_job(user: "User", order: "Order") -> bool:
    if not is_operator(user):
        return True
    return order.current_stage in operator_stages(user) and order.job_status in EDITABLE_JOB_STATUSES


def ensure_can_view_job(user: "User", order: "Order") -> None:
    if not can_view_job(user, order):
        raise PermissionDenied("This job card is not at one of your production stages")


def ensure_can_edit_job_fields(
    user: "User", order: "Order", fields: Iterable[str], stage_fields: Iterable[str],
) -> None:
    """Operators change only the fields of the stage the job card is waiting on.
    Quantities the server derives from the stage chain are always allowed."""
    if not is_operator(user):
        return
    ensure_can_view_job(user, order)
    allowed = set(stage_fields) | set(DERIVED_QTY_FIELDS)
    forbidden = sorted(f for f in fields if f not in allowed)
    if forbidden:
        raise PermissionDenied(
            f"At the {order.current_stage} stage you can only change that stage's fields, not: {', '.join(forbidden)}"
        )


def ensure_can_change_job_status(user: "User", target: str) -> None:
    """The job card's overall status spans every stage; operators move work on
    through their stage's own status instead."""
    if is_operator(user):
        raise PermissionDenied("Only office staff can change a job card's overall status")
    if target == "cancelled" and not is_admin(user.role):
        raise PermissionDenied("Only admin can cancel print jobs")
