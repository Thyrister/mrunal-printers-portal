"""Department-flow prototype API — Sales -> Production Planning -> Purchasing.

Deliberately unauthenticated: this is the "new approach" sandbox reachable from
the login screen without signing in, so the flow can be finalized before it is
folded into the main portal. Gate it with FLOW_PROTOTYPE_ENABLED=false to turn
the whole surface off.

The prototype owns its own tables (sales_enquiries, material_requirements,
purchase_requests) but reads real raw-material stock, and on the way out it
creates genuine Order and PrintJob rows so the handoff into the existing
portal is real rather than simulated.
"""
import math
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import get_db
from app.models.customer import Customer
from app.models.flow import (
    PR_STATUS_TO_REQUIREMENT,
    EnquiryStatus,
    MaterialRequirement,
    PurchaseRequest,
    PurchaseRequestEvent,
    PurchaseRequestStatus,
    RequirementStatus,
    SalesEnquiry,
)
from app.models.inventory import InventoryItem, JobMaterialAllocation
from app.models.order import JobStatus, Order, OrderStatus, OrderType, active_sections, recompute_production_chain
from app.models.settings import StockAdjustment
from app.schemas.flow import (
    EnquiryCreate,
    EnquiryUpdate,
    PurchaseRequestUpdate,
    RaiseRequest,
    RequirementCreate,
    RequirementUpdate,
    ReviewAction,
    SubstituteRequest,
)
from app.services.material_alternatives import find_alternatives


def require_flow_enabled() -> None:
    if not settings.FLOW_PROTOTYPE_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")


router = APIRouter(
    prefix="/flow", tags=["Department Flow (prototype)"],
    dependencies=[Depends(require_flow_enabled)],
)

ROLES = ("sales", "production_planning", "purchasing")

# Ratios mirroring the Job Card spreadsheet — how many sheets one unit yields.
SUGGESTION_RATIOS = [
    # (label, name keywords, sheets-per-unit divisor or None for 1:1, unit)
    ("Duplex / Paper", ("duplex", "paper"), None, "Sheets"),
    ("Film", ("film",), 190.0, "Kg"),
    ("Gum", ("gum",), 350.0, "Kg"),
    ("Chemical", ("chemical",), 625.0, "Litre"),
    ("Thinner", ("thinner", "thiner"), 215.0, "Kg"),
]


# ─────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────
def _actor(x_flow_role: str | None) -> str:
    role = (x_flow_role or "").strip().lower()
    return role if role in ROLES else "unknown"


# Serializing a requirement walks material -> purchase request -> events, so
# every fetch eager-loads the whole chain. Without this the response would try
# to lazy-load after the session has been committed and expired, which raises
# MissingGreenlet on the async driver.
_REQUIREMENT_LOAD = (
    selectinload(MaterialRequirement.material),
    selectinload(MaterialRequirement.purchase_request).selectinload(PurchaseRequest.events),
)
_ENQUIRY_LOAD = (
    selectinload(SalesEnquiry.requirements).selectinload(MaterialRequirement.material),
    selectinload(SalesEnquiry.requirements)
    .selectinload(MaterialRequirement.purchase_request)
    .selectinload(PurchaseRequest.events),
)


async def _get_enquiry(db: AsyncSession, enquiry_id: int) -> SalesEnquiry:
    enq = (await db.execute(
        select(SalesEnquiry).options(*_ENQUIRY_LOAD).where(SalesEnquiry.id == enquiry_id)
    )).scalar_one_or_none()
    if not enq:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    return enq


async def _reload_enquiry(db: AsyncSession, enquiry_id: int) -> SalesEnquiry:
    """Re-read an enquiry after a commit, with relationships freshly loaded."""
    db.expire_all()
    return await _get_enquiry(db, enquiry_id)


async def _get_requirement(db: AsyncSession, requirement_id: int) -> MaterialRequirement:
    req = (await db.execute(
        select(MaterialRequirement).options(*_REQUIREMENT_LOAD)
        .where(MaterialRequirement.id == requirement_id)
    )).scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Requirement not found")
    return req


async def _reload_requirement(db: AsyncSession, requirement_id: int) -> MaterialRequirement:
    """Re-read a requirement after a commit, with relationships freshly loaded."""
    db.expire_all()
    return await _get_requirement(db, requirement_id)


def _available_stock(req: MaterialRequirement) -> float:
    return float(req.material.current_stock or 0) if req.material else 0.0


def _sync_stock_status(req: MaterialRequirement) -> None:
    """Refresh the stock-driven statuses. Purchasing-driven states
    (requested / ordered / not_found) are left for Purchasing to move, except
    that a request already satisfied by stock is closed out as in_stock."""
    stock_driven = {
        RequirementStatus.PENDING.value,
        RequirementStatus.IN_STOCK.value,
        RequirementStatus.SHORTFALL.value,
    }
    covered = _available_stock(req) >= float(req.required_quantity or 0)
    if req.status in stock_driven:
        req.status = (
            RequirementStatus.IN_STOCK.value if covered
            else RequirementStatus.SHORTFALL.value
        )
    elif req.status == RequirementStatus.RECEIVED.value and covered:
        req.status = RequirementStatus.IN_STOCK.value


def _requirement_out(req: MaterialRequirement) -> dict:
    stock = _available_stock(req)
    required = float(req.required_quantity or 0)
    shortfall = max(0.0, required - stock)
    pr = req.purchase_request
    return {
        "id": req.id,
        "enquiry_id": req.enquiry_id,
        "material_id": req.material_id,
        "material_name": req.material_name,
        "unit": req.unit or (req.material.unit if req.material else None),
        "required_quantity": required,
        "available_stock": stock,
        "shortfall": round(shortfall, 3),
        "is_fulfilled": stock >= required,
        "status": req.status,
        "available_at": req.available_at.isoformat() if req.available_at else None,
        "notes": req.notes,
        "substitute_for_material_id": req.substitute_for_material_id,
        "substitute_for_name": req.substitute_for_name,
        "purchase_request": {
            "id": pr.id,
            "status": pr.status,
            "requested_quantity": float(pr.requested_quantity or 0),
            "expected_date": pr.expected_date.isoformat() if pr.expected_date else None,
            "supplier_name": pr.supplier_name,
            "notes": pr.notes,
            "created_at": pr.created_at.isoformat() if pr.created_at else None,
            "updated_at": pr.updated_at.isoformat() if pr.updated_at else None,
            "events": [
                {
                    "id": e.id,
                    "status": e.status,
                    "expected_date": e.expected_date.isoformat() if e.expected_date else None,
                    "note": e.note,
                    "actor_role": e.actor_role,
                    "created_at": e.created_at.isoformat() if e.created_at else None,
                }
                for e in (pr.events or [])
            ],
        } if pr else None,
        "created_at": req.created_at.isoformat() if req.created_at else None,
    }


def _readiness(enq: SalesEnquiry, reqs: list[MaterialRequirement]) -> dict:
    """Can this enquiry become a print job yet, and if not, why not."""
    blockers: list[str] = []
    if enq.status == EnquiryStatus.REJECTED.value:
        blockers.append("Enquiry was rejected.")
    if enq.status != EnquiryStatus.APPROVED.value:
        blockers.append("Production Planning has not approved this enquiry yet.")
    if not reqs:
        blockers.append("No inventory requirements have been added yet.")

    unfulfilled = [r for r in reqs if _available_stock(r) < float(r.required_quantity or 0)]
    for r in unfulfilled:
        short = float(r.required_quantity or 0) - _available_stock(r)
        unit = r.unit or (r.material.unit if r.material else "")
        eta = f" — expected {r.available_at.isoformat()}" if r.available_at else ""
        blockers.append(
            f"{r.material_name}: short by {short:g} {unit}".rstrip() + eta
        )
    if enq.print_job_id:
        blockers.append("A print job has already been created for this enquiry.")

    return {
        "can_create_job": not blockers,
        "blockers": blockers,
        "total_requirements": len(reqs),
        "fulfilled_requirements": len(reqs) - len(unfulfilled),
        "awaiting_purchasing": len([
            r for r in reqs
            if r.status in (RequirementStatus.REQUESTED.value,
                            RequirementStatus.ORDERED.value,
                            RequirementStatus.NOT_FOUND.value)
        ]),
    }


async def _enquiry_out(db: AsyncSession, enq: SalesEnquiry, detail: bool = False) -> dict:
    reqs = list(enq.requirements or [])
    for r in reqs:
        _sync_stock_status(r)

    data = {
        "id": enq.id,
        "enquiry_number": enq.enquiry_number,
        "customer_name": enq.customer_name,
        "company_name": enq.company_name,
        "job_name": enq.job_name,
        "size": enq.size,
        "quantity": enq.quantity,
        "customer_id": enq.customer_id,
        "contact_person": enq.contact_person,
        "phone": enq.phone,
        "email": enq.email,
        "city": enq.city,
        "paper_type": enq.paper_type,
        "gsm": enq.gsm,
        "printing": enq.printing,
        "cards_per_sheet": enq.cards_per_sheet,
        "rate": float(enq.rate) if enq.rate is not None else None,
        "delivery_date": enq.delivery_date.isoformat() if enq.delivery_date else None,
        "notes": enq.notes,
        "status": enq.status,
        "review_notes": enq.review_notes,
        "order_id": enq.order_id,
        "print_job_id": enq.print_job_id,
        "created_by_role": enq.created_by_role,
        "created_at": enq.created_at.isoformat() if enq.created_at else None,
        "updated_at": enq.updated_at.isoformat() if enq.updated_at else None,
        "readiness": _readiness(enq, reqs),
    }
    if enq.order_id:
        order = (await db.execute(select(Order).where(Order.id == enq.order_id))).scalar_one_or_none()
        data["order_number"] = order.order_number if order else None
        data["order_status"] = order.status if order else None
        data["print_job_number"] = order.job_number if order else None
        data["print_job_status"] = order.job_status if order else None
    elif enq.print_job_id:
        job = (await db.execute(select(Order).where(Order.id == enq.print_job_id))).scalar_one_or_none()
        data["print_job_number"] = job.job_number if job else None
        data["print_job_status"] = job.job_status if job else None
    if detail:
        data["requirements"] = [_requirement_out(r) for r in reqs]
    return data


# ─────────────────────────────────────────────────────────────────────────
# Meta / dashboard
# ─────────────────────────────────────────────────────────────────────────
@router.get("/meta")
async def flow_meta():
    """Everything the UI needs to render labels and status choices."""
    return {
        "roles": [
            {"value": "sales", "label": "Sales"},
            {"value": "production_planning", "label": "Production Planning"},
            {"value": "purchasing", "label": "Purchasing"},
        ],
        "enquiry_statuses": [s.value for s in EnquiryStatus],
        "requirement_statuses": [s.value for s in RequirementStatus],
        "purchase_request_statuses": [
            {"value": PurchaseRequestStatus.PENDING.value, "label": "Pending"},
            {"value": PurchaseRequestStatus.ORDER_PLACED.value, "label": "Order Placed"},
            {"value": PurchaseRequestStatus.NOT_FOUND_YET.value, "label": "Not Found Yet"},
            {"value": PurchaseRequestStatus.MATERIAL_RECEIVED.value, "label": "Material Received"},
            {"value": PurchaseRequestStatus.CANCELLED.value, "label": "Cancelled"},
        ],
    }


@router.get("/materials")
async def list_flow_materials(db: AsyncSession = Depends(get_db)):
    """Inventory items with live stock, for the requirement pickers.

    The prototype is unauthenticated, so it cannot reuse /api/materials.
    Only the fields the flow screens actually need are exposed.
    """
    rows = (await db.execute(
        select(InventoryItem).order_by(InventoryItem.name)
    )).scalars().all()
    return [
        {
            "id": m.id,
            "name": m.name,
            "unit": m.unit,
            "current_stock": float(m.current_stock or 0),
            "low_stock_threshold": float(m.low_stock_threshold or 0),
        }
        for m in rows
    ]


@router.get("/summary")
async def flow_summary(db: AsyncSession = Depends(get_db)):
    """Counts driving each department's badge on the flow home screen."""
    async def count(model, *where):
        q = select(func.count(model.id))
        for w in where:
            q = q.where(w)
        return (await db.execute(q)).scalar() or 0

    enquiries = (await db.execute(select(SalesEnquiry).options(*_ENQUIRY_LOAD))).scalars().all()
    ready = 0
    for e in enquiries:
        reqs = list(e.requirements or [])
        for r in reqs:
            _sync_stock_status(r)
        if _readiness(e, reqs)["can_create_job"]:
            ready += 1

    return {
        "sales": {
            "total": len(enquiries),
            "submitted": await count(SalesEnquiry, SalesEnquiry.status == EnquiryStatus.SUBMITTED.value),
            "approved": await count(SalesEnquiry, SalesEnquiry.status == EnquiryStatus.APPROVED.value),
            "rejected": await count(SalesEnquiry, SalesEnquiry.status == EnquiryStatus.REJECTED.value),
        },
        "production_planning": {
            "awaiting_review": await count(
                SalesEnquiry,
                SalesEnquiry.status.in_([EnquiryStatus.SUBMITTED.value, EnquiryStatus.UNDER_REVIEW.value]),
            ),
            "ready_for_job": ready,
            "jobs_created": await count(SalesEnquiry, SalesEnquiry.print_job_id.isnot(None)),
        },
        "purchasing": {
            "open": await count(
                PurchaseRequest,
                PurchaseRequest.status.in_([
                    PurchaseRequestStatus.PENDING.value,
                    PurchaseRequestStatus.NOT_FOUND_YET.value,
                ]),
            ),
            "ordered": await count(PurchaseRequest, PurchaseRequest.status == PurchaseRequestStatus.ORDER_PLACED.value),
            "received": await count(PurchaseRequest, PurchaseRequest.status == PurchaseRequestStatus.MATERIAL_RECEIVED.value),
        },
    }


# ─────────────────────────────────────────────────────────────────────────
# Sales
# ─────────────────────────────────────────────────────────────────────────
@router.post("/enquiries", status_code=201)
async def create_enquiry(
    data: EnquiryCreate,
    db: AsyncSession = Depends(get_db),
    x_flow_role: str | None = Header(default=None),
):
    next_num = ((await db.execute(select(func.max(SalesEnquiry.enquiry_number)))).scalar() or 1000) + 1
    enq = SalesEnquiry(
        **data.model_dump(),
        enquiry_number=next_num,
        status=EnquiryStatus.SUBMITTED.value,
        created_by_role=_actor(x_flow_role),
    )
    db.add(enq)
    await db.commit()
    return await _enquiry_out(db, await _reload_enquiry(db, enq.id), detail=True)


@router.get("/enquiries")
async def list_enquiries(
    status: str | None = Query(None),
    search: str = Query("", max_length=100),
    ready_only: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    query = select(SalesEnquiry).options(*_ENQUIRY_LOAD)
    count_query = select(func.count(SalesEnquiry.id))
    if status:
        query = query.where(SalesEnquiry.status == status)
        count_query = count_query.where(SalesEnquiry.status == status)
    if search:
        term = f"%{search}%"
        cond = or_(
            SalesEnquiry.customer_name.ilike(term),
            SalesEnquiry.company_name.ilike(term),
            SalesEnquiry.job_name.ilike(term),
        )
        query = query.where(cond)
        count_query = count_query.where(cond)

    total = (await db.execute(count_query)).scalar() or 0
    rows = (await db.execute(
        query.order_by(SalesEnquiry.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()

    items = [await _enquiry_out(db, e) for e in rows]
    if ready_only:
        items = [i for i in items if i["readiness"]["can_create_job"]]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/enquiries/{enquiry_id}")
async def get_enquiry(enquiry_id: int, db: AsyncSession = Depends(get_db)):
    enq = await _get_enquiry(db, enquiry_id)
    return await _enquiry_out(db, enq, detail=True)


@router.put("/enquiries/{enquiry_id}")
async def update_enquiry(
    enquiry_id: int, data: EnquiryUpdate, db: AsyncSession = Depends(get_db)
):
    enq = await _get_enquiry(db, enquiry_id)
    if enq.status == EnquiryStatus.APPROVED.value:
        raise HTTPException(
            status_code=400,
            detail="This enquiry is already approved and has an order against it — edit the order instead.",
        )
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(enq, k, v)
    await db.commit()
    return await _enquiry_out(db, await _reload_enquiry(db, enq.id), detail=True)


@router.delete("/enquiries/{enquiry_id}", status_code=204)
async def delete_enquiry(enquiry_id: int, db: AsyncSession = Depends(get_db)):
    enq = await _get_enquiry(db, enquiry_id)
    if enq.order_id or enq.print_job_id:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete — this enquiry already produced an order or print job.",
        )
    await db.delete(enq)
    await db.commit()


# ─────────────────────────────────────────────────────────────────────────
# Production Planning — review & requirements
# ─────────────────────────────────────────────────────────────────────────
@router.post("/enquiries/{enquiry_id}/review")
async def start_review(enquiry_id: int, db: AsyncSession = Depends(get_db)):
    enq = await _get_enquiry(db, enquiry_id)
    if enq.status == EnquiryStatus.SUBMITTED.value:
        enq.status = EnquiryStatus.UNDER_REVIEW.value
        await db.commit()
        enq = await _reload_enquiry(db, enq.id)
    return await _enquiry_out(db, enq, detail=True)


@router.get("/enquiries/{enquiry_id}/suggest-materials")
async def suggest_materials(enquiry_id: int, db: AsyncSession = Depends(get_db)):
    """Suggest requirement lines from the enquiry quantity, using the same
    sheet ratios the Job Card material calculator uses."""
    enq = await _get_enquiry(db, enquiry_id)
    cps = max(1, int(enq.cards_per_sheet or 2))
    sheets = math.ceil(enq.quantity / cps)

    materials = (await db.execute(select(InventoryItem))).scalars().all()

    def match(keywords: tuple[str, ...]) -> InventoryItem | None:
        """Prefer an exact name match, then the least-decorated name, so
        'Film' wins over 'Test Film' for the film keyword."""
        for kw in keywords:
            hits = [m for m in materials if kw in (m.name or "").lower()]
            if not hits:
                continue
            exact = [m for m in hits if (m.name or "").strip().lower() == kw]
            return exact[0] if exact else min(hits, key=lambda m: len(m.name or ""))
        return None

    suggestions = []
    for label, keywords, divisor, default_unit in SUGGESTION_RATIOS:
        mat = match(keywords)
        qty = float(sheets) if divisor is None else round(sheets / divisor, 3)
        stock = float(mat.current_stock or 0) if mat else 0.0
        suggestions.append({
            "material_id": mat.id if mat else None,
            "material_name": mat.name if mat else label,
            "unit": (mat.unit if mat else default_unit),
            "required_quantity": qty,
            "available_stock": stock,
            "is_fulfilled": bool(mat) and stock >= qty,
            "matched": mat is not None,
        })

    return {"sheets_required": sheets, "cards_per_sheet": cps, "suggestions": suggestions}


@router.post("/enquiries/{enquiry_id}/requirements", status_code=201)
async def add_requirement(
    enquiry_id: int, data: RequirementCreate, db: AsyncSession = Depends(get_db)
):
    enq = await _get_enquiry(db, enquiry_id)
    unit = data.unit
    if data.material_id:
        mat = (await db.execute(
            select(InventoryItem).where(InventoryItem.id == data.material_id)
        )).scalar_one_or_none()
        if not mat:
            raise HTTPException(status_code=400, detail="Inventory item not found")
        unit = unit or mat.unit

    req = MaterialRequirement(
        enquiry_id=enq.id,
        material_id=data.material_id,
        material_name=data.material_name,
        unit=unit,
        required_quantity=data.required_quantity,
        notes=data.notes,
        status=RequirementStatus.PENDING.value,
    )
    db.add(req)
    if enq.status == EnquiryStatus.SUBMITTED.value:
        enq.status = EnquiryStatus.UNDER_REVIEW.value
    await db.commit()
    req = await _reload_requirement(db, req.id)
    _sync_stock_status(req)
    await db.commit()
    return _requirement_out(await _reload_requirement(db, req.id))


@router.put("/requirements/{requirement_id}")
async def update_requirement(
    requirement_id: int, data: RequirementUpdate, db: AsyncSession = Depends(get_db)
):
    req = await _get_requirement(db, requirement_id)
    payload = data.model_dump(exclude_unset=True)
    if "material_id" in payload and payload["material_id"]:
        mat = (await db.execute(
            select(InventoryItem).where(InventoryItem.id == payload["material_id"])
        )).scalar_one_or_none()
        if not mat:
            raise HTTPException(status_code=400, detail="Inventory item not found")
        payload.setdefault("material_name", mat.name)
        payload.setdefault("unit", mat.unit)
    for k, v in payload.items():
        setattr(req, k, v)
    await db.commit()
    req = await _reload_requirement(db, req.id)
    _sync_stock_status(req)
    await db.commit()
    return _requirement_out(await _reload_requirement(db, req.id))


@router.delete("/requirements/{requirement_id}", status_code=204)
async def delete_requirement(requirement_id: int, db: AsyncSession = Depends(get_db)):
    req = await _get_requirement(db, requirement_id)
    await db.delete(req)
    await db.commit()


@router.get("/requirements/{requirement_id}/alternatives")
async def requirement_alternatives(requirement_id: int, db: AsyncSession = Depends(get_db)):
    """Nearest in-stock substitutes for a requirement that can't be met."""
    req = await _get_requirement(db, requirement_id)
    alts = await find_alternatives(
        db,
        target_name=req.material_name,
        required_quantity=float(req.required_quantity or 0),
        exclude_material_id=req.material_id,
    )
    return {
        "requirement_id": req.id,
        "material_name": req.material_name,
        "required_quantity": float(req.required_quantity or 0),
        "available_stock": _available_stock(req),
        "alternatives": alts,
    }


@router.post("/requirements/{requirement_id}/substitute")
async def substitute_requirement(
    requirement_id: int, data: SubstituteRequest, db: AsyncSession = Depends(get_db)
):
    """Point a requirement at an alternative material, remembering the original."""
    req = await _get_requirement(db, requirement_id)
    mat = (await db.execute(
        select(InventoryItem).where(InventoryItem.id == data.material_id)
    )).scalar_one_or_none()
    if not mat:
        raise HTTPException(status_code=400, detail="Inventory item not found")
    if req.purchase_request:
        raise HTTPException(
            status_code=400,
            detail="This requirement is already with Purchasing — cancel that request before substituting.",
        )

    if req.substitute_for_material_id is None:
        req.substitute_for_material_id = req.material_id
        req.substitute_for_name = req.material_name

    req.material_id = mat.id
    req.material_name = mat.name
    req.unit = mat.unit
    if data.required_quantity is not None:
        req.required_quantity = data.required_quantity
    req.status = RequirementStatus.PENDING.value

    await db.commit()
    req = await _reload_requirement(db, req.id)
    _sync_stock_status(req)
    await db.commit()
    return _requirement_out(await _reload_requirement(db, req.id))


@router.post("/requirements/{requirement_id}/raise", status_code=201)
async def raise_to_purchasing(
    requirement_id: int, data: RaiseRequest, db: AsyncSession = Depends(get_db)
):
    """Hand a shortfall to the Purchasing team."""
    req = await _get_requirement(db, requirement_id)
    if req.purchase_request:
        raise HTTPException(
            status_code=400, detail="This requirement has already been sent to Purchasing."
        )
    shortfall = max(0.0, float(req.required_quantity or 0) - _available_stock(req))
    if shortfall <= 0:
        raise HTTPException(
            status_code=400,
            detail=f"{req.material_name} is already in stock — nothing to request.",
        )

    pr = PurchaseRequest(
        requirement_id=req.id,
        enquiry_id=req.enquiry_id,
        status=PurchaseRequestStatus.PENDING.value,
        requested_quantity=round(shortfall, 3),
        supplier_name=data.supplier_name,
        notes=data.notes,
    )
    db.add(pr)
    await db.flush()
    db.add(PurchaseRequestEvent(
        purchase_request_id=pr.id,
        status=PurchaseRequestStatus.PENDING.value,
        note=data.notes or f"Requirement raised for {round(shortfall, 3):g} {req.unit or ''}".strip(),
        actor_role="production_planning",
    ))
    req.status = RequirementStatus.REQUESTED.value
    await db.commit()
    return _requirement_out(await _reload_requirement(db, req.id))


# ─────────────────────────────────────────────────────────────────────────
# Production Planning — approve & create the job
# ─────────────────────────────────────────────────────────────────────────
async def _resolve_customer(db: AsyncSession, enq: SalesEnquiry) -> Customer:
    """Reuse a matching customer, otherwise create one from the enquiry."""
    if enq.customer_id:
        cust = (await db.execute(
            select(Customer).where(Customer.id == enq.customer_id)
        )).scalar_one_or_none()
        if cust:
            return cust

    match = (await db.execute(
        select(Customer).where(
            or_(
                func.lower(Customer.name) == enq.customer_name.strip().lower(),
                func.lower(Customer.company_name) == enq.company_name.strip().lower(),
            )
        )
    )).scalars().first()
    if match:
        return match

    cust = Customer(
        name=enq.customer_name,
        company_name=enq.company_name,
        contact_person=enq.contact_person,
        phone=enq.phone,
        email=enq.email,
        city=enq.city,
    )
    db.add(cust)
    await db.flush()
    return cust


@router.post("/enquiries/{enquiry_id}/approve")
async def approve_enquiry(
    enquiry_id: int, data: ReviewAction, db: AsyncSession = Depends(get_db)
):
    """Approve an enquiry — this creates the real sale Order it becomes."""
    enq = await _get_enquiry(db, enquiry_id)
    if enq.status == EnquiryStatus.APPROVED.value:
        raise HTTPException(status_code=400, detail="This enquiry is already approved.")
    if enq.status == EnquiryStatus.REJECTED.value:
        raise HTTPException(status_code=400, detail="This enquiry was rejected.")

    customer = await _resolve_customer(db, enq)

    next_num = ((await db.execute(select(func.max(Order.order_number)))).scalar() or 0) + 1
    rate = float(enq.rate or 0)
    subtotal = round(rate * enq.quantity, 2)
    tax_rate = 18.0
    tax_amount = round(subtotal * tax_rate / 100, 2)
    ups = enq.cards_per_sheet or None

    order = Order(
        order_number=next_num,
        order_type=OrderType.SALE.value,
        customer_id=customer.id,
        party_name=customer.name,
        order_date=datetime.now(timezone.utc),
        deliver_by_date=enq.delivery_date,
        job_name=enq.job_name,
        job_size=enq.size,
        full_size=enq.size,
        printing=enq.printing,
        paper_type=enq.paper_type,
        gsm=enq.gsm,
        ups=ups,
        qty=enq.quantity,
        sheet_quantity=math.ceil(enq.quantity / ups) if ups else None,
        rate=enq.rate,
        subtotal=subtotal,
        billing_options=["with_gst"],
        tax_rate=tax_rate,
        tax_amount=tax_amount,
        total=round(subtotal + tax_amount, 2),
        # Approved by Production Planning means the order is live, and a print
        # job can only link to a confirmed order.
        status=OrderStatus.CONFIRMED.value,
        notes=f"Created from Sales Enquiry #{enq.enquiry_number} ({enq.job_name})",
    )
    db.add(order)
    await db.flush()

    enq.status = EnquiryStatus.APPROVED.value
    enq.order_id = order.id
    enq.customer_id = customer.id
    if data.review_notes:
        enq.review_notes = data.review_notes

    await db.commit()
    return await _enquiry_out(db, await _reload_enquiry(db, enq.id), detail=True)


@router.post("/enquiries/{enquiry_id}/reject")
async def reject_enquiry(
    enquiry_id: int, data: ReviewAction, db: AsyncSession = Depends(get_db)
):
    enq = await _get_enquiry(db, enquiry_id)
    if enq.order_id:
        raise HTTPException(
            status_code=400, detail="An order already exists for this enquiry."
        )
    enq.status = EnquiryStatus.REJECTED.value
    enq.review_notes = data.review_notes
    await db.commit()
    return await _enquiry_out(db, await _reload_enquiry(db, enq.id), detail=True)


@router.post("/enquiries/{enquiry_id}/create-job", status_code=201)
async def create_print_job(enquiry_id: int, db: AsyncSession = Depends(get_db)):
    """Turn a fully-sourced, approved enquiry into a real print job.

    Gated on every material requirement being covered by stock on hand. The
    requirements become actual job allocations, so stock moves exactly as it
    would in the main portal.
    """
    enq = await _get_enquiry(db, enquiry_id)
    reqs = list(enq.requirements or [])
    for r in reqs:
        _sync_stock_status(r)

    readiness = _readiness(enq, reqs)
    if not readiness["can_create_job"]:
        raise HTTPException(
            status_code=400,
            detail="Cannot create the print job yet — " + "; ".join(readiness["blockers"]),
        )

    order = (await db.execute(select(Order).where(Order.id == enq.order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=400, detail="Linked sales order not found.")

    next_num = max(
        ((await db.execute(select(func.max(Order.job_number)))).scalar() or 99), 99
    ) + 1
    cps = enq.cards_per_sheet or order.ups or 2

    order.job_number = next_num
    order.job_date = datetime.now(timezone.utc)
    order.party_name = order.party_name or enq.customer_name
    order.ups = cps
    order.sheet_quantity = math.ceil(enq.quantity / cps)
    order.full_size = order.full_size or enq.size
    order.job_status = JobStatus.CREATED.value
    recompute_production_chain(order, active_sections(order))

    # Requirements become real allocations on the unified `orders` row, deducting from stock.
    for r in reqs:
        if not r.material_id or not r.material:
            continue
        qty = float(r.required_quantity or 0)
        r.material.current_stock = float(r.material.current_stock or 0) - qty
        db.add(JobMaterialAllocation(
            order_id=order.id,
            material_id=r.material_id,
            quantity_assigned=qty,
        ))

    enq.print_job_id = order.id
    await db.commit()
    return await _enquiry_out(db, await _reload_enquiry(db, enq.id), detail=True)


# ─────────────────────────────────────────────────────────────────────────
# Purchasing
# ─────────────────────────────────────────────────────────────────────────
@router.get("/purchase-requests")
async def list_purchase_requests(
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    query = select(PurchaseRequest).options(selectinload(PurchaseRequest.events))
    if status:
        query = query.where(PurchaseRequest.status == status)
    rows = (await db.execute(query.order_by(PurchaseRequest.created_at.desc()))).scalars().all()

    out = []
    for pr in rows:
        req = (await db.execute(
            select(MaterialRequirement).options(selectinload(MaterialRequirement.material))
            .where(MaterialRequirement.id == pr.requirement_id)
        )).scalar_one_or_none()
        enq = (await db.execute(
            select(SalesEnquiry).where(SalesEnquiry.id == pr.enquiry_id)
        )).scalar_one_or_none()
        out.append({
            "id": pr.id,
            "status": pr.status,
            "requested_quantity": float(pr.requested_quantity or 0),
            "expected_date": pr.expected_date.isoformat() if pr.expected_date else None,
            "supplier_name": pr.supplier_name,
            "notes": pr.notes,
            "created_at": pr.created_at.isoformat() if pr.created_at else None,
            "updated_at": pr.updated_at.isoformat() if pr.updated_at else None,
            "requirement": {
                "id": req.id,
                "material_id": req.material_id,
                "material_name": req.material_name,
                "unit": req.unit,
                "required_quantity": float(req.required_quantity or 0),
                "available_stock": _available_stock(req),
                "status": req.status,
            } if req else None,
            "enquiry": {
                "id": enq.id,
                "enquiry_number": enq.enquiry_number,
                "customer_name": enq.customer_name,
                "company_name": enq.company_name,
                "job_name": enq.job_name,
                "quantity": enq.quantity,
                "delivery_date": enq.delivery_date.isoformat() if enq.delivery_date else None,
                "status": enq.status,
            } if enq else None,
            "events": [
                {
                    "id": e.id,
                    "status": e.status,
                    "expected_date": e.expected_date.isoformat() if e.expected_date else None,
                    "note": e.note,
                    "actor_role": e.actor_role,
                    "created_at": e.created_at.isoformat() if e.created_at else None,
                }
                for e in (pr.events or [])
            ],
        })
    return {"items": out, "total": len(out)}


@router.put("/purchase-requests/{request_id}")
async def update_purchase_request(
    request_id: int,
    data: PurchaseRequestUpdate,
    db: AsyncSession = Depends(get_db),
    x_flow_role: str | None = Header(default=None),
):
    """Purchasing moves a request along; the requirement follows automatically."""
    pr = (await db.execute(
        select(PurchaseRequest).where(PurchaseRequest.id == request_id)
    )).scalar_one_or_none()
    if not pr:
        raise HTTPException(status_code=404, detail="Purchase request not found")

    valid = {s.value for s in PurchaseRequestStatus}
    if data.status not in valid:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown status '{data.status}'. Expected one of: {', '.join(sorted(valid))}.",
        )
    if data.status == PurchaseRequestStatus.ORDER_PLACED.value and not data.expected_date:
        raise HTTPException(
            status_code=400,
            detail="An expected availability date is required when marking an order as placed.",
        )

    req = (await db.execute(
        select(MaterialRequirement).where(MaterialRequirement.id == pr.requirement_id)
    )).scalar_one_or_none()

    was_received = pr.status == PurchaseRequestStatus.MATERIAL_RECEIVED.value
    pr.status = data.status
    if data.expected_date is not None:
        pr.expected_date = data.expected_date
    if data.supplier_name is not None:
        pr.supplier_name = data.supplier_name
    if data.notes is not None:
        pr.notes = data.notes

    db.add(PurchaseRequestEvent(
        purchase_request_id=pr.id,
        status=data.status,
        expected_date=data.expected_date,
        note=data.notes,
        actor_role=_actor(x_flow_role) if x_flow_role else "purchasing",
    ))

    if req:
        # Keep the Production Planning view in step with Purchasing.
        req.status = PR_STATUS_TO_REQUIREMENT.get(data.status, req.status)
        req.available_at = pr.expected_date if data.status == PurchaseRequestStatus.ORDER_PLACED.value else None

        # Receiving the material actually puts it on the shelf.
        if data.status == PurchaseRequestStatus.MATERIAL_RECEIVED.value and not was_received:
            qty = float(pr.requested_quantity or 0)
            if req.material_id and qty > 0:
                mat = (await db.execute(
                    select(InventoryItem).where(InventoryItem.id == req.material_id)
                )).scalar_one_or_none()
                if mat:
                    mat.current_stock = float(mat.current_stock or 0) + qty
                    db.add(StockAdjustment(
                        material_id=mat.id,
                        adjustment_type="+",
                        quantity=qty,
                        reason=f"Purchase request #{pr.id} received (enquiry #{pr.enquiry_id})",
                    ))

    await db.commit()
    if req:
        refreshed = await _reload_requirement(db, req.id)
        _sync_stock_status(refreshed)
        await db.commit()
    pr = (await db.execute(
        select(PurchaseRequest).where(PurchaseRequest.id == request_id)
    )).scalar_one()
    return {"detail": "Purchase request updated", "id": pr.id, "status": pr.status}
