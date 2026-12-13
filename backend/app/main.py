import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.core.errors import DomainError
from app.core.logging import RequestContextMiddleware, setup_logging
from app.database import async_session
from app.services import notifier, startup

from app.api.access import router as access_router
from app.api.auth import router as auth_router, limiter as auth_limiter
from app.api.customers import router as customers_router
from app.api.suppliers import router as suppliers_router
from app.api.orders import router as orders_router
from app.api.jobs import router as jobs_router
from app.api.inventory import router as inventory_router
from app.api.dashboard import router as dashboard_router
from app.api.settings_api import router as settings_router
from app.api.notifications import router as notifications_router
from app.api.billing import router as billing_router
from app.api.attachments import router as attachments_router
from app.api.activity_logs import router as activity_logs_router
from app.api.cost_calculator import router as cost_calculator_router
from app.api.public import router as public_router
from app.api.google_forms import router as google_forms_router
from app.api.reports import router as reports_router
from app.api.day_end import router as day_end_router

setup_logging(settings.LOG_FORMAT, settings.LOG_LEVEL)
logger = logging.getLogger(__name__)

# Set above the 10 MB per-file attachment limit so a full-size file still fits
# once multipart headers are added.
MAX_REQUEST_BODY = 12 * 1024 * 1024


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > MAX_REQUEST_BODY:
            return JSONResponse(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                content={"detail": "Request body too large"},
            )
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Mrunal Printers Portal (%s)", settings.ENVIRONMENT)
    await startup.seed()
    notifications = asyncio.create_task(notifier.notifier_loop())
    yield
    notifications.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await notifications
    logger.info("Shutting down")


app = FastAPI(
    title="Mrunal Printers Portal",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)


@app.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, **exc.extra})


@app.exception_handler(StaleDataError)
async def stale_data_handler(request: Request, exc: StaleDataError):
    logger.info("Concurrent update rejected on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": "This record was changed by someone else. Reload and try again."},
    )


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    logger.warning("Integrity error on %s %s: %s", request.method, request.url.path, exc.orig)
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": "This change conflicts with existing data and was not saved."},
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )


app.state.limiter = auth_limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Last added runs first: request context wraps everything so all logs carry the id.
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)
app.add_middleware(RequestContextMiddleware)

for router in (
    auth_router, access_router, customers_router, suppliers_router, orders_router, jobs_router,
    inventory_router, dashboard_router, settings_router, notifications_router,
    billing_router, attachments_router, activity_logs_router, cost_calculator_router,
    public_router, google_forms_router, reports_router, day_end_router,
):
    app.include_router(router, prefix="/api")


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/health/db")
async def health_db():
    try:
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception:
        logger.exception("DB health check failed")
        return JSONResponse(status_code=503, content={"status": "error", "database": "unreachable"})
