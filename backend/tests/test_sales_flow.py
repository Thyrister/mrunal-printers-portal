"""Sales order -> job card -> production -> billing, end to end."""
from tests.factories import confirmed_sale, customer, job, material, ok, sale_payload


async def test_sales_order_create_and_confirm(admin):
    cust = await customer(admin)
    order = ok(await admin.post("/orders", json=sale_payload(cust["id"])), 201)
    assert order["status"] == "draft"
    assert order["sheet_quantity"] == 500
    assert order["total"] == 2500.0
    confirmed = ok(await admin.post(f"/orders/{order['id']}/confirm"))
    assert confirmed["status"] == "confirmed"
    again = await admin.post(f"/orders/{order['id']}/confirm")
    assert again.status_code == 400


async def test_order_numbers_are_unique_and_increasing(admin):
    cust = await customer(admin)
    numbers = [ok(await admin.post("/orders", json=sale_payload(cust["id"])), 201)["order_number"] for _ in range(3)]
    assert len(set(numbers)) == 3
    assert numbers == sorted(numbers)


async def test_job_card_only_for_confirmed_order(admin):
    cust = await customer(admin)
    draft = ok(await admin.post("/orders", json=sale_payload(cust["id"])), 201)
    resp = await admin.post("/jobs", json={"order_id": draft["id"], "date": "2026-11-24T00:00:00Z"})
    assert resp.status_code == 400


async def test_production_chain_carries_net_qty(admin):
    j = await job(admin)
    assert j["sheet_quantity"] == 500
    assert j["printing_net_qty"] == 500
    assert j["lamination_qty"] == 500

    j = ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))
    j = ok(await admin.put(f"/jobs/{j['id']}", json={"printing_wastage": 20}))
    assert j["printing_net_qty"] == 480
    assert j["lamination_qty"] == 480

    j = ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "completed"}))
    assert j["lamination_status"] == "in_progress"
    j = ok(await admin.put(f"/jobs/{j['id']}", json={"lamination_wastage": 10}))
    assert j["lamination_net_qty"] == 470
    assert j["final_qty"] == 470
    assert j["ready_qty"] == 940


async def test_wastage_allowance_absorbs_wastage_first(admin):
    j = await job(admin, wastage_allowance=50)
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))
    j = ok(await admin.put(f"/jobs/{j['id']}", json={"printing_wastage": 20}))
    assert j["printing_net_qty"] == 500
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "completed"}))
    j = ok(await admin.put(f"/jobs/{j['id']}", json={"lamination_wastage": 40}))
    assert j["lamination_net_qty"] == 490


async def test_stage_cannot_start_before_previous_completes(admin):
    j = await job(admin)
    resp = await admin.put(f"/jobs/{j['id']}", json={"lamination_status": "in_progress"})
    assert resp.status_code == 400


async def test_operator_cannot_edit_information_fields(admin, operator):
    j = await job(admin)
    resp = await operator.put(f"/jobs/{j['id']}", json={"job_name": "Changed"})
    assert resp.status_code == 403
    ok(await operator.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))


async def test_job_materials_deduct_and_return_stock(admin):
    mat = await material(admin, stock=100)
    j = await job(admin, materials=[{"material_id": mat["id"], "quantity_assigned": 30}])
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 70
    ok(await admin.put(f"/jobs/{j['id']}", json={"materials": [{"material_id": mat["id"], "quantity_assigned": 50}]}))
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 50
    ok(await admin.post(f"/jobs/{j['id']}/status", json={"status": "cancelled"}))
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 100


async def test_cancel_sale_returns_job_materials(admin):
    mat = await material(admin, stock=100)
    j = await job(admin, materials=[{"material_id": mat["id"], "quantity_assigned": 40}])
    ok(await admin.post(f"/orders/{j['order_id']}/cancel"))
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 100


async def test_invoice_pdf_renders(admin):
    order = await confirmed_sale(admin)
    resp = await admin.get(f"/orders/{order['id']}/invoice")
    assert resp.status_code == 200
    assert resp.content[:4] == b"%PDF"


async def test_job_card_pdf_renders(admin):
    j = await job(admin)
    resp = await admin.get(f"/jobs/{j['id']}/pdf")
    assert resp.status_code == 200
    assert resp.content[:4] == b"%PDF"


async def test_updates_are_audited(admin):
    order = await confirmed_sale(admin)
    logs = ok(await admin.get("/activity-logs", params={"table_name": "orders"}))
    items = logs["items"] if isinstance(logs, dict) else logs
    assert any(l.get("record_id") == order["id"] for l in items)
