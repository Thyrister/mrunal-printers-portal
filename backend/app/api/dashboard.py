from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from app.database import get_db
from app.models.order import Order, OrderType, OrderStatus, JobStatus
from app.models.customer import Customer
from app.models.inventory import InventoryItem, MaterialPurchase
from app.services.jobs import job_fields, job_scope
from app.api.deps import get_current_user, require_permission
from app.domain import permissions
from app.models.user import User

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

# Cancelled orders and enquiries do not count towards sales or purchases.
NOT_COUNTED = (OrderStatus.CANCELLED, OrderStatus.ENQUIRY)


@router.get("/summary")
async def dashboard_summary(db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("dashboard.view"))):
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    year_start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)

    # Month sales
    month_sales_q = await db.execute(
        select(func.coalesce(func.sum(Order.total), 0))
        .where(Order.order_type == OrderType.SALE, Order.status.notin_(NOT_COUNTED), Order.order_date >= month_start)
    )
    month_sales = float(month_sales_q.scalar() or 0)

    # Month purchases
    month_purchases_q = await db.execute(
        select(func.coalesce(func.sum(Order.total), 0))
        .where(Order.order_type == OrderType.PURCHASE, Order.status.notin_(NOT_COUNTED), Order.order_date >= month_start)
    )
    month_purchases = float(month_purchases_q.scalar() or 0)

    # Year sales
    year_sales_q = await db.execute(
        select(func.coalesce(func.sum(Order.total), 0))
        .where(Order.order_type == OrderType.SALE, Order.status.notin_(NOT_COUNTED), Order.order_date >= year_start)
    )
    year_sales = float(year_sales_q.scalar() or 0)

    # Year purchases
    year_purchases_q = await db.execute(
        select(func.coalesce(func.sum(Order.total), 0))
        .where(Order.order_type == OrderType.PURCHASE, Order.status.notin_(NOT_COUNTED), Order.order_date >= year_start)
    )
    year_purchases = float(year_purchases_q.scalar() or 0)

    # Counts
    total_customers = (await db.execute(select(func.count(Customer.id)).where(Customer.is_active == True))).scalar() or 0

    # Stock value = inventory on hand, valued at each material's latest purchase unit_price
    # Subquery: latest unit_price per material from MaterialPurchase
    latest_price_subq = (
        select(
            MaterialPurchase.material_id,
            MaterialPurchase.unit_price,
            func.row_number().over(
                partition_by=MaterialPurchase.material_id,
                order_by=MaterialPurchase.purchase_date.desc(),
            ).label("rn"),
        ).subquery()
    )
    materials_stock_q = await db.execute(
        select(
            func.coalesce(
                func.sum(InventoryItem.current_stock * func.coalesce(latest_price_subq.c.unit_price, 0)),
                0,
            )
        ).select_from(InventoryItem).outerjoin(
            latest_price_subq,
            and_(
                latest_price_subq.c.material_id == InventoryItem.id,
                latest_price_subq.c.rn == 1,
            ),
        )
    )
    total_stock_value = float(materials_stock_q.scalar() or 0)

    # Active jobs
    active_jobs = (await db.execute(
        select(func.count(Order.id)).where(
            Order.job_number.is_not(None),
            Order.job_status.in_([JobStatus.CREATED, JobStatus.IN_PRODUCTION]),
        )
    )).scalar() or 0

    # Overdue jobs
    overdue_jobs = (await db.execute(
        select(func.count(Order.id)).where(
            Order.job_number.is_not(None),
            Order.deliver_by_date < now,
            Order.job_status.in_([JobStatus.CREATED, JobStatus.IN_PRODUCTION]),
        )
    )).scalar() or 0

    # Overdue orders (deliver_by_date passed, still active)
    overdue_orders = (await db.execute(
        select(func.count(Order.id)).where(
            Order.deliver_by_date < now,
            Order.status.in_([OrderStatus.DRAFT, OrderStatus.CONFIRMED]),
        )
    )).scalar() or 0

    month_profit = month_sales - month_purchases
    year_profit = year_sales - year_purchases

    figures = {
        "month_sales": round(month_sales, 2),
        "month_purchases": round(month_purchases, 2),
        "month_profit": round(month_profit, 2),
        "month_profit_pct": round((month_profit / month_sales * 100) if month_sales else 0, 1),
        "year_sales": round(year_sales, 2),
        "year_purchases": round(year_purchases, 2),
        "year_profit": round(year_profit, 2),
        "year_profit_pct": round((year_profit / year_sales * 100) if year_sales else 0, 1),
        "total_stock_value": round(total_stock_value, 2),
    }
    if not permissions.has(user, "financials.view"):
        figures = {name: None for name in figures}
    return {
        **figures,
        "total_customers": total_customers,
        "active_jobs": active_jobs,
        "overdue_jobs": overdue_jobs,
        "overdue_orders": overdue_orders,
    }


@router.get("/sales-by-month")
async def sales_by_month(year: int = Query(None), db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("dashboard.view", "financials.view"))):
    target_year = year or datetime.now(timezone.utc).year
    months = []
    for m in range(1, 13):
        m_start = datetime(target_year, m, 1, tzinfo=timezone.utc)
        m_end = m_start + relativedelta(months=1)

        sales = (await db.execute(
            select(func.coalesce(func.sum(Order.total), 0))
            .where(Order.order_type == OrderType.SALE, Order.status.notin_(NOT_COUNTED), Order.order_date >= m_start, Order.order_date < m_end)
        )).scalar() or 0

        purchases = (await db.execute(
            select(func.coalesce(func.sum(Order.total), 0))
            .where(Order.order_type == OrderType.PURCHASE, Order.status.notin_(NOT_COUNTED), Order.order_date >= m_start, Order.order_date < m_end)
        )).scalar() or 0

        months.append({
            "month": m_start.strftime("%b"),
            "sales": round(float(sales), 2),
            "purchases": round(float(purchases), 2),
        })
    return months


@router.get("/jobs-summary")
async def jobs_summary(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    conds = [Order.job_number.is_not(None)]
    scope = job_scope(user)
    if scope is not None:
        conds.append(scope)
    counts = dict((await db.execute(
        select(Order.job_status, func.count(Order.id)).where(*conds).group_by(Order.job_status)
    )).all())
    return {status.value: counts.get(status, counts.get(status.value, 0)) for status in JobStatus}


@router.get("/overdue-jobs")
async def overdue_jobs(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    scope = job_scope(user)
    result = await db.execute(
        select(Order).where(
            *([scope] if scope is not None else []),
            Order.job_number.is_not(None),
            Order.deliver_by_date < now,
            Order.job_status.in_([JobStatus.CREATED, JobStatus.IN_PRODUCTION]),
        ).order_by(Order.deliver_by_date)
    )
    return [job_fields(j) for j in result.scalars().all()]


@router.get("/material-status")
async def material_status(db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("dashboard.view"))):
    result = await db.execute(select(InventoryItem).order_by(InventoryItem.name))
    materials = result.scalars().all()
    return [{
        "id": m.id,
        "name": m.name,
        "unit": m.unit,
        "current_stock": float(m.current_stock),
        "total_consumed": float(m.total_consumed),
        "low_stock_threshold": float(m.low_stock_threshold),
        "is_low_stock": float(m.current_stock) <= float(m.low_stock_threshold),
    } for m in materials]


@router.get("/orders-heatmap")
async def orders_heatmap(
    days: int = Query(90, ge=7, le=365),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("dashboard.view")),
):
    """Return order counts grouped by date and status for heatmap visualization."""
    now = datetime.now(timezone.utc)
    start = (now - relativedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)

    result = await db.execute(
        select(
            func.date(Order.order_date).label("date"),
            Order.status,
            func.count(Order.id).label("count"),
        )
        .where(Order.order_date >= start, Order.status != OrderStatus.ENQUIRY)
        .group_by(func.date(Order.order_date), Order.status)
        .order_by(func.date(Order.order_date))
    )

    rows = result.all()
    data: dict[str, dict[str, int]] = {}
    for row in rows:
        d = str(row.date)
        if d not in data:
            data[d] = {"draft": 0, "confirmed": 0, "completed": 0, "cancelled": 0}
        data[d][row.status] = row.count

    return [{"date": d, **counts} for d, counts in sorted(data.items())]


@router.get("/delivery-tracker")
async def delivery_tracker(db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("dashboard.view"))):
    """Return active orders grouped by delivery status: overdue, due_today, due_this_week, upcoming."""
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + __import__('datetime').timedelta(days=1)
    week_end = today_start + __import__('datetime').timedelta(days=7)

    active_statuses = [OrderStatus.DRAFT, OrderStatus.CONFIRMED]

    # All active orders with deliver_by_date set
    result = await db.execute(
        select(Order).where(
            Order.status.in_(active_statuses),
            Order.deliver_by_date.isnot(None),
        ).order_by(Order.deliver_by_date)
    )
    orders = result.scalars().all()

    # Fetch customer names
    customer_ids = {o.customer_id for o in orders if o.customer_id}
    customer_map = {}
    if customer_ids:
        cust_result = await db.execute(select(Customer).where(Customer.id.in_(customer_ids)))
        for c in cust_result.scalars().all():
            customer_map[c.id] = c.name

    overdue = []
    due_today = []
    due_this_week = []
    upcoming = []

    for o in orders:
        # deliver_by_date may be naive — compare as naive
        dbd = o.deliver_by_date
        if dbd.tzinfo:
            dbd = dbd.replace(tzinfo=None)

        now_naive = now.replace(tzinfo=None)
        today_start_naive = today_start.replace(tzinfo=None)
        today_end_naive = today_end.replace(tzinfo=None)
        week_end_naive = week_end.replace(tzinfo=None)

        item = {
            "id": o.id,
            "order_number": o.order_number,
            "customer_name": customer_map.get(o.customer_id, "—"),
            "po_number": o.po_number,
            "deliver_by_date": o.deliver_by_date.isoformat() if o.deliver_by_date else None,
            "status": o.status,
            "total": float(o.total) if permissions.has(user, "financials.view") else None,
            "days_remaining": (dbd - now_naive).days,
        }

        if dbd < today_start_naive:
            overdue.append(item)
        elif dbd < today_end_naive:
            due_today.append(item)
        elif dbd < week_end_naive:
            due_this_week.append(item)
        else:
            upcoming.append(item)

    return {
        "overdue": overdue,
        "due_today": due_today,
        "due_this_week": due_this_week,
        "upcoming": upcoming,
        "summary": {
            "overdue_count": len(overdue),
            "due_today_count": len(due_today),
            "due_this_week_count": len(due_this_week),
            "upcoming_count": len(upcoming),
        },
    }
