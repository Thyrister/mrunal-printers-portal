import math

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_permission
from app.core.errors import NotFound
from app.domain import permissions
from app.database import get_db
from app.models.customer import Customer
from app.models.inventory import InventoryItem
from app.models.order import Order
from app.models.print_job import PrintJobUpdateLog
from app.models.settings import Setting
from app.models.user import User
from app.schemas.print_job import (
    SECTION_FIELDS,
    JobStatusUpdate,
    MaterialCalcRequest,
    MaterialCalcResponse,
    MaterialCalcSuggestion,
    PrintJobCreate,
    PrintJobUpdate,
    UpdateLogOut,
)
from app.services import jobs as job_service
from app.services.audit import Actor
from app.services.jobs import job_out
from app.services.pdf import generate_job_card_pdf

router = APIRouter(prefix="/jobs", tags=["Print Jobs"])

DEFAULT_RATIOS = {
    "cards_per_sheet": 2,
    "film_sheets_per_kg": 190,
    "gum_sheets_per_kg": 350,
    "chemical_sheets_per_lit": 625,
    "thinner_sheets_per_lit": 215,
}


async def _get_job(db: AsyncSession, job_id: int, user: User | None = None) -> Order:
    order = (
        await db.execute(select(Order).where(Order.id == job_id, Order.job_number.is_not(None)))
    ).scalar_one_or_none()
    if not order:
        raise NotFound("Job not found")
    if user is not None:
        permissions.ensure_can_view_job(user, order)
    return order


async def _committed(db: AsyncSession, order: Order) -> dict:
    await db.commit()
    await db.refresh(order)
    return await job_out(db, order)


async def _load_ratios(db: AsyncSession) -> dict:
    setting = (await db.execute(select(Setting).where(Setting.key == "material_ratios"))).scalar_one_or_none()
    merged = dict(DEFAULT_RATIOS)
    if setting and isinstance(setting.value, dict):
        merged.update(setting.value)
    return merged


async def _find_material_by_keywords(db: AsyncSession, *keywords: str) -> InventoryItem | None:
    for kw in keywords:
        m = (
            await db.execute(select(InventoryItem).where(InventoryItem.name.ilike(f"%{kw}%")).limit(1))
        ).scalar_one_or_none()
        if m:
            return m
    return None


@router.get("", response_model=dict)
async def list_jobs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None),
    stage: str | None = Query(None, description="Only jobs waiting on this production stage"),
    search: str = Query("", max_length=100),
    order_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conds = [Order.job_number.is_not(None)]
    scope = job_service.job_scope(user)
    if scope is not None:
        conds.append(scope)
    if status:
        conds.append(Order.job_status == status)
    if stage:
        conds.append(Order.current_stage == stage)
    if order_id is not None:
        conds.append(Order.id == order_id)
    if search:
        cust_ids = select(Customer.id).where(Customer.name.ilike(f"%{search}%"))
        conds.append(or_(
            Order.party_name.ilike(f"%{search}%"),
            Order.job_name.ilike(f"%{search}%"),
            Order.customer_id.in_(cust_ids),
        ))

    total = (await db.execute(select(func.count(Order.id)).where(*conds))).scalar() or 0
    results = await db.execute(
        select(Order).where(*conds)
        .order_by(Order.job_date.asc().nullslast(), Order.id.asc())  # oldest registration first
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [await job_out(db, o) for o in results.scalars().unique().all()],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total else 0,
    }


@router.get("/stages")
async def job_stages(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Job cards waiting on each production stage, limited to the stages the user works on."""
    return await job_service.stage_summary(db, user)


@router.get("/{job_id}")
async def get_job(job_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    return await job_out(db, await _get_job(db, job_id, user))


@router.post("", status_code=201)
async def create_job(
    data: PrintJobCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("jobs.manage")),
):
    order = await job_service.create_job(db, Actor.from_request(user, request), data)
    return await _committed(db, order)


@router.put("/{job_id}")
async def update_job(
    job_id: int,
    data: PrintJobUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    order = await job_service.update_job(db, Actor.from_request(user, request), job_id, data)
    return await _committed(db, order)


@router.post("/{job_id}/status")
async def update_job_status(
    job_id: int,
    data: JobStatusUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    order = await job_service.change_job_status(db, Actor.from_request(user, request), job_id, data.status)
    return await _committed(db, order)


@router.get("/{job_id}/pdf")
async def download_job_card_pdf(job_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    order = await _get_job(db, job_id, user)
    return Response(
        content=generate_job_card_pdf(order),
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=JobCard_{order.job_number}.pdf"},
    )


@router.post("/calc-materials", response_model=MaterialCalcResponse)
async def calc_materials(
    data: MaterialCalcRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("jobs.manage")),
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
        suggestions.append(MaterialCalcSuggestion(
            material_id=mat.id if mat else None,
            name=mat.name if mat else label,
            suggested_quantity=qty,
            unit=mat.unit if mat else default_unit,
            available_stock=float(mat.current_stock) if mat else 0.0,
            matched=mat is not None,
            note=None if mat else f"No matching material found in inventory for '{label}'",
        ))

    if data.plate_quantity and data.plate_quantity > 0:
        plate = await _find_material_by_keywords(db, "plate", "ctp")
        suggestions.append(MaterialCalcSuggestion(
            material_id=plate.id if plate else None,
            name=plate.name if plate else "CTP Plate",
            suggested_quantity=float(data.plate_quantity),
            unit=plate.unit if plate else "plates",
            available_stock=float(plate.current_stock) if plate else 0.0,
            matched=plate is not None,
            note=None if plate else "No CTP Plate material found in inventory",
        ))

    return MaterialCalcResponse(sheets_required=sheets, cards_per_sheet=cps, suggestions=suggestions)


@router.get("/{job_id}/update-logs", response_model=list[UpdateLogOut])
async def list_update_logs(
    job_id: int,
    section: str | None = Query(None, description="Filter by section name"),
    limit: int = Query(200, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("logs.view")),
):
    await _get_job(db, job_id)
    q = select(PrintJobUpdateLog).where(PrintJobUpdateLog.order_id == job_id)
    if section:
        q = q.where(PrintJobUpdateLog.section == section)
    rows = (await db.execute(q.order_by(PrintJobUpdateLog.created_at.desc()).limit(limit))).scalars().all()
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
