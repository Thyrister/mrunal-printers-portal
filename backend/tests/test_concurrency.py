"""Several users acting on the same record at the same moment."""
import asyncio

from tests.factories import customer, job, material, ok, purchase_order, sale_payload


async def test_parallel_order_creation_gets_unique_numbers(admin):
    cust = await customer(admin)
    resps = await asyncio.gather(*(admin.post("/orders", json=sale_payload(cust["id"])) for _ in range(8)))
    assert [r.status_code for r in resps] == [201] * 8
    numbers = [r.json()["order_number"] for r in resps]
    assert len(set(numbers)) == 8


async def test_parallel_job_creation_gets_unique_job_numbers(admin):
    cust = await customer(admin)
    order_ids = []
    for _ in range(5):
        o = ok(await admin.post("/orders", json=sale_payload(cust["id"])), 201)
        ok(await admin.post(f"/orders/{o['id']}/confirm"))
        order_ids.append(o["id"])
    resps = await asyncio.gather(
        *(admin.post("/jobs", json={"order_id": oid, "date": "2026-11-24T00:00:00Z"}) for oid in order_ids)
    )
    assert [r.status_code for r in resps] == [201] * 5
    assert len({r.json()["job_number"] for r in resps}) == 5


async def test_parallel_receive_adds_stock_once(admin):
    po, mat = await purchase_order(admin, qty=100)
    ok(await admin.post(f"/orders/{po['id']}/confirm"))
    resps = await asyncio.gather(*(admin.post(f"/orders/{po['id']}/receive") for _ in range(5)))
    assert sorted(r.status_code for r in resps) == [200, 400, 400, 400, 400]
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 100


async def test_parallel_payments_cannot_overpay(admin):
    po, _ = await purchase_order(admin, qty=10, unit_price=100)
    ok(await admin.post(f"/orders/{po['id']}/confirm"))
    ok(await admin.post(f"/orders/{po['id']}/receive"))
    resps = await asyncio.gather(
        *(admin.post(f"/orders/{po['id']}/payments", json={"amount": 600, "paid_on": "2026-11-25"}) for _ in range(3))
    )
    assert sorted(r.status_code for r in resps) == [201, 400, 400]
    assert ok(await admin.get(f"/orders/{po['id']}"))["amount_paid"] == 600


async def test_parallel_stock_adjustments_are_not_lost(admin):
    mat = await material(admin, stock=0)
    resps = await asyncio.gather(
        *(
            admin.post(f"/inventory/{mat['id']}/adjust", json={"adjustment_type": "+", "quantity": 1, "reason": "count"})
            for _ in range(10)
        )
    )
    assert all(r.status_code == 200 for r in resps)
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 10


async def test_stock_cannot_go_negative(admin):
    mat = await material(admin, stock=5)
    resp = await admin.post(f"/inventory/{mat['id']}/adjust", json={"adjustment_type": "-", "quantity": 6, "reason": "x"})
    assert resp.status_code == 409
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 5


async def test_job_cannot_allocate_more_than_stock(admin):
    mat = await material(admin, stock=10)
    cust = await customer(admin)
    o = ok(await admin.post("/orders", json=sale_payload(cust["id"])), 201)
    ok(await admin.post(f"/orders/{o['id']}/confirm"))
    resp = await admin.post(
        "/jobs",
        json={"order_id": o["id"], "date": "2026-11-24T00:00:00Z", "materials": [{"material_id": mat["id"], "quantity_assigned": 11}]},
    )
    assert resp.status_code == 409
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 10
    assert ok(await admin.get(f"/orders/{o['id']}"))["print_job_id"] is None


async def test_parallel_allocations_never_overdraw_stock(admin):
    mat = await material(admin, stock=10)
    cust = await customer(admin)
    order_ids = []
    for _ in range(4):
        o = ok(await admin.post("/orders", json=sale_payload(cust["id"])), 201)
        ok(await admin.post(f"/orders/{o['id']}/confirm"))
        order_ids.append(o["id"])
    resps = await asyncio.gather(
        *(
            admin.post(
                "/jobs",
                json={"order_id": oid, "date": "2026-11-24T00:00:00Z", "materials": [{"material_id": mat["id"], "quantity_assigned": 4}]},
            )
            for oid in order_ids
        )
    )
    assert sorted(r.status_code for r in resps) == [201, 201, 409, 409]
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 2


async def test_stale_full_form_save_keeps_other_users_change(admin, operator):
    """User A and user B open the same job. A saves a wastage change; B then
    saves the whole form (with the old wastage) after editing only an ink
    field. A's change must survive."""
    j = await job(admin)
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))
    snapshot = ok(await admin.get(f"/jobs/{j['id']}"))

    ok(await operator.put(f"/jobs/{j['id']}", json={"printing_wastage": 20, "base": {"printing_wastage": snapshot["printing_wastage"]}}))

    stale = {k: snapshot[k] for k in ("printing_wastage", "ink_c", "wastage_allowance")}
    resp = await admin.put(f"/jobs/{j['id']}", json={**stale, "ink_c": "Cyan 2kg", "base": stale})
    final = ok(resp)
    assert final["printing_wastage"] == 20
    assert final["ink_c"] == "Cyan 2kg"
    assert final["printing_net_qty"] == 480


async def test_conflicting_edit_of_same_field_is_rejected(admin, operator):
    j = await job(admin)
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))
    snapshot = ok(await admin.get(f"/jobs/{j['id']}"))
    base = {"printing_wastage": snapshot["printing_wastage"]}

    ok(await operator.put(f"/jobs/{j['id']}", json={"printing_wastage": 20, "base": base}))
    resp = await admin.put(f"/jobs/{j['id']}", json={"printing_wastage": 30, "base": base})
    assert resp.status_code == 409
    body = resp.json()
    assert body["conflicts"][0]["field"] == "printing_wastage"
    assert body["conflicts"][0]["current"] == 20
    assert ok(await admin.get(f"/jobs/{j['id']}"))["printing_wastage"] == 20


async def test_parallel_section_completion_happens_once(admin, operator):
    j = await job(admin)
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress", "printing_wastage": 0}))
    base = {"printing_status": "in_progress"}
    resps = await asyncio.gather(
        admin.put(f"/jobs/{j['id']}", json={"printing_status": "completed", "base": base}),
        operator.put(f"/jobs/{j['id']}", json={"printing_status": "completed", "base": base}),
    )
    codes = sorted(r.status_code for r in resps)
    assert codes in ([200, 200], [200, 409])
    logs = ok(await admin.get(f"/jobs/{j['id']}/update-logs", params={"section": "printing"}))
    completions = [l for l in logs if l["changes"].get("printing_status", {}).get("new") == "completed"]
    assert len(completions) == 1


async def test_stale_order_save_keeps_other_users_change(admin, manager):
    cust = await customer(admin)
    order = ok(await admin.post("/orders", json=sale_payload(cust["id"])), 201)
    snapshot = ok(await admin.get(f"/orders/{order['id']}"))
    ok(await manager.put(f"/orders/{order['id']}", json={"qty": 2000, "base": {"qty": snapshot["qty"]}}))

    stale = {k: snapshot[k] for k in ("qty", "job_name", "rate")}
    final = ok(await admin.put(f"/orders/{order['id']}", json={**stale, "job_name": "Renamed", "base": stale}))
    assert final["qty"] == 2000
    assert final["job_name"] == "Renamed"
    assert final["total"] == 5000.0
