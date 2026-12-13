"""Day-end inputs: each signed-in user enters, for a working day, the material
they used on every job card stage they worked on that day. Anyone can use it, but
only for their own work."""
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.day_end import DayEndSubmit
from app.services import day_end
from app.services.audit import Actor

router = APIRouter(prefix="/day-end", tags=["Day-end inputs"])


@router.get("/pending")
async def pending(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Days on which this user still owes day-end inputs (empty for most people)."""
    days = await day_end.pending_days(db, user)
    return {"count": len(days), "days": days}


@router.get("")
async def get_day(
    day: date | None = Query(None, alias="date"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await day_end.day_sheet(db, user, day or day_end.local_now().date())


@router.put("")
async def submit_day(
    data: DayEndSubmit,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await day_end.save_day(
        db, Actor.from_request(user, request), data.date,
        [entry.model_dump() for entry in data.entries],
    )
    await db.commit()
    return await day_end.day_sheet(db, user, data.date)
