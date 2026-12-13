import httpx
import pytest

from app.config import Settings
from app.main import app
from tests.factories import customer, ok, sale_payload

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _anon() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def _order_with_attachment(admin) -> tuple[int, dict]:
    cust = await customer(admin)
    order = ok(await admin.post("/orders", json=sale_payload(cust["id"])), 201)
    att = ok(await admin.post(
        f"/orders/{order['id']}/attachments",
        files={"file": ("artwork.pdf", PDF, "application/pdf")},
    ), 201)
    return order["id"], att


async def test_attachments_need_login_and_are_not_served_statically(admin):
    order_id, att = await _order_with_attachment(admin)

    r = await admin.get(f"/orders/{order_id}/attachments/{att['id']}/download")
    assert r.status_code == 200 and r.content == PDF

    async with _anon() as anon:
        assert (await anon.get(f"/api/orders/{order_id}/attachments/{att['id']}/download")).status_code in (401, 403)
        assert (await anon.get(f"/uploads/orders/{order_id}/{att['filename']}")).status_code == 404


async def test_deleting_an_attachment_removes_the_file(admin):
    order_id, att = await _order_with_attachment(admin)
    assert (await admin.delete(f"/orders/{order_id}/attachments/{att['id']}")).status_code == 204
    assert (await admin.get(f"/orders/{order_id}/attachments")).json() == []


async def test_refresh_token_is_read_from_the_body():
    async with _anon() as anon:
        from app.services.auth import create_refresh_token
        from tests.conftest import _make_user

        user = await _make_user("refresh@test.local", "manager")
        token = create_refresh_token(user.id)
        r = await anon.post("/api/auth/refresh", json={"refresh_token": token})
        assert r.status_code == 200 and r.json()["access_token"]
        assert (await anon.post(f"/api/auth/refresh?refresh_token={token}")).status_code == 422


async def test_responses_carry_a_request_id(admin):
    r = await admin.get("/customers", headers={"X-Request-ID": "trace-123"})
    assert r.headers["X-Request-ID"] == "trace-123"
    assert (await admin.get("/customers")).headers["X-Request-ID"]


def test_production_requires_a_secret_key(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "")
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(_env_file=None)


async def test_overdue_check_notifies_each_admin_once(admin):
    from datetime import datetime, timedelta, timezone

    from app.services.notifier import check_overdue_orders

    cust = await customer(admin)
    past = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    ok(await admin.post("/orders", json={**sale_payload(cust["id"]), "deliver_by_date": past}), 201)

    assert await check_overdue_orders() == 1
    await check_overdue_orders()
    notes = [n for n in (await admin.get("/notifications")).json() if n["title"] == "Order Overdue"]
    assert len(notes) == 1
