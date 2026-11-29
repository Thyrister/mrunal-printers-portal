"""Who may do what. Every role check outside the route decorators goes
through this module.

What each role may do is a set of permissions (see ``domain.access``) that an
admin edits in Settings; ``get_current_user`` attaches the user's set as
``user.granted``.

Production access: a user holding ``jobs.view_all`` sees every job card. Anyone
else is assigned production stages (printing, lamination, ...) and sees only the
job cards currently waiting on one of them. Without ``jobs.manage`` they also
change only that stage's own fields.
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


def granted(user: "User") -> frozenset[str]:
    """The user's permissions; none if they were never loaded (deny by default)."""
    return getattr(user, "granted", frozenset())


def has(user: "User", key: str) -> bool:
    return key in granted(user)


def has_all(user: "User", keys: Iterable[str]) -> bool:
    return set(keys) <= granted(user)


def ensure(user: "User", key: str, message: str = "You do not have permission to do this") -> None:
    if not has(user, key):
        raise PermissionDenied(message)


def sees_all_jobs(user: "User") -> bool:
    return has(user, "jobs.view_all")


def operator_stages(user: "User") -> frozenset[str]:
    """The stages an operator works on; only stages that exist are honoured."""
    return frozenset(s for s in (user.production_stages or []) if s in PRODUCTION_SECTIONS)


def can_view_job(user: "User", order: "Order") -> bool:
    if sees_all_jobs(user):
        return True
    return order.current_stage in operator_stages(user) and order.job_status in EDITABLE_JOB_STATUSES


def ensure_can_view_job(user: "User", order: "Order") -> None:
    if not can_view_job(user, order):
        raise PermissionDenied("This job card is not at one of your production stages")


def ensure_can_edit_job_fields(
    user: "User", order: "Order", fields: Iterable[str], stage_fields: Iterable[str],
) -> None:
    """Users without ``jobs.manage`` change only the fields of the stage the job card
    is waiting on. Quantities the server derives from the stage chain are always allowed."""
    if has(user, "jobs.manage"):
        return
    ensure_can_view_job(user, order)
    allowed = set(stage_fields) | set(DERIVED_QTY_FIELDS)
    forbidden = sorted(f for f in fields if f not in allowed)
    if forbidden:
        raise PermissionDenied(
            f"At the {order.current_stage} stage you can only change that stage's fields, not: {', '.join(forbidden)}"
        )


def ensure_can_change_job_status(user: "User", target: str) -> None:
    """The job card's overall status spans every stage; stage workers move work on
    through their stage's own status instead."""
    if not has(user, "jobs.manage"):
        raise PermissionDenied("You cannot change a job card's overall status")
    if target == "cancelled" and not has(user, "records.cancel"):
        raise PermissionDenied("You cannot cancel print jobs")
