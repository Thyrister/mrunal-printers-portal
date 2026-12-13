"""Job card and production workflows on the unified ``orders`` row.

Like the order service, nothing here commits; the router commits once.
"""
import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.domain import permissions, workflows
from app.domain.pricing import apply_sale_totals, coating_type_from_hsl
from app.domain.production import (
    DERIVED_QTY_FIELDS,
    DONE_STAGE,
    PRODUCTION_SECTIONS,
    STAGE_FIELDS,
    STAGE_OUTPUT,
    active_sections,
    missing_completion_fields,
    next_section,
    recompute_production_chain,
    section_label,
    section_status,
    sync_ready_qty,
)
from app.models.customer import Customer
from app.models.inventory import InventoryItem, JobMaterialAllocation
from app.models.order import JobStatus, Order, OrderStatus, OrderType
from app.models.print_job import PrintJobUpdateLog
from app.models.user import User
from app.schemas.order import has_printing
from app.schemas.print_job import SECTION_FIELDS, PrintJobCreate, PrintJobUpdate
from app.services import inventory, work_log
from app.services.audit import Actor, log_audit
from app.services.locking import lock_order
from app.services.merge import three_way_merge
from app.services.numbering import next_job_number

# Job API field -> Order column name where the API uses a historical alias.
# Every other field has the exact same attribute name on `Order`.
JOB_TO_ORDER_ATTR: dict[str, str] = {
    "date": "job_date",
    "status": "job_status",
    "quantity": "qty",
    "cards_per_sheet": "ups",
    "card_size": "job_size",
    "delivery_date": "deliver_by_date",
    "instructions": "notes",
}

# Fields copied from the sales order onto the job card; blank values sent
# while creating the job keep the order's value.
SHARED_SPEC_FIELDS: frozenset[str] = frozenset({
    "party_name", "customer_id", "job_name", "job_description", "quantity", "delivery_date",
    "paper_type", "paper_gsm", "cards_per_sheet", "sheet_quantity", "card_size", "printing",
    "printing_front", "printing_back", "surface_finishing", "punching", "pasting", "slitting", "hsl_coating",
    "instructions",
})

# Order spec fields applied before section statuses, so active stages reflect them.
SPEC_FIRST: tuple[str, ...] = (
    "customer_id", "party_name", "job_name", "job_description", "quantity", "card_size", "printing",
    "printing_front", "printing_back", "surface_finishing", "punching", "pasting", "slitting", "hsl_coating",
    "paper_type", "paper_gsm", "cards_per_sheet", "delivery_date", "instructions", "date",
)


def _parse_gsm(value: str | int | None) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    m = re.search(r"\d+", str(value))
    if not m:
        return None
    n = int(m.group(0))
    return n if n > 0 else None


def _classify_section(field_name: str) -> str:
    for section, fields in SECTION_FIELDS.items():
        if field_name in fields:
            return section
    return "other"


def get_job_field(order: Order, field: str) -> Any:
    if field == "paper_gsm":
        return str(order.gsm) if order.gsm is not None else None
    if field == "party_name":
        return order.customer.name if order.customer else (order.party_name or "")
    if field == "order_id":
        return order.id
    return getattr(order, JOB_TO_ORDER_ATTR.get(field, field), None)


def set_job_field(order: Order, field: str, value: Any) -> None:
    if field == "order_id":
        return
    if field == "paper_gsm":
        order.gsm = _parse_gsm(value)
        return
    setattr(order, JOB_TO_ORDER_ATTR.get(field, field), value)


def sync_order_derived_totals(order: Order) -> None:
    """Keep sheet_quantity, billing totals, printing sides and coating_type consistent."""
    if not has_printing(order.printing):
        order.printing_front = None
        order.printing_back = None
    derived_coating = coating_type_from_hsl(order.hsl_coating)
    if derived_coating is not None:
        order.coating_type = derived_coating
    apply_sale_totals(order)


def job_fields(order: Order) -> dict[str, Any]:
    """Serialize a unified ``Order`` row into the Job Card API shape."""
    party = order.customer.name if order.customer else (order.party_name or "")
    data: dict[str, Any] = {
        "id": order.id,
        "job_number": order.job_number,
        "order_id": order.id,
        "order_number": order.order_number,
        "date": order.job_date or order.order_date,
        "party_name": party,
        "customer_id": order.customer_id,
        "job_name": order.job_name or "",
        "job_description": order.job_description,
        "quantity": int(order.qty or 0),
        "delivery_date": order.deliver_by_date,
        "paper_type": order.paper_type,
        "paper_gsm": str(order.gsm) if order.gsm is not None else None,
        "cards_per_sheet": int(order.ups or 2),
        "printing_size": order.printing_size,
        "full_size": order.full_size if order.full_size is not None else order.job_size,
        "sheet_quantity": order.sheet_quantity,
        "wastage_allowance": int(order.wastage_allowance or 0),
        "card_size": order.job_size,
        "printing": order.printing,
        "printing_front": order.printing_front,
        "printing_back": order.printing_back,
        "surface_finishing": list(order.surface_finishing or []),
        "punching": list(order.punching or []),
        "pasting": list(order.pasting or []),
        "slitting": list(order.slitting or []),
        "hsl_coating": list(order.hsl_coating or []),
        "ctp_plate_type": order.ctp_plate_type,
        "plate_quantity": int(order.plate_quantity or 0),
        "instructions": order.notes,
        "status": order.job_status or JobStatus.CREATED.value,
        "completed_at": order.completed_at,
        "created_at": order.created_at,
        "version": order.version,
        "current_stage": order.current_stage,
        "materials": [],
    }
    for name in (
        "printing_net_qty", "printing_wastage", "ink_c", "ink_m", "ink_y", "ink_k",
        "ink_sp1", "ink_sp2", "ink_sp3", "ink_sp4",
        "uv_qty", "uv_wastage", "uv_net_qty", "uv_film", "uv_gum", "gloss_uv", "matt_uv", "aqua", "drip",
        "punching_qty", "punching_wastage", "punching_net_qty",
        "lamination_qty", "lamination_wastage", "lamination_net_qty",
        "aqua_qty", "aqua_wastage", "aqua_net_qty",
        "pasting_qty", "pasting_wastage", "pasting_net_qty",
        "slitting_qty", "slitting_wastage", "slitting_net_qty",
        "coating_qty", "coating_wastage", "coating_net_qty", "coating_type", "food_grade", "thinner",
        "final_cutting_wastage", "final_qty", "ready_qty",
        "packing_qty", "packing_bundles", "packing_boxes",
        "transporter", "tempo", "transport_address",
    ):
        data[name] = getattr(order, name)
    for sec in PRODUCTION_SECTIONS:
        data[f"{sec}_status"] = section_status(order, sec)
        data[f"{sec}_remarks"] = getattr(order, f"{sec}_remarks")
    return data


def job_scope(user: User) -> ColumnElement[bool] | None:
    """SQL condition for the job cards the user may see; None means all of them.
    Mirrors permissions.can_view_job."""
    if permissions.sees_all_jobs(user):
        return None
    return and_(
        Order.current_stage.in_(sorted(permissions.operator_stages(user))),
        Order.job_status.in_(sorted(workflows.EDITABLE_JOB_STATUSES)),
    )


async def stage_summary(db: AsyncSession, user: User) -> dict[str, Any]:
    """Job cards waiting on each stage, limited to what the user may see."""
    scope = job_scope(user)
    stmt = (
        select(Order.current_stage, func.count(Order.id))
        .where(Order.job_number.is_not(None), Order.current_stage.is_not(None))
        .group_by(Order.current_stage)
    )
    if scope is not None:
        stmt = stmt.where(scope)
    counts = dict((await db.execute(stmt)).all())
    restricted = not permissions.sees_all_jobs(user)
    if restricted:
        stages = [s for s in PRODUCTION_SECTIONS if s in permissions.operator_stages(user)]
    else:
        stages = [*PRODUCTION_SECTIONS, DONE_STAGE]
    return {
        "restricted": restricted,
        "stages": [{"stage": s, "count": counts.get(s, 0)} for s in stages],
    }


async def job_out(db: AsyncSession, order: Order) -> dict[str, Any]:
    data = job_fields(order)
    rows = await db.execute(
        select(JobMaterialAllocation, InventoryItem.name, InventoryItem.unit)
        .outerjoin(InventoryItem, InventoryItem.id == JobMaterialAllocation.material_id)
        .where(JobMaterialAllocation.order_id == order.id)
        .order_by(JobMaterialAllocation.id)
    )
    data["materials"] = [
        {
            "id": a.id,
            "material_id": a.material_id,
            "material_name": name,
            "material_unit": unit,
            "quantity_assigned": float(a.quantity_assigned),
            "quantity_used": float(a.quantity_used),
        }
        for a, name, unit in rows.all()
    ]
    return data


def _materials_key(materials: Any) -> Any:
    return sorted(
        (int(m.get("material_id") or 0), round(float(m.get("quantity_assigned") or 0), 6))
        for m in (materials or [])
    )


def _is_empty_or_zero(v: Any) -> bool:
    return v is None or v == "" or v == 0 or v == "0"


def _diff_for_log(old: dict, new: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for k, new_v in new.items():
        old_v = old.get(k)
        if old_v == new_v or (_is_empty_or_zero(old_v) and _is_empty_or_zero(new_v)):
            continue
        out[k] = {"old": old_v, "new": new_v}
    return out


def _write_update_log(db: AsyncSession, order_id: int, actor: Actor, diff: dict[str, dict]) -> None:
    by_section: dict[str, dict] = {}
    for field_name, change in diff.items():
        by_section.setdefault(_classify_section(field_name), {})[field_name] = change
    for sec, changes in by_section.items():
        db.add(PrintJobUpdateLog(
            order_id=order_id,
            section=sec,
            user_id=actor.user.id,
            user_email=actor.user.email,
            user_role=actor.user.role,
            changes=changes,
        ))


def _validate_section_completion(order: Order, update_data: dict) -> None:
    for sec in PRODUCTION_SECTIONS:
        if update_data.get(f"{sec}_status") != "completed":
            continue
        missing = missing_completion_fields(
            sec, lambda f: update_data[f] if f in update_data else get_job_field(order, f)
        )
        if missing:
            pretty = ", ".join(m.replace("_", " ") for m in missing)
            raise DomainError(f"Cannot mark {section_label(sec)} as Completed — please fill: {pretty}.")


async def create_job(db: AsyncSession, actor: Actor, data: PrintJobCreate) -> Order:
    """Initialize a Job Card directly on the existing confirmed ``orders`` row."""
    if not data.order_id:
        raise DomainError("A job card must be linked to a confirmed sales order. Select the order first.")
    order = await lock_order(db, data.order_id)
    if order.order_type != OrderType.SALE:
        raise DomainError("Linked sales order not found")
    if order.status != OrderStatus.CONFIRMED:
        raise DomainError(f"Only confirmed orders can have a job card (order is '{order.status}').")
    if order.job_number is not None:
        raise DomainError("This order already has a job card.")

    incoming = data.model_dump(exclude_unset=True, exclude={"materials", "order_id", "date"})
    for field, val in incoming.items():
        if field in SHARED_SPEC_FIELDS:
            current_val = get_job_field(order, field)
            if val is None or val == "" or (isinstance(val, list) and len(val) == 0 and current_val):
                continue
            if field in ("quantity", "sheet_quantity") and (val or 0) <= 0:
                continue
        set_job_field(order, field, val)

    if order.customer_id:
        order.party_name = await db.scalar(select(Customer.name).where(Customer.id == order.customer_id)) or order.party_name
    if not order.ups:
        order.ups = data.cards_per_sheet or 2
    if not order.full_size and order.job_size:
        order.full_size = order.job_size
    sync_order_derived_totals(order)

    party = order.customer.name if order.customer else order.party_name
    for val, label in ((party, "customer"), (order.job_name, "job name"), (order.qty, "order quantity")):
        if not val:
            raise DomainError(f"The linked order has no {label}. Add it to the sales order first.")

    order.job_number = await next_job_number(db)
    order.job_date = data.date
    order.job_status = JobStatus.CREATED.value
    recompute_production_chain(order, active_sections(order))

    if data.materials:
        await inventory.assign_to_job(db, actor, order, data.materials)

    await db.flush()
    await log_audit(
        db, "orders", order.id, "UPDATE", actor=actor,
        entity_name=f"Order #{order.order_number} / Job #{order.job_number} ({order.job_name})",
        new_values={"job_number": order.job_number, "job_status": order.job_status,
                    "job_name": order.job_name, "quantity": order.qty},
        description=f"Initialized Job Card #{order.job_number} on Order #{order.order_number}",
    )
    return order


def _merge_job_update(order: Order, data: PrintJobUpdate, current: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Fields to apply after the three-way merge, and whether materials changed."""
    incoming = data.model_dump(exclude_unset=True, exclude={"order_id", "base"})
    if data.materials is not None:
        incoming["materials"] = [m.model_dump() for m in data.materials]
    applied = three_way_merge(
        incoming, data.base, current,
        no_conflict=DERIVED_QTY_FIELDS,
        normalizers={"materials": _materials_key},
    )
    materials_changed = "materials" in applied
    applied.pop("materials", None)
    return applied, materials_changed


async def update_job(db: AsyncSession, actor: Actor, job_id: int, data: PrintJobUpdate) -> Order:
    """Update Job Card / Cutting / Production fields on the unified ``orders`` row."""
    order = await lock_order(db, job_id, job_only=True)
    if order.job_status not in workflows.EDITABLE_JOB_STATUSES:
        raise DomainError("Only created/in-production jobs can be edited")

    current = await job_out(db, order)
    update_data, materials_changed = _merge_job_update(order, data, current)
    if update_data.get("wastage_allowance") is None:
        update_data.pop("wastage_allowance", None)

    changed = set(update_data) | ({"materials"} if materials_changed else set())
    permissions.ensure_can_edit_job_fields(
        actor.user, order, changed, SECTION_FIELDS.get(order.current_stage or "", ()),
    )

    tracked = set(update_data) | set(DERIVED_QTY_FIELDS) | {"sheet_quantity", "coating_type"}
    old_snapshot = {k: get_job_field(order, k) for k in tracked}
    was_closed = {sec for sec in PRODUCTION_SECTIONS if section_status(order, sec) == "completed"}
    stages_before = work_log.capture(order)

    for k in SPEC_FIRST:
        if k in update_data:
            set_job_field(order, k, update_data[k])
    if "customer_id" in update_data and order.customer_id:
        order.party_name = await db.scalar(select(Customer.name).where(Customer.id == order.customer_id)) or order.party_name

    sync_order_derived_totals(order)
    if coating_type_from_hsl(order.hsl_coating) is not None:
        update_data.pop("coating_type", None)
    if (order.qty or 0) > 0 and (order.ups or 0) > 0:
        update_data.pop("sheet_quantity", None)

    active = active_sections(order)
    for sec in PRODUCTION_SECTIONS:
        if sec not in active:
            update_data.pop(f"{sec}_status", None)

    requested = {sec: update_data[f"{sec}_status"] for sec in active if f"{sec}_status" in update_data}
    workflows.ensure_chronological(active, {sec: section_status(order, sec) for sec in active}, requested)
    _validate_section_completion(order, update_data)

    for key, value in update_data.items():
        if key not in SPEC_FIRST:
            set_job_field(order, key, value)

    sync_order_derived_totals(order)
    sync_ready_qty(order)

    status_fields = [f for f in update_data if f.endswith("_status") and f != "status"]
    if status_fields and order.job_status == JobStatus.CREATED and any(
        update_data[f] in ("in_progress", "completed") for f in status_fields
    ):
        order.job_status = JobStatus.IN_PRODUCTION

    for sec_field in status_fields:
        if update_data[sec_field] != "completed":
            continue
        sec = sec_field.removesuffix("_status")
        nxt = next_section(active, sec)
        if nxt is None:
            continue
        src_field = STAGE_OUTPUT.get(sec)
        dst_field = STAGE_FIELDS[nxt][0] if nxt in STAGE_FIELDS else None
        if src_field and dst_field:
            src_val = getattr(order, src_field, None)
            if src_val not in (None, "", 0) and getattr(order, dst_field, None) in (None, "", 0):
                setattr(order, dst_field, src_val)
        if section_status(order, nxt) == "pending":
            setattr(order, f"{nxt}_status", "in_progress")

    recompute_production_chain(order, active, was_closed)

    for sec_field in status_fields:
        sec = sec_field.removesuffix("_status")
        if old_snapshot.get(sec_field) == "completed" and update_data[sec_field] in ("in_progress", "pending"):
            if sec in active:
                for downstream in active[active.index(sec) + 1:]:
                    if section_status(order, downstream) != "pending":
                        setattr(order, f"{downstream}_status", "pending")
            if order.job_status == JobStatus.PRINTED:
                order.job_status = JobStatus.IN_PRODUCTION

    if section_status(order, "transport") == "completed" and order.job_status == JobStatus.IN_PRODUCTION:
        order.job_status = JobStatus.PRINTED

    if materials_changed and data.materials is not None:
        await inventory.return_from_job(db, actor, order)
        await db.flush()
        if data.materials:
            await inventory.assign_to_job(db, actor, order, data.materials)

    new_snapshot = {k: get_job_field(order, k) for k in tracked}
    diff = _diff_for_log(old_snapshot, new_snapshot)
    if diff:
        _write_update_log(db, order.id, actor, diff)
    await work_log.record(db, actor, order, stages_before, work_log.capture(order), set(requested))

    await db.flush()
    await log_audit(
        db, "orders", order.id, "UPDATE", actor=actor,
        entity_name=f"Order #{order.order_number} / Job #{order.job_number} ({order.job_name})",
        new_values={k: new_snapshot.get(k) for k in update_data if k in new_snapshot},
        description=f"Updated Job Card #{order.job_number} (Order #{order.order_number})",
    )
    return order


async def change_job_status(db: AsyncSession, actor: Actor, job_id: int, target: str) -> Order:
    order = await lock_order(db, job_id, job_only=True)
    workflows.ensure_job_transition(order.job_status, target)
    permissions.ensure_can_change_job_status(actor.user, target)

    old_status = order.job_status
    order.job_status = target
    if target == JobStatus.PRINTED:
        await inventory.consume_job_allocations(db, order)
    elif target == JobStatus.CANCELLED and old_status in (JobStatus.CREATED, JobStatus.IN_PRODUCTION):
        await inventory.return_from_job(db, actor, order)
    elif target == JobStatus.DELIVERED:
        order.completed_at = datetime.now(timezone.utc)

    await log_audit(
        db, "orders", order.id, "UPDATE", actor=actor,
        entity_name=f"Order #{order.order_number} / Job #{order.job_number}",
        old_values={"job_status": old_status},
        new_values={"job_status": target},
        description=f"Job Card #{order.job_number}: {old_status} -> {target}",
    )
    return order
