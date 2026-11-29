import logging
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
import os

from app.config import settings
from app.core.errors import DomainError
from app.database import engine, async_session, Base
from app.models.user import User, UserRole
from app.models.inventory import InventoryItem
from app.services.auth import hash_password

# Import all routers
from app.api.auth import router as auth_router, limiter as auth_limiter
from app.api.customers import router as customers_router
from app.api.suppliers import router as suppliers_router
from app.api.orders import router as orders_router
from app.api.jobs import router as jobs_router
from app.api.inventory import router as inventory_router, legacy_router as legacy_materials_router
from app.api.dashboard import router as dashboard_router
from app.api.settings_api import router as settings_router
from app.api.notifications import router as notifications_router
from app.api.billing import router as billing_router
from app.api.attachments import router as attachments_router
from app.api.activity_logs import router as activity_logs_router
from app.api.cost_calculator import router as cost_calculator_router
from app.api.public import router as public_router
from app.api.google_forms import router as google_forms_router

# Structured logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%S',
)
logger = logging.getLogger(__name__)


# Request size limit middleware. Set above the 10 MB per-file attachment limit so
# a full-size file still fits once multipart headers are added.
MAX_REQUEST_BODY = 12 * 1024 * 1024

class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_REQUEST_BODY:
            return JSONResponse(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                content={"detail": "Request body too large"},
            )
        return await call_next(request)


# Security headers middleware
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response


async def seed_admin():
    """Create default admin user if it doesn't exist."""
    async with async_session() as db:
        result = await db.execute(select(User).where(User.email == settings.FIRST_ADMIN_EMAIL))
        admin = result.scalar_one_or_none()
        if not admin:
            admin = User(
                email=settings.FIRST_ADMIN_EMAIL,
                hashed_password=hash_password(settings.FIRST_ADMIN_PASSWORD),
                full_name="Admin",
                role=UserRole.ADMIN,
            )
            db.add(admin)
            await db.commit()
            logger.info(f"Default admin user created: {settings.FIRST_ADMIN_EMAIL}")


async def seed_materials():
    """Seed default consumable materials from Mrunal Printers configuration."""
    materials_data = [
        {"name": "CTP Plate 770mm", "unit": "Pcs", "consumption_rate": 1, "low_stock_threshold": 10},
        {"name": "CTP Plate 800mm", "unit": "Pcs", "consumption_rate": 1, "low_stock_threshold": 10},
        {"name": "Duplex", "unit": "Sheets", "consumption_rate": 1, "low_stock_threshold": 500},
        {"name": "Film", "unit": "Kg", "consumption_rate": 190, "low_stock_threshold": 2},
        {"name": "Gum", "unit": "Kg", "consumption_rate": 350, "low_stock_threshold": 1},
        {"name": "Chemical", "unit": "Litre", "consumption_rate": 625, "low_stock_threshold": 1},
        {"name": "Thinner", "unit": "Kg", "consumption_rate": 215, "low_stock_threshold": 1},
    ]
    async with async_session() as db:
        for mat in materials_data:
            result = await db.execute(select(InventoryItem).where(InventoryItem.name == mat["name"]))
            if not result.scalar_one_or_none():
                db.add(InventoryItem(**mat, current_stock=0, total_consumed=0))
        await db.commit()
        logger.info("Default consumable materials seeded")


async def check_overdue_orders():
    """Create notifications for overdue orders (deliver_by_date passed, still active)."""
    from datetime import datetime, timezone
    from app.models.order import Order, OrderStatus
    from app.models.notification import Notification

    now = datetime.now(timezone.utc)
    async with async_session() as db:
        result = await db.execute(
            select(Order).where(
                Order.deliver_by_date < now,
                Order.status.in_([OrderStatus.DRAFT, OrderStatus.CONFIRMED]),
            )
        )
        overdue_orders = result.scalars().all()

        if not overdue_orders:
            return

        # Get all admin/super_admin user IDs
        admin_result = await db.execute(
            select(User).where(User.role.in_(["admin", "super_admin"]), User.is_active == True)
        )
        admins = admin_result.scalars().all()

        for order in overdue_orders:
            days_overdue = (now.replace(tzinfo=None) - (order.deliver_by_date.replace(tzinfo=None) if order.deliver_by_date.tzinfo else order.deliver_by_date)).days
            for admin in admins:
                # Check if notification already exists today for this order
                existing = await db.execute(
                    select(Notification).where(
                        Notification.user_id == admin.id,
                        Notification.title == "Order Overdue",
                        Notification.link == f"/orders/{order.id}/edit",
                        Notification.is_read == False,
                    )
                )
                if not existing.scalar_one_or_none():
                    db.add(Notification(
                        user_id=admin.id,
                        title="Order Overdue",
                        message=f"Order #{order.order_number} is {days_overdue} day(s) overdue for delivery.",
                        type="error",
                        link=f"/orders/{order.id}/edit",
                    ))
        await db.commit()
        logger.info(f"Checked overdue orders: {len(overdue_orders)} overdue")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Mrunal Printers Portal...")
    await seed_admin()
    await seed_materials()
    await check_overdue_orders()
    yield
    logger.info("Shutting down...")


app = FastAPI(
    title="Mrunal Printers Portal",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if os.getenv("ENVIRONMENT", "development") != "production" else None,
    redoc_url=None,
)

@app.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, **exc.extra})


@app.exception_handler(StaleDataError)
async def stale_data_handler(request: Request, exc: StaleDataError):
    logger.info(f"Concurrent update rejected on {request.method} {request.url.path}")
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": "This record was changed by someone else. Reload and try again."},
    )


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    logger.warning(f"Integrity error on {request.method} {request.url.path}: {exc.orig}")
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": "This change conflicts with existing data and was not saved."},
    )


# Global exception handler — never leak stack traces
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception on {request.method} {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )

# Rate limiter state
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
app.state.limiter = auth_limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Middleware (order matters — last added = first executed)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestSizeLimitMiddleware)

# CORS — tightened methods and headers
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)

# Static files for uploads
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

# Register all API routers under /api
app.include_router(auth_router, prefix="/api")
app.include_router(customers_router, prefix="/api")
app.include_router(suppliers_router, prefix="/api")
app.include_router(orders_router, prefix="/api")
app.include_router(jobs_router, prefix="/api")
app.include_router(inventory_router, prefix="/api")
app.include_router(legacy_materials_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
app.include_router(settings_router, prefix="/api")
app.include_router(notifications_router, prefix="/api")
app.include_router(billing_router, prefix="/api")
app.include_router(attachments_router, prefix="/api")
app.include_router(activity_logs_router, prefix="/api")
app.include_router(cost_calculator_router, prefix="/api")
app.include_router(public_router, prefix="/api")
app.include_router(google_forms_router, prefix="/api")


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/health/db")
async def health_db():
    """Diagnostic endpoint to test DB connectivity."""
    from sqlalchemy import text
    try:
        async with async_session() as session:
            result = await session.execute(text("SELECT 1"))
            result.scalar()
        return {"status": "ok", "database": "connected"}
    except Exception as e:
        logger.error(f"DB health check failed: {e}", exc_info=True)
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "unreachable", "detail": str(e)},
        )
