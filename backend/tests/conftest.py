"""Integration test fixtures.

Tests run against a real PostgreSQL database named in TEST_DATABASE_URL
(default: mrunal_test on localhost, migrated with `alembic upgrade head`).
Every table is truncated before each test.
"""
import inspect
import os
import tempfile
from collections.abc import AsyncIterator, Callable

import pytest
from sqlalchemy.engine import make_url


def _test_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        from dotenv import dotenv_values

        base = dotenv_values(os.path.join(os.path.dirname(__file__), "..", ".env")).get("DATABASE_URL")
        if not base:
            raise RuntimeError("Set TEST_DATABASE_URL to a throwaway database")
        url = make_url(base).set(database="mrunal_test").render_as_string(hide_password=False)
    if not make_url(url).database.endswith("_test"):
        raise RuntimeError("Refusing to run tests against a database whose name does not end in _test")
    return url


os.environ["DATABASE_URL"] = _test_database_url()
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only-0123456789abcdef")
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="mrunal-test-uploads-")

import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.database import async_session, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.auth import create_access_token, hash_password  # noqa: E402


def pytest_collection_modifyitems(items):
    marker = pytest.mark.asyncio(loop_scope="session")
    for item in items:
        if inspect.iscoroutinefunction(getattr(item, "function", None)):
            item.add_marker(marker, append=False)


@pytest.fixture(scope="session", autouse=True)
async def _dispose_engine() -> AsyncIterator[None]:
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean_db() -> None:
    async with engine.begin() as conn:
        tables = (
            await conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename <> 'alembic_version'"
                )
            )
        ).scalars().all()
        await conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))


async def _make_user(email: str, role: str, stages: list[str] | None = None) -> User:
    async with async_session() as db:
        user = User(email=email, hashed_password=hash_password("Password@123"), full_name=email.split("@")[0],
                    role=role, production_stages=stages or [])
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


def _client(user: User) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test/api",
        headers={"Authorization": f"Bearer {create_access_token(user.id)}"},
    )


@pytest.fixture
async def admin() -> AsyncIterator[httpx.AsyncClient]:
    async with _client(await _make_user("admin@test.local", "admin")) as c:
        yield c


@pytest.fixture
async def manager() -> AsyncIterator[httpx.AsyncClient]:
    async with _client(await _make_user("manager@test.local", "manager")) as c:
        yield c


ALL_STAGES = ["printing", "uv", "lamination", "aqua", "punching", "pasting",
              "coating", "final_cutting", "packing", "transport"]


@pytest.fixture
async def operator() -> AsyncIterator[httpx.AsyncClient]:
    """An operator assigned every production stage."""
    async with _client(await _make_user("operator@test.local", "operator", ALL_STAGES)) as c:
        yield c


@pytest.fixture
async def stage_operator() -> AsyncIterator[Callable[..., httpx.AsyncClient]]:
    """Make an operator limited to the given stages: ``await make("printing", "uv")``."""
    clients: list[httpx.AsyncClient] = []

    async def make(*stages: str, name: str = "stage") -> httpx.AsyncClient:
        client = _client(await _make_user(f"{name}-{len(clients)}@test.local", "operator", list(stages)))
        clients.append(client)
        return client

    yield make
    for c in clients:
        await c.aclose()
