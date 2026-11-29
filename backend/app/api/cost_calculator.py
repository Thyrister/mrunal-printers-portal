from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import Response
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.api.deps import require_permission
from app.models.user import User
from app.models.cost_calculation import CostCalculation, CostCalculatorRate
from app.schemas.cost_calculator import (
    CostCalculationInputs, CostCalculationCreate, CostCalculationOut,
    RateCreate, RateUpdate, RateOut,
)
from app.services.cost_calculator import compute as compute_cost
from app.services.cost_calculator_pdf import generate_cost_pdf

router = APIRouter(prefix="/cost-calculator", tags=["Cost Calculator"])

_admin = require_permission("costing.use")


# ── Live preview (no DB write) ──────────────────────────────
@router.post("/preview")
async def preview(
    payload: CostCalculationInputs,
    user: User = Depends(_admin),
):
    return compute_cost(payload.model_dump())


# ── Saved calculations ──────────────────────────────────────
@router.get("/calculations", response_model=List[CostCalculationOut])
async def list_calculations(
    q: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_admin),
):
    stmt = select(CostCalculation).order_by(desc(CostCalculation.created_at))
    if q:
        stmt = stmt.where(CostCalculation.carton_name.ilike(f"%{q}%"))
    rows = (await db.execute(stmt)).scalars().all()
    return rows


@router.post("/calculations", response_model=CostCalculationOut, status_code=status.HTTP_201_CREATED)
async def create_calculation(
    payload: CostCalculationCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_admin),
):
    data = payload.model_dump()
    notes = data.pop("notes", None)
    results = compute_cost(data)
    record = CostCalculation(**data, notes=notes, results=results, created_by=user.id)
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record


@router.get("/calculations/{calc_id}", response_model=CostCalculationOut)
async def get_calculation(
    calc_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_admin),
):
    rec = (await db.execute(select(CostCalculation).where(CostCalculation.id == calc_id))).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Calculation not found")
    return rec


@router.put("/calculations/{calc_id}", response_model=CostCalculationOut)
async def update_calculation(
    calc_id: int,
    payload: CostCalculationCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_admin),
):
    rec = (await db.execute(select(CostCalculation).where(CostCalculation.id == calc_id))).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Calculation not found")
    data = payload.model_dump()
    notes = data.pop("notes", None)
    for k, v in data.items():
        setattr(rec, k, v)
    rec.notes = notes
    rec.results = compute_cost(data)
    await db.commit()
    await db.refresh(rec)
    return rec


@router.delete("/calculations/{calc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_calculation(
    calc_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_admin),
):
    rec = (await db.execute(select(CostCalculation).where(CostCalculation.id == calc_id))).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Calculation not found")
    await db.delete(rec)
    await db.commit()


@router.get("/calculations/{calc_id}/pdf")
async def download_pdf(
    calc_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_admin),
):
    rec = (await db.execute(select(CostCalculation).where(CostCalculation.id == calc_id))).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Calculation not found")
    pdf = generate_cost_pdf(rec)
    safe = "".join(c if c.isalnum() else "_" for c in (rec.carton_name or "quotation"))[:40]
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=Quotation_{safe}_{rec.id}.pdf"},
    )


# ── Reference rate tables ───────────────────────────────────
@router.get("/rates", response_model=List[RateOut])
async def list_rates(
    category: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_admin),
):
    stmt = select(CostCalculatorRate).order_by(CostCalculatorRate.category, CostCalculatorRate.id)
    if category:
        stmt = stmt.where(CostCalculatorRate.category == category)
    return (await db.execute(stmt)).scalars().all()


@router.post("/rates", response_model=RateOut, status_code=status.HTTP_201_CREATED)
async def create_rate(
    payload: RateCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_admin),
):
    rec = CostCalculatorRate(**payload.model_dump())
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    return rec


@router.put("/rates/{rate_id}", response_model=RateOut)
async def update_rate(
    rate_id: int,
    payload: RateUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_admin),
):
    rec = (await db.execute(select(CostCalculatorRate).where(CostCalculatorRate.id == rate_id))).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Rate not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(rec, k, v)
    await db.commit()
    await db.refresh(rec)
    return rec


@router.delete("/rates/{rate_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rate(
    rate_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_admin),
):
    rec = (await db.execute(select(CostCalculatorRate).where(CostCalculatorRate.id == rate_id))).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Rate not found")
    await db.delete(rec)
    await db.commit()
