"""Work reports API: who worked on what, per day, week, month or quarter."""
import csv
import io
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.config import settings
from app.database import get_db
from app.services import reports

router = APIRouter(prefix="/reports", tags=["Reports"], dependencies=[Depends(require_permission("reports.view"))])

PeriodParam = Literal["day", "week", "month", "quarter"]


def _window(period: PeriodParam, on: date | None) -> reports.Window:
    return reports.Window.of(period, on or datetime.now(settings.business_tz).date())


@router.get("/work")
async def work_summary(
    period: PeriodParam = Query("week"),
    on: date | None = Query(None, description="Any day in the period; defaults to today"),
    db: AsyncSession = Depends(get_db),
):
    return await reports.work_summary(db, _window(period, on))


@router.get("/work/export")
async def work_summary_csv(
    period: PeriodParam = Query("week"),
    on: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    window = _window(period, on)
    data = await reports.work_summary(db, window)
    return Response(
        content=summary_csv(data),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="work-report-{period}-{window.period.start}.csv"'},
    )


@router.get("/work/{user_id}")
async def work_detail(
    user_id: int,
    period: PeriodParam = Query("week"),
    on: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    detail = await reports.work_detail(db, _window(period, on), user_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="User not found")
    return detail


CSV_COLUMNS = (
    ("Name", "name"), ("Role", "role"), ("Jobs worked", "jobs_worked"),
    ("Stages completed", "stages_completed"), ("Reworked", "reworked"), ("Updates", "updates"),
    ("Active days", "active_days"), ("Sheets in", "sheets_in"), ("Wastage", "wastage"),
    ("Net output", "net_output"), ("Wastage %", "wastage_pct"), ("Yield %", "yield_pct"),
    ("Rework %", "rework_pct"), ("Avg stage minutes", "avg_stage_minutes"),
    ("Sheets per hour", "sheets_per_hour"), ("Office actions", "office_actions"),
)


def _cell(value) -> str:
    """Text a spreadsheet will show as-is: no formulas from user-typed names or materials."""
    if value is None or isinstance(value, (int, float)):
        return "" if value is None else str(value)
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def summary_csv(data: dict) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([f"Work report: {data['period']['label']}"])
    writer.writerow([h for h, _ in CSV_COLUMNS] + ["Materials"])
    for person in data["people"]:
        materials = "; ".join(
            f"{m['stage']} {m['label']}: {m['total']:g}{(' ' + m['unit']) if m['unit'] else ''}"
            for m in person["materials"]
        )
        writer.writerow([_cell(person[k]) for _, k in CSV_COLUMNS] + [_cell(materials)])
    return "\ufeff" + out.getvalue()
