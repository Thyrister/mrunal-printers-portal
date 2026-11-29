"""Purchase order -> place -> receive -> payments -> complete."""
from tests.factories import material, ok, purchase_order


async def test_receive_adds_stock_once(admin):
    po, mat = await purchase_order(admin, qty=100)
    ok(await admin.post(f"/orders/{po['id']}/confirm"))
    ok(await admin.post(f"/orders/{po['id']}/receive"))
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 100
    again = await admin.post(f"/orders/{po['id']}/receive")
    assert again.status_code == 400
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 100


async def test_partial_payments_then_complete(admin):
    po, _ = await purchase_order(admin, qty=10, unit_price=100)
    ok(await admin.post(f"/orders/{po['id']}/confirm"))
    ok(await admin.post(f"/orders/{po['id']}/receive"))
    assert (await admin.post(f"/orders/{po['id']}/complete")).status_code == 400

    o = ok(await admin.post(f"/orders/{po['id']}/payments", json={"amount": 400, "paid_on": "2026-11-25"}), 201)
    assert o["balance_due"] == 600
    over = await admin.post(f"/orders/{po['id']}/payments", json={"amount": 700, "paid_on": "2026-11-25"})
    assert over.status_code == 400
    o = ok(await admin.post(f"/orders/{po['id']}/payments", json={"amount": 600, "paid_on": "2026-11-26"}), 201)
    assert o["balance_due"] == 0
    assert ok(await admin.post(f"/orders/{po['id']}/complete"))["status"] == "completed"


async def test_supplier_must_supply_material(admin):
    po, _ = await purchase_order(admin)
    other = await material(admin, name="Gum", unit="Kg")
    resp = await admin.put(
        f"/orders/{po['id']}",
        json={"items": [{"material_id": other["id"], "quantity": 1, "unit_price": 1}]},
    )
    assert resp.status_code == 400


async def test_stock_adjustment(admin):
    mat = await material(admin, stock=10)
    ok(await admin.post(f"/inventory/{mat['id']}/adjust", json={"adjustment_type": "+", "quantity": 5, "reason": "count"}))
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 15


async def test_purchase_order_pdf_renders(admin):
    po, _ = await purchase_order(admin)
    resp = await admin.get(f"/orders/{po['id']}/purchase-order-pdf")
    assert resp.status_code == 200
    assert resp.content[:4] == b"%PDF"
