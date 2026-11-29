from sqlalchemy import func, select

from app.database import async_session
from app.models.inventory import InventoryItem, StockMovement
from tests.factories import ORDER_DATE, job, material, ok, purchase_order


async def _ledger_matches_stock() -> None:
    async with async_session() as db:
        sums = dict((await db.execute(
            select(StockMovement.material_id, func.sum(StockMovement.quantity)).group_by(StockMovement.material_id)
        )).all())
        for item_id, stock in (await db.execute(select(InventoryItem.id, InventoryItem.current_stock))).all():
            assert (sums.get(item_id) or 0) == stock, f"item {item_id}: ledger {sums.get(item_id)} != stock {stock}"


async def _kinds(admin, material_id: int) -> list[tuple[str, float, float]]:
    page = ok(await admin.get(f"/inventory/{material_id}/movements"))
    return [(m["kind"], m["quantity"], m["balance_after"]) for m in reversed(page["items"])]


async def test_every_stock_change_is_recorded_with_its_balance(admin):
    mat = await material(admin, stock=100)
    ok(await admin.post(f"/inventory/{mat['id']}/purchase",
                        json={"purchase_date": ORDER_DATE, "quantity": 50, "unit_cost": 2}), 201)
    ok(await admin.post(f"/inventory/{mat['id']}/adjust",
                        json={"adjustment_type": "-", "quantity": 30, "reason": "Damaged"}))

    card = await job(admin, materials=[{"material_id": mat["id"], "quantity_assigned": 20}])
    ok(await admin.put(f"/jobs/{card['id']}", json={"materials": [{"material_id": mat["id"], "quantity_assigned": 5}]}))
    ok(await admin.post(f"/orders/{card['order_id']}/cancel"))

    assert await _kinds(admin, mat["id"]) == [
        ("opening", 100, 100),
        ("purchase", 50, 150),
        ("adjustment", -30, 120),
        ("job_issue", -20, 100),
        ("job_return", 20, 120),
        ("job_issue", -5, 115),
        ("job_return", 5, 120),
    ]
    await _ledger_matches_stock()


async def test_purchase_order_receipt_and_reversal_are_recorded(admin):
    po, mat = await purchase_order(admin, qty=40)
    ok(await admin.post(f"/orders/{po['id']}/confirm"))
    ok(await admin.post(f"/orders/{po['id']}/receive"))
    ok(await admin.post(f"/orders/{po['id']}/cancel"))

    movements = ok(await admin.get(f"/inventory/{mat['id']}/movements"))["items"]
    assert [(m["kind"], m["quantity"], m["order_number"]) for m in reversed(movements)] == [
        ("po_receipt", 40, po["order_number"]),
        ("po_reversal", -40, po["order_number"]),
    ]
    await _ledger_matches_stock()


async def test_a_refused_movement_leaves_no_ledger_row(admin):
    mat = await material(admin, stock=5)
    r = await admin.post(f"/inventory/{mat['id']}/adjust",
                         json={"adjustment_type": "-", "quantity": 10, "reason": "Count"})
    assert r.status_code == 409
    assert await _kinds(admin, mat["id"]) == [("opening", 5, 5)]
