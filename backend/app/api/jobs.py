import math
import re
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import or_, select, func
from app.database import get_db
from app.models.order import (
    DERIVED_QTY_FIELDS,
    PRODUCTION_SECTIONS,
    STAGE_FIELDS,
    STAGE_OUTPUT,
    JobStatus,
    Order,
    OrderStatus,
    OrderType,
    active_sections,
    recompute_production_chain,
    sync_ready_qty,
)
from app.models.print_job import PrintJobUpdateLog
from app.models.inventory import InventoryItem, MaterialConsumptionLog, JobMaterialAllocation
from app.models.customer import Customer
from app.models.settings import Setting
from app.schemas.order import NONE_VALUE, has_printing
from app.schemas.print_job import (
    PrintJobCreate,
    PrintJobUpdate,
    JobStatusUpdate,
    MaterialCalcRequest,
    MaterialCalcResponse,
    MaterialCalcSuggestion,
    UpdateLogOut,
    SECTION_FIELDS,
)
from app.api.deps import get_current_user, require_roles
from app.services.audit import log_audit
from app.services.pdf import generate_job_card_pdf
from app.models.user import User

router = APIRouter(prefix="/jobs", tags=["Print Jobs"])

DEFAULT_RATIOS = {
    "cards_per_sheet": 2,
    "film_sheets_per_kg": 190,
    "gum_sheets_per_kg": 350,
    "chemical_sheets_per_lit": 625,
    "thinner_sheets_per_lit": 215,
}

PRODUCTION_ORDER: tuple[str, ...] = PRODUCTION_SECTIONS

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


def _derive_coating_type(hsl_coating: list[str] | None) -> str | None:
    real = [x for x in (hsl_coating or []) if x and x != NONE_VALUE]
    return ", ".join(real)[:100] if real else None


def _classify_section(field_name: str) -> str:
    for section, fields in SECTION_FIELDS.items():
        if field_name in fields:
            return section
    return "other"


def _next_section(active: tuple[str, ...], sec: str) -> str | None:
    if sec not in active:
        return None
    idx = active.index(sec)
    return active[idx + 1] if idx + 1 < len(active) else None


SECTION_COMPLETION_REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "printing": ("printing_net_qty", "printing_wastage"),
    "uv": ("uv_qty", "uv_wastage", "uv_net_qty"),
    "lamination": ("lamination_qty", "lamination_wastage", "lamination_net_qty"),
    "aqua": ("aqua_qty", "aqua_wastage", "aqua_net_qty"),
    "punching": ("punching_qty", "punching_wastage", "punching_net_qty"),
    "pasting": ("pasting_qty", "pasting_wastage", "pasting_net_qty"),
    "coating": ("coating_qty", "coating_wastage", "coating_net_qty"),
    "final_cutting": ("final_cutting_wastage", "final_qty"),
    "packing": ("packing_qty",),
}


def _get_job_field(order: Order, field: str):
    if field == "paper_gsm":
        return str(order.gsm) if order.gsm is not None else None
    if field == "party_name":
        return order.customer.name if order.customer else (order.party_name or "")
    if field == "order_id":
        return order.id
    attr = JOB_TO_ORDER_ATTR.get(field, field)
    return getattr(order, attr, None)


def _set_job_field(order: Order, field: str, value) -> None:
    if field == "order_id":
        return
    if field == "paper_gsm":
        order.gsm = _parse_gsm(value)
        return
    attr = JOB_TO_ORDER_ATTR.get(field, field)
    setattr(order, attr, value)


def _validate_section_completion(order: Order, update_data: dict) -> None:
    for sec, required in SECTION_COMPLETION_REQUIREMENTS.items():
        status_field = f"{sec}_status"
        if update_data.get(status_field) != "completed":
            continue
        missing: list[str] = []
        for f in required:
            val = update_data[f] if f in update_data else _get_job_field(order, f)
            is_wastage = f.endswith("_wastage")
            if val is None:
                missing.append(f)
            elif not is_wastage and (val == 0 or val == ""):
                missing.append(f)
        if missing:
            pretty = ", ".join(m.replace("_", " ") for m in missing)
            raise HTTPException(
                status_code=400,
                detail=f"Cannot mark {sec.replace('_', ' ').title()} as Completed — please fill: {pretty}.",
            )


def _validate_chronological_status(order: Order, update_data: dict) -> None:
    rank = {"pending": 0, "in_progress": 1, "completed": 2}
    active = active_sections(order)
    effective: dict[str, str] = {}
    for sec in active:
        key = f"{sec}_status"
        effective[sec] = update_data.get(key) if key in update_data else getattr(order, key, "pending") or "pending"

    for sec in active:
        key = f"{sec}_status"
        if key not in update_data:
            continue
        old_val = getattr(order, key, "pending") or "pending"
        new_val = update_data[key]
        if rank.get(new_val, 0) <= rank.get(old_val, 0):
            continue
        idx = active.index(sec)
        for prior in active[:idx]:
            if effective.get(prior) != "completed":
                pretty = prior.replace("_", " ").title()
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot start {sec.replace('_', ' ').title()} until {pretty} is completed.",
                )


def _is_empty_or_zero(v) -> bool:
    return v is None or v == "" or v == 0 or v == "0"


def _diff_for_log(old: dict, new: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for k, new_v in new.items():
        old_v = old.get(k)
        if old_v == new_v:
            continue
        if _is_empty_or_zero(old_v) and _is_empty_or_zero(new_v):
            continue
        out[k] = {"old": old_v, "new": new_v}
    return out


async def _load_ratios(db: AsyncSession) -> dict:
    result = await db.execute(select(Setting).where(Setting.key == "material_ratios"))
    setting = result.scalar_one_or_none()
    if not setting:
        return dict(DEFAULT_RATIOS)
    merged = dict(DEFAULT_RATIOS)
    if isinstance(setting.value, dict):
        merged.update(setting.value)
    return merged


async def _find_material_by_keywords(db: AsyncSession, *keywords: str) -> InventoryItem | None:
    for kw in keywords:
        res = await db.execute(
            select(InventoryItem).where(InventoryItem.name.ilike(f"%{kw}%")).limit(1)
        )
        m = res.scalar_one_or_none()
        if m:
            return m
    return None


async def _write_update_log(
    db: AsyncSession, order_id: int, user: User, diff: dict[str, dict]
) -> None:
    by_section: dict[str, dict] = {}
    for field_name, change in diff.items():
        sec = _classify_section(field_name)
        by_section.setdefault(sec, {})[field_name] = change
    for sec, changes in by_section.items():
        db.add(
            PrintJobUpdateLog(
                order_id=order_id,
                section=sec,
                user_id=user.id,
                user_email=user.email,
                user_role=user.role,
                changes=changes,
            )
        )


def serialize_job_fields(order: Order) -> dict:
    """Serialize a unified `Order` entry into the Job Card API shape."""
    party = order.customer.name if order.customer else (order.party_name or "")
    return {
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
        "hsl_coating": list(order.hsl_coating or []),
        "ctp_plate_type": order.ctp_plate_type,
        "plate_quantity": int(order.plate_quantity or 0),
        "printing_net_qty": order.printing_net_qty,
        "printing_wastage": order.printing_wastage,
        "ink_c": order.ink_c,
        "ink_m": order.ink_m,
        "ink_y": order.ink_y,
        "ink_k": order.ink_k,
        "ink_sp1": order.ink_sp1,
        "ink_sp2": order.ink_sp2,
        "ink_sp3": order.ink_sp3,
        "ink_sp4": order.ink_sp4,
        "uv_qty": order.uv_qty,
        "uv_wastage": order.uv_wastage,
        "uv_net_qty": order.uv_net_qty,
        "uv_film": order.uv_film,
        "uv_gum": order.uv_gum,
        "gloss_uv": order.gloss_uv,
        "matt_uv": order.matt_uv,
        "aqua": order.aqua,
        "drip": order.drip,
        "punching_qty": order.punching_qty,
        "punching_wastage": order.punching_wastage,
        "punching_net_qty": order.punching_net_qty,
        "lamination_qty": order.lamination_qty,
        "lamination_wastage": order.lamination_wastage,
        "lamination_net_qty": order.lamination_net_qty,
        "aqua_qty": order.aqua_qty,
        "aqua_wastage": order.aqua_wastage,
        "aqua_net_qty": order.aqua_net_qty,
        "pasting_qty": order.pasting_qty,
        "pasting_wastage": order.pasting_wastage,
        "pasting_net_qty": order.pasting_net_qty,
        "coating_qty": order.coating_qty,
        "coating_wastage": order.coating_wastage,
        "coating_net_qty": order.coating_net_qty,
        "coating_type": order.coating_type,
        "food_grade": order.food_grade,
        "thinner": order.thinner,
        "final_cutting_wastage": order.final_cutting_wastage,
        "final_qty": order.final_qty,
        "ready_qty": order.ready_qty,
        "packing_qty": order.packing_qty,
        "packing_bundles": order.packing_bundles,
        "packing_boxes": order.packing_boxes,
        "transporter": order.transporter,
        "tempo": order.tempo,
        "transport_address": order.transport_address,
        "instructions": order.notes,
        "status": order.job_status or JobStatus.CREATED.value,
        "printing_status": order.printing_status or "pending",
        "uv_status": order.uv_status or "pending",
        "punching_status": order.punching_status or "pending",
        "lamination_status": order.lamination_status or "pending",
        "aqua_status": order.aqua_status or "pending",
        "pasting_status": order.pasting_status or "pending",
        "coating_status": order.coating_status or "pending",
        "final_cutting_status": order.final_cutting_status or "pending",
        "packing_status": order.packing_status or "pending",
        "transport_status": order.transport_status or "pending",
        "completed_at": order.completed_at,
        "created_at": order.created_at,
        "materials": [],
    }


async def _build_job_out(db: AsyncSession, order: Order) -> dict:
    data = serialize_job_fields(order)
    allocs = await db.execute(
        select(JobMaterialAllocation).where(JobMaterialAllocation.order_id == order.id)
    )
    materials_out = []
    for a in allocs.scalars().all():
        mat = (await db.execute(select(InventoryItem).where(InventoryItem.id == a.material_id))).scalar_one_or_none()
        materials_out.append({
            "id": a.id,
            "material_id": a.material_id,
            "material_name": mat.name if mat else None,
            "material_unit": mat.unit if mat else None,
            "quantity_assigned": float(a.quantity_assigned),
            "quantity_used": float(a.quantity_used),
        })
    data["materials"] = materials_out
    return data


async def _assign_materials(db: AsyncSession, order: Order, material_items: list) -> None:
    for item in material_items:
        mat = (await db.execute(select(InventoryItem).where(InventoryItem.id == item.material_id))).scalar_one_or_none()
        if not mat:
            raise HTTPException(status_code=400, detail=f"Material ID {item.material_id} not found")
        alloc = JobMaterialAllocation(
            order_id=order.id,
            material_id=item.material_id,
            quantity_assigned=item.quantity_assigned,
            quantity_used=0,
        )
        db.add(alloc)
        mat.current_stock = float(mat.current_stock) - item.quantity_assigned


async def _return_materials(db: AsyncSession, order: Order) -> None:
    allocs = await db.execute(
        select(JobMaterialAllocation).where(JobMaterialAllocation.order_id == order.id)
    )
    for a in allocs.scalars().all():
        mat = (await db.execute(select(InventoryItem).where(InventoryItem.id == a.material_id))).scalar_one_or_none()
        if mat:
            mat.current_stock = float(mat.current_stock) + float(a.quantity_assigned)
        await db.delete(a)


async def _mark_materials_used(db: AsyncSession, order: Order) -> None:
    allocs = await db.execute(
        select(JobMaterialAllocation).where(JobMaterialAllocation.order_id == order.id)
    )
    for a in allocs.scalars().all():
        if float(a.quantity_used) == 0:
            a.quantity_used = a.quantity_assigned
            mat = (await db.execute(select(InventoryItem).where(InventoryItem.id == a.material_id))).scalar_one_or_none()
            if mat:
                mat.total_consumed = float(mat.total_consumed) + float(a.quantity_assigned)
            db.add(MaterialConsumptionLog(
                material_id=a.material_id,
                order_id=order.id,
                quantity_consumed=float(a.quantity_assigned),
            ))


def _sync_order_derived_totals(order: Order) -> None:
    """Keep sheet_quantity, billing totals, and coating_type consistent on `order`."""
    if (order.ups or 0) > 0 and (order.qty or 0) > 0:
        order.sheet_quantity = math.ceil(order.qty / order.ups)
    if not has_printing(order.printing):
        order.printing_front = None
        order.printing_back = None
    derived_coating = _derive_coating_type(order.hsl_coating)
    if derived_coating is not None:
        order.coating_type = derived_coating
    rate = float(order.rate or 0)
    qty_val = int(order.qty or 0)
    subtotal = round(rate * qty_val, 2)
    order.subtotal = subtotal
    tax_rate = float(order.tax_rate or 0)
    order.tax_amount = round(subtotal * (tax_rate / 100), 2)
    order.total = round(subtotal + float(order.tax_amount), 2)


@router.get("", response_model=dict)
async def list_jobs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None),
    search: str = Query("", max_length=100),
    order_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    base_cond = Order.job_number.is_not(None)
    query = select(Order).where(base_cond)
    count_query = select(func.count(Order.id)).where(base_cond)

    if status:
        query = query.where(Order.job_status == status)
        count_query = count_query.where(Order.job_status == status)
    if order_id is not None:
        query = query.where(Order.id == order_id)
        count_query = count_query.where(Order.id == order_id)
    if search:
        cust_ids = select(Customer.id).where(Customer.name.ilike(f"%{search}%"))
        cond = or_(
            Order.party_name.ilike(f"%{search}%"),
            Order.job_name.ilike(f"%{search}%"),
            Order.customer_id.in_(cust_ids),
        )
        query = query.where(cond)
        count_query = count_query.where(cond)

    total = (await db.execute(count_query)).scalar() or 0
    results = await db.execute(
        query.order_by(Order.job_date.desc().nullslast(), Order.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = results.scalars().unique().all()
    return {
        "items": [await _build_job_out(db, o) for o in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total else 0,
    }


@router.get("/{job_id}")
async def get_job(job_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(
        select(Order).where(Order.id == job_id, Order.job_number.is_not(None))
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Job not found")
    return await _build_job_out(db, order)


@router.post("", status_code=201)
async def create_job(
    data: PrintJobCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles("super_admin", "admin", "manager")),
):
    """Initialize a Job Card directly on the existing confirmed `orders` row."""
    if not data.order_id:
        raise HTTPException(
            status_code=400,
            detail="A job card must be linked to a confirmed sales order. Select the order first.",
        )
    order_res = await db.execute(select(Order).where(Order.id == data.order_id))
    order = order_res.scalar_one_or_none()
    if not order or order.order_type != OrderType.SALE:
        raise HTTPException(status_code=400, detail="Linked sales order not found")
    if order.status != OrderStatus.CONFIRMED:
        raise HTTPException(
            status_code=400,
            detail=f"Only confirmed orders can have a job card (order is '{order.status}').",
        )
    if order.job_number is not None:
        raise HTTPException(
            status_code=400,
            detail="This order already has a job card.",
        )

    max_num = await db.execute(select(func.max(Order.job_number)))
    next_num = max((max_num.scalar() or 99), 99) + 1

    incoming = data.model_dump(exclude_unset=True, exclude={"materials", "order_id", "date"})

    # Apply Cutting & Production inputs (and any explicitly edited fields) to the SAME order row.
    # Shared fields that already exist on the order are preserved unless a non-empty update was sent.
    SHARED_SPEC_FIELDS = {
        "party_name",
        "customer_id",
        "job_name",
        "job_description",
        "quantity",
        "delivery_date",
        "paper_type",
        "paper_gsm",
        "cards_per_sheet",
        "sheet_quantity",
        "card_size",
        "printing",
        "printing_front",
        "printing_back",
        "surface_finishing",
        "punching",
        "pasting",
        "hsl_coating",
        "instructions",
    }

    for field, val in incoming.items():
        if field in SHARED_SPEC_FIELDS:
            current_val = _get_job_field(order, field)
            # Keep the order's existing value if caller sent blank/zero default.
            if val is None or val == "" or (isinstance(val, list) and len(val) == 0 and current_val):
                continue
            if field in ("quantity", "sheet_quantity") and (val or 0) <= 0:
                continue
        _set_job_field(order, field, val)

    if order.customer_id:
        cust = (await db.execute(select(Customer).where(Customer.id == order.customer_id))).scalar_one_or_none()
        if cust:
            order.party_name = cust.name

    if not order.ups:
        order.ups = data.cards_per_sheet or 2
    if not order.full_size and order.job_size:
        order.full_size = order.job_size

    _sync_order_derived_totals(order)

    party = order.customer.name if order.customer else order.party_name
    for val, label in ((party, "customer"), (order.job_name, "job name"), (order.qty, "order quantity")):
        if not val:
            raise HTTPException(
                status_code=400,
                detail=f"The linked order has no {label}. Add it to the sales order first.",
            )

    order.job_number = next_num
    order.job_date = data.date
    order.job_status = JobStatus.CREATED.value

    recompute_production_chain(order, active_sections(order))

    if data.materials:
        await _assign_materials(db, order, data.materials)

    await db.commit()
    await db.refresh(order)
    await log_audit(
        db,
        "orders",
        order.id,
        "UPDATE",
        user=user,
        request=request,
        entity_name=f"Order #{order.order_number} / Job #{next_num} ({order.job_name})",
        new_values={"job_number": next_num, "job_status": order.job_status, "job_name": order.job_name, "quantity": order.qty},
        description=f"Initialized Job Card #{next_num} on Order #{order.order_number}",
    )
    await db.commit()
    return await _build_job_out(db, order)


@router.put("/{job_id}")
async def update_job(
    job_id: int,
    data: PrintJobUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Update Job Card / Cutting / Production fields directly on the unified `orders` row."""
    result = await db.execute(
        select(Order).where(Order.id == job_id, Order.job_number.is_not(None))
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Job not found")
    if order.job_status not in (JobStatus.CREATED, JobStatus.IN_PRODUCTION):
        raise HTTPException(status_code=400, detail="Only created/in-production jobs can be edited")

    update_data = data.model_dump(exclude_unset=True, exclude={"materials", "order_id"})

    if update_data.get("wastage_allowance") is None:
        update_data.pop("wastage_allowance", None)

    # Operators may edit Cutting & Materials and Production sections, NOT Information fields.
    if user.role == "operator":
        info_fields = set(SECTION_FIELDS["information"])
        forbidden = [k for k in update_data.keys() if k in info_fields]
        if forbidden:
            raise HTTPException(
                status_code=403,
                detail=f"Operators cannot modify Information fields: {', '.join(forbidden)}",
            )

    # Snapshot old values (in Job API field names) before mutating.
    tracked_fields = set(update_data.keys()) | set(DERIVED_QTY_FIELDS) | {"sheet_quantity", "coating_type"}
    old_snapshot: dict = {k: _get_job_field(order, k) for k in tracked_fields}
    was_closed = {
        sec for sec in PRODUCTION_ORDER
        if (getattr(order, f"{sec}_status", None) or "pending") == "completed"
    }

    # Apply non-status shared spec changes first so active_sections reflects any choice edits.
    SPEC_FIRST = (
        "customer_id",
        "party_name",
        "job_name",
        "job_description",
        "quantity",
        "card_size",
        "printing",
        "printing_front",
        "printing_back",
        "surface_finishing",
        "punching",
        "pasting",
        "hsl_coating",
        "paper_type",
        "paper_gsm",
        "cards_per_sheet",
        "delivery_date",
        "instructions",
        "date",
    )
    for k in SPEC_FIRST:
        if k in update_data:
            _set_job_field(order, k, update_data[k])

    if "customer_id" in update_data and order.customer_id:
        cust = (await db.execute(select(Customer).where(Customer.id == order.customer_id))).scalar_one_or_none()
        if cust:
            order.party_name = cust.name

    _sync_order_derived_totals(order)
    # If Coating Type comes from HSL Coating on this order, keep it authoritative.
    if _derive_coating_type(order.hsl_coating) is not None:
        update_data.pop("coating_type", None)
    # When both qty and ups exist, sheet_quantity is always ceil(qty / ups).
    if (order.qty or 0) > 0 and (order.ups or 0) > 0:
        update_data.pop("sheet_quantity", None)

    active = active_sections(order)
    for sec in PRODUCTION_ORDER:
        if sec not in active:
            update_data.pop(f"{sec}_status", None)

    _validate_chronological_status(order, update_data)
    _validate_section_completion(order, update_data)

    for key, value in update_data.items():
        if key not in SPEC_FIRST:
            _set_job_field(order, key, value)

    _sync_order_derived_totals(order)
    sync_ready_qty(order)

    section_status_fields = {f for f in update_data.keys() if f.endswith("_status") and f != "status"}
    if section_status_fields and order.job_status == JobStatus.CREATED:
        if any(update_data[f] in ("in_progress", "completed") for f in section_status_fields):
            order.job_status = JobStatus.IN_PRODUCTION

    for sec_field in section_status_fields:
        sec = sec_field.removesuffix("_status")
        if update_data[sec_field] != "completed":
            continue
        nxt = _next_section(active, sec)
        if nxt is None:
            continue
        src_field = STAGE_OUTPUT.get(sec)
        dst_field = STAGE_FIELDS[nxt][0] if nxt in STAGE_FIELDS else None
        if src_field and dst_field:
            src_val = getattr(order, src_field, None)
            dst_val = getattr(order, dst_field, None)
            if src_val not in (None, "", 0) and dst_val in (None, "", 0):
                setattr(order, dst_field, src_val)
        next_status_field = f"{nxt}_status"
        if (getattr(order, next_status_field, "pending") or "pending") == "pending":
            setattr(order, next_status_field, "in_progress")

    recompute_production_chain(order, active, was_closed)

    # Backward cascade on section revert
    for sec_field in section_status_fields:
        sec = sec_field.removesuffix("_status")
        new_val = update_data[sec_field]
        old_val = old_snapshot.get(sec_field)
        if old_val == "completed" and new_val in ("in_progress", "pending"):
            if sec in active:
                idx = active.index(sec)
                for downstream in active[idx + 1:]:
                    f = f"{downstream}_status"
                    if (getattr(order, f, "pending") or "pending") != "pending":
                        setattr(order, f, "pending")
            if order.job_status == JobStatus.PRINTED:
                order.job_status = JobStatus.IN_PRODUCTION

    if (order.transport_status or "pending") == "completed" and order.job_status == JobStatus.IN_PRODUCTION:
        order.job_status = JobStatus.PRINTED

    if data.materials is not None:
        old_allocs = await db.execute(
            select(JobMaterialAllocation).where(JobMaterialAllocation.order_id == order.id)
        )
        for a in old_allocs.scalars().all():
            mat = (await db.execute(select(InventoryItem).where(InventoryItem.id == a.material_id))).scalar_one_or_none()
            if mat:
                mat.current_stock = float(mat.current_stock) + float(a.quantity_assigned)
            await db.delete(a)
        if data.materials:
            await _assign_materials(db, order, data.materials)

    new_snapshot = {k: _get_job_field(order, k) for k in tracked_fields}
    diff = _diff_for_log(old_snapshot, new_snapshot)
    if diff:
        await _write_update_log(db, order.id, user, diff)

    await db.commit()
    await db.refresh(order)
    await log_audit(
        db,
        "orders",
        order.id,
        "UPDATE",
        user=user,
        request=request,
        entity_name=f"Order #{order.order_number} / Job #{order.job_number} ({order.job_name})",
        new_values={k: new_snapshot.get(k) for k in update_data.keys() if k in new_snapshot},
        description=f"Updated Job Card #{order.job_number} (Order #{order.order_number})",
    )
    await db.commit()
    return await _build_job_out(db, order)


@router.post("/{job_id}/status")
async def update_job_status(
    job_id: int,
    data: JobStatusUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Order).where(Order.id == job_id, Order.job_number.is_not(None))
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Job not found")

    valid_transitions = {
        JobStatus.CREATED: [JobStatus.IN_PRODUCTION, JobStatus.CANCELLED],
        JobStatus.IN_PRODUCTION: [JobStatus.PRINTED, JobStatus.CANCELLED],
        JobStatus.PRINTED: [JobStatus.DELIVERED],
        JobStatus.DELIVERED: [],
        JobStatus.CANCELLED: [],
    }
    allowed = valid_transitions.get(order.job_status, [])
    if data.status not in [s.value for s in allowed]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot transition from '{order.job_status}' to '{data.status}'. Allowed: {[s.value for s in allowed]}",
        )

    if data.status == JobStatus.CANCELLED and user.role not in ("super_admin", "admin"):
        raise HTTPException(status_code=403, detail="Only admin can cancel print jobs")

    old_status = order.job_status
    order.job_status = data.status

    if data.status == JobStatus.PRINTED:
        await _mark_materials_used(db, order)
    elif data.status == JobStatus.CANCELLED:
        if old_status in (JobStatus.CREATED, JobStatus.IN_PRODUCTION):
            await _return_materials(db, order)
    elif data.status == JobStatus.DELIVERED:
        order.completed_at = datetime.now(timezone.utc)

    await log_audit(
        db,
        "orders",
        order.id,
        "UPDATE",
        user=user,
        request=request,
        entity_name=f"Order #{order.order_number} / Job #{order.job_number}",
        old_values={"job_status": old_status},
        new_values={"job_status": data.status},
        description=f"Job Card #{order.job_number}: {old_status} -> {data.status}",
    )
    await db.commit()
    return await _build_job_out(db, order)


@router.get("/{job_id}/pdf")
async def download_job_card_pdf(job_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(
        select(Order).where(Order.id == job_id, Order.job_number.is_not(None))
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Job not found")

    pdf_bytes = generate_job_card_pdf(order)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=JobCard_{order.job_number}.pdf"},
    )


@router.post("/calc-materials", response_model=MaterialCalcResponse)
async def calc_materials(
    data: MaterialCalcRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ratios = await _load_ratios(db)
    cps = max(1, int(data.cards_per_sheet or ratios.get("cards_per_sheet", 2)))
    sheets = math.ceil(data.quantity / cps)

    targets = [
        ("Paper / Duplex", ["duplex", "paper"], float(sheets), "sheets"),
        ("PVC Film", ["film"], round(sheets / float(ratios["film_sheets_per_kg"]), 3), "kg"),
        ("Gum", ["gum"], round(sheets / float(ratios["gum_sheets_per_kg"]), 3), "kg"),
        ("Chemical", ["chemical"], round(sheets / float(ratios["chemical_sheets_per_lit"]), 3), "lit"),
        ("Thinner", ["thinner", "thiner"], round(sheets / float(ratios["thinner_sheets_per_lit"]), 3), "lit"),
    ]

    suggestions: list[MaterialCalcSuggestion] = []
    for label, keywords, qty, default_unit in targets:
        mat = await _find_material_by_keywords(db, *keywords)
        suggestions.append(
            MaterialCalcSuggestion(
                material_id=mat.id if mat else None,
                name=mat.name if mat else label,
                suggested_quantity=qty,
                unit=mat.unit if mat else default_unit,
                available_stock=float(mat.current_stock) if mat else 0.0,
                matched=mat is not None,
                note=None if mat else f"No matching material found in inventory for '{label}'",
            )
        )

    if data.plate_quantity and data.plate_quantity > 0:
        plate = await _find_material_by_keywords(db, "plate", "ctp")
        suggestions.append(
            MaterialCalcSuggestion(
                material_id=plate.id if plate else None,
                name=plate.name if plate else "CTP Plate",
                suggested_quantity=float(data.plate_quantity),
                unit=plate.unit if plate else "plates",
                available_stock=float(plate.current_stock) if plate else 0.0,
                matched=plate is not None,
                note=None if plate else "No CTP Plate material found in inventory",
            )
        )

    return MaterialCalcResponse(
        sheets_required=sheets,
        cards_per_sheet=cps,
        suggestions=suggestions,
    )


@router.get("/{job_id}/update-logs", response_model=list[UpdateLogOut])
async def list_update_logs(
    job_id: int,
    section: str | None = Query(None, description="Filter by section name"),
    limit: int = Query(200, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles("super_admin", "admin")),
):
    exists = await db.execute(select(Order.id).where(Order.id == job_id, Order.job_number.is_not(None)))
    if not exists.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Job not found")

    q = select(PrintJobUpdateLog).where(PrintJobUpdateLog.order_id == job_id)
    if section:
        q = q.where(PrintJobUpdateLog.section == section)
    q = q.order_by(PrintJobUpdateLog.created_at.desc()).limit(limit)
    rows = (await db.execute(q)).scalars().all()
    return [
        UpdateLogOut(
            id=r.id,
            print_job_id=r.order_id,
            section=r.section,
            user_id=r.user_id,
            user_email=r.user_email,
            user_role=r.user_role,
            changes=r.changes,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/meta/sections")
async def list_section_names(user: User = Depends(get_current_user)):
    return {"sections": list(SECTION_FIELDS.keys())}
