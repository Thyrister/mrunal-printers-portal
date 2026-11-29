import httpx

from app.main import app
from tests.factories import confirmed_sale, customer, ok, purchase_order, sale_payload


async def test_orders_need_their_party(admin):
    body = sale_payload(None)
    assert "customer" in ok(await admin.post("/orders", json=body), 400)["detail"]
    ok(await admin.post("/orders", json=sale_payload(999_999)), 404)


async def test_deleted_customer_keeps_its_orders(admin):
    order = await confirmed_sale(admin)
    cust_id = order["customer_id"]
    ok(await admin.delete(f"/customers/{cust_id}"), 204)

    ok(await admin.get(f"/customers/{cust_id}"), 404)
    assert all(c["id"] != cust_id for c in ok(await admin.get("/customers"))["items"])
    assert ok(await admin.get(f"/orders/{order['id']}"))["customer_id"] == cust_id
    ok(await admin.post("/orders", json=sale_payload(cust_id)), 404)


async def test_deleted_supplier_keeps_its_orders(admin):
    po, _ = await purchase_order(admin)
    ok(await admin.delete(f"/suppliers/{po['supplier_id']}"), 204)
    ok(await admin.get(f"/suppliers/{po['supplier_id']}"), 404)
    assert ok(await admin.get(f"/orders/{po['id']}"))["supplier_id"] == po["supplier_id"]


async def test_deactivated_user_is_locked_out_and_can_be_reactivated(admin):
    user = ok(await admin.post("/auth/users", json={
        "email": "clerk@test.local", "password": "Password@123", "full_name": "Clerk", "role": "manager",
    }))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test/api") as anon:
        login = {"email": "clerk@test.local", "password": "Password@123"}
        token = ok(await anon.post("/auth/login", json=login))["access_token"]
        await customer(admin)

        ok(await admin.delete(f"/auth/users/{user['id']}"))
        ok(await anon.get("/auth/me", headers={"Authorization": f"Bearer {token}"}), 401)
        assert (await anon.post("/auth/login", json=login)).status_code in (401, 403)
        assert "deactivated" in ok(await admin.post("/auth/users", json={**login, "full_name": "X", "role": "manager"}), 400)["detail"]

        assert ok(await admin.post(f"/auth/users/{user['id']}/activate"))["is_active"] is True
        ok(await anon.post("/auth/login", json=login))
