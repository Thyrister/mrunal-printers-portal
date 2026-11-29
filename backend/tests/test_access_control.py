"""Editable role permissions: defaults, enforcement, money hiding and the admin screen."""
import pytest

from app.domain import access
from tests.factories import confirmed_sale, customer, job, material, ok, purchase_order, sale_payload


async def _grant(admin, role: str, *keys: str):
    return ok(await admin.put(f"/access/{role}", json={"permissions": list(keys)}))


def test_effective_permissions_follow_defaults_overrides_and_dependencies():
    assert access.effective("admin", {}) == access.KEYS
    assert access.effective("operator", {}) == frozenset()
    manager = access.effective("manager", {})
    assert "orders.manage" in manager and "financials.view" not in manager and "dashboard.view" not in manager
    # A dependency is pulled in, and revoking the prerequisite drops what needed it.
    assert "financials.view" in access.effective("operator", {"billing.view": True})
    assert "orders.manage" not in access.effective("manager", {"orders.view": False})
    assert access.normalise({"made.up", "billing.manage"}) == {"billing.manage", "billing.view", "financials.view"}


async def test_me_lists_permissions(admin, manager, operator):
    assert set(ok(await admin.get("/auth/me"))["permissions"]) == access.KEYS
    assert "dashboard.view" not in ok(await manager.get("/auth/me"))["permissions"]
    assert ok(await operator.get("/auth/me"))["permissions"] == []


async def test_manager_works_the_shop_floor_but_sees_no_money(admin, manager):
    order = await confirmed_sale(admin)
    ok(await manager.get("/customers"))
    ok(await manager.get("/suppliers"))
    ok(await manager.get("/inventory"))
    ok(await manager.get("/jobs"))

    seen = ok(await manager.get(f"/orders/{order['id']}"))
    assert seen["order_number"] == order["order_number"]
    assert all(seen[k] is None for k in ("rate", "subtotal", "tax_amount", "total", "amount_paid", "balance_due"))
    assert all(i["unit_price"] is None and i["line_total"] is None for i in seen["items"])
    listed = ok(await manager.get("/orders"))["items"][0]
    assert listed["total"] is None and ok(await admin.get(f"/orders/{order['id']}"))["total"] > 0

    for path in ("/dashboard/summary", "/dashboard/sales-by-month", "/billing/invoices", "/cost-calculator/rates", "/activity-logs"):
        ok(await manager.get(path), 403)
    ok(await manager.post(f"/orders/{order['id']}/cancel"), 403)
    ok(await manager.delete(f"/customers/{order['customer_id']}"), 403)


async def test_manager_edits_orders_without_touching_prices(admin, manager):
    mat = await material(admin, stock=500)
    cust = await customer(admin)
    created = ok(await manager.post("/orders", json=sale_payload(
        cust["id"], rate=99, tax_rate=18, billing_options=["with_gst"],
        items=[{"material_id": mat["id"], "quantity": 5, "unit_price": 40}])), 201)
    assert created["status"] == "draft"
    full = ok(await admin.get(f"/orders/{created['id']}"))
    assert full["rate"] is None and full["billing_options"] == [] and full["items"][0]["unit_price"] == 0

    # An admin prices it; the manager's later edit keeps those prices.
    ok(await admin.put(f"/orders/{created['id']}", json={
        "rate": 3, "tax_rate": 12, "billing_options": ["with_gst"],
        "items": [{"material_id": mat["id"], "quantity": 5, "unit_price": 40}]}))
    ok(await manager.put(f"/orders/{created['id']}", json={
        "qty": 2000, "rate": 1, "tax_rate": 0, "billing_options": ["without_gst"],
        "items": [{"material_id": mat["id"], "quantity": 8, "unit_price": 1}]}))
    after = ok(await admin.get(f"/orders/{created['id']}"))
    assert (after["qty"], after["rate"], after["tax_rate"], after["billing_options"]) == (2000, 3, 12, ["with_gst"])
    assert (after["items"][0]["quantity"], after["items"][0]["unit_price"]) == (8, 40)


async def test_granting_financials_shows_money_and_allows_pricing(admin, manager):
    order = await confirmed_sale(admin)
    await _grant(admin, "manager", "orders.manage", "financials.manage", "dashboard.view")
    assert ok(await manager.get(f"/orders/{order['id']}"))["total"] == order["total"]
    assert ok(await manager.get("/dashboard/summary"))["month_sales"] is not None
    ok(await manager.get("/dashboard/sales-by-month"))
    ok(await manager.get("/billing/invoices"), 403)


async def test_dashboard_without_financials_hides_the_figures(admin, manager):
    await _grant(admin, "manager", "dashboard.view")
    summary = ok(await manager.get("/dashboard/summary"))
    assert summary["month_sales"] is None and summary["total_stock_value"] is None
    assert "total_customers" in summary
    ok(await manager.get("/dashboard/sales-by-month"), 403)


async def test_inventory_costs_are_financial(admin, manager):
    mat = await material(admin)
    ok(await manager.post(f"/inventory/{mat['id']}/purchase", json={
        "purchase_date": "2026-11-20T00:00:00Z", "quantity": 10, "unit_cost": 7.5}), 201)
    seen = ok(await manager.get(f"/inventory/{mat['id']}"))
    assert seen["current_stock"] == 10 and seen["purchases"][0]["unit_cost"] is None
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["purchases"][0]["unit_cost"] == 0


async def test_purchase_orders_visible_to_manager_without_amounts(admin, manager):
    po, _ = await purchase_order(admin, qty=10, unit_price=20)
    seen = ok(await manager.get(f"/orders/{po['id']}"))
    assert seen["total"] is None and seen["items"][0]["quantity"] == 10
    ok(await manager.post(f"/orders/{po['id']}/payments", json={"amount": 1, "paid_on": "2026-11-25"}), 403)


async def test_revoking_job_rights_limits_a_manager_to_assigned_stages(admin, manager):
    await job(admin)
    await _grant(admin, "manager", "orders.view")
    assert ok(await manager.get("/jobs"))["total"] == 0
    ok(await manager.post("/jobs", json={}), 403)
    assert ok(await manager.get("/jobs/stages"))["restricted"] is True


async def test_operator_can_be_given_the_whole_job_list(admin, operator):
    await job(admin)
    # all stages assigned, so the job at printing is visible either way
    assert ok(await operator.get("/jobs"))["total"] == 1
    await _grant(admin, "operator", "jobs.view_all", "orders.view")
    ok(await operator.get("/orders"))
    ok(await operator.get("/customers"), 403)


async def test_operator_reads_only_the_order_behind_a_job_card_they_can_open(admin, stage_operator):
    j = await job(admin)
    order = {"id": j["id"]}
    printer = await stage_operator("printing")
    seen = ok(await printer.get(f"/orders/{order['id']}"))
    assert seen["total"] is None
    ok(await printer.get("/orders"), 403)
    other = await stage_operator("packing")
    ok(await other.get(f"/orders/{order['id']}"), 403)
    ok(await other.get(f"/orders/{order['id']}/attachments"), 403)
    assert ok(await printer.get(f"/orders/{order['id']}/attachments")) == []


async def test_admin_edits_permissions_and_it_is_audited(admin, manager):
    snapshot = ok(await admin.get("/access"))
    assert [r["role"] for r in snapshot["roles"]] == ["admin", "manager", "operator"]
    assert len(snapshot["permissions"]) == len(access.PERMISSIONS)
    assert snapshot["roles"][0]["editable"] is False and snapshot["roles"][1]["editable"] is True

    updated = await _grant(admin, "manager", "dashboard.view", "billing.manage")
    granted = next(r for r in updated["roles"] if r["role"] == "manager")["granted"]
    assert set(granted) == {"dashboard.view", "billing.manage", "billing.view", "financials.view"}
    logs = ok(await admin.get("/activity-logs", params={"entity_type": "role_permissions"}))
    assert logs["total"] >= 1

    reset = ok(await admin.post("/access/manager/reset"))
    assert set(next(r for r in reset["roles"] if r["role"] == "manager")["granted"]) == access.DEFAULTS["manager"] | {"customers.view", "orders.view", "suppliers.view", "jobs.view_all", "inventory.view"}


@pytest.mark.parametrize("role,status", [("admin", 400), ("super_admin", 400), ("nobody", 404)])
async def test_admin_permissions_are_fixed(admin, role, status):
    ok(await admin.put(f"/access/{role}", json={"permissions": []}), status)


async def test_only_admins_reach_the_access_screen(admin, manager, operator):
    for client in (manager, operator):
        ok(await client.get("/access"), 403)
        ok(await client.put("/access/operator", json={"permissions": list(access.KEYS)}), 403)
    ok(await admin.put("/access/manager", json={"permissions": ["not.real"]}), 422)
