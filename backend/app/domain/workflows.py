"""Allowed status transitions for orders, job cards and production stages.

Every status change in the system is checked here, so the rules live in one
place instead of being repeated in each endpoint.
"""
from collections.abc import Mapping

from app.core.errors import DomainError

SALE_TRANSITIONS: Mapping[str, frozenset[str]] = {
    "enquiry": frozenset({"draft", "cancelled"}),
    "draft": frozenset({"confirmed", "cancelled"}),
    "confirmed": frozenset({"completed", "cancelled"}),
    "completed": frozenset(),
    "cancelled": frozenset(),
}

PURCHASE_TRANSITIONS: Mapping[str, frozenset[str]] = {
    "draft": frozenset({"placed", "cancelled"}),
    "placed": frozenset({"received", "cancelled"}),
    "received": frozenset({"completed", "cancelled"}),
    "completed": frozenset(),
    "cancelled": frozenset(),
}

JOB_TRANSITIONS: Mapping[str, frozenset[str]] = {
    "created": frozenset({"in_production", "cancelled"}),
    "in_production": frozenset({"printed", "cancelled"}),
    "printed": frozenset({"delivered"}),
    "delivered": frozenset(),
    "cancelled": frozenset(),
}

SECTION_RANK: Mapping[str, int] = {"pending": 0, "in_progress": 1, "completed": 2}

EDITABLE_JOB_STATUSES: frozenset[str] = frozenset({"created", "in_production"})

ORDER_STATUSES = frozenset(SALE_TRANSITIONS) | frozenset(PURCHASE_TRANSITIONS)
JOB_STATUSES = frozenset(JOB_TRANSITIONS)
SECTION_STATUSES = frozenset(SECTION_RANK)


def order_transitions(order_type: str) -> Mapping[str, frozenset[str]]:
    return PURCHASE_TRANSITIONS if order_type == "purchase" else SALE_TRANSITIONS


def ensure_order_transition(order_type: str, current: str, target: str, *, message: str | None = None) -> None:
    if target not in order_transitions(order_type).get(current, frozenset()):
        raise DomainError(message or f"A {current} order cannot be moved to {target}.")


def ensure_job_transition(current: str | None, target: str) -> None:
    allowed = JOB_TRANSITIONS.get(current or "created", frozenset())
    if target not in allowed:
        raise DomainError(
            f"Cannot transition from '{current}' to '{target}'. Allowed: {sorted(allowed)}"
        )


def ensure_chronological(
    active: tuple[str, ...],
    current: Mapping[str, str],
    requested: Mapping[str, str],
) -> None:
    """A stage may only move forward once every earlier active stage is Completed.

    ``current`` holds each stage's stored status; ``requested`` the statuses
    being set in this change."""
    effective = {sec: requested.get(sec, current.get(sec, "pending")) for sec in active}
    for idx, sec in enumerate(active):
        if sec not in requested:
            continue
        if SECTION_RANK.get(requested[sec], 0) <= SECTION_RANK.get(current.get(sec, "pending"), 0):
            continue
        for prior in active[:idx]:
            if effective.get(prior) != "completed":
                raise DomainError(
                    f"Cannot start {sec.replace('_', ' ').title()} until "
                    f"{prior.replace('_', ' ').title()} is completed."
                )
