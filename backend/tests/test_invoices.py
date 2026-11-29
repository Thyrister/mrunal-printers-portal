import asyncio

from sqlalchemy import select

from app.database import async_session
from app.domain.invoicing import LEGACY_CUTOFF_SETTING, financial_year
from app.models.invoice import InvoiceCounter
from app.models.settings import Setting
from tests.factories import confirmed_sale, customer, ok, sale_payload

GST_SALE = {"billing_options": ["with_gst"], "tax_rate": 18}


async def _issue(c, order_id: int, invoice_date: str | None = None, status: int = 201):
    body: dict = {}
    if invoice_date:
        draft = ok(await c.get(f"/billing/invoices/{order_id}/prefill"))
        draft["meta"]["invoice_date"] = invoice_date
        body["data"] = draft
    return ok(await c.post(f"/billing/invoices/{order_id}/issue", json=body), status)


async def _set_legacy_cutoff(order_number: int) -> None:
    async with async_session() as db:
        db.add(Setting(key=LEGACY_CUTOFF_SETTING, value={"order_number": order_number}))
        await db.commit()


def test_financial_year_runs_april_to_march():
    from datetime import date
    assert financial_year(date(2026, 4, 1)) == "2026-27"
    assert financial_year(date(2027, 3, 31)) == "2026-27"
    assert financial_year(date(2027, 4, 1)) == "2027-28"


async def test_numbers_run_per_financial_year_without_gaps(admin):
    orders = [await confirmed_sale(admin) for _ in range(4)]
    dates = ["15/11/2026", "20/11/2026", "31/03/2027", "01/04/2027"]
    numbers = [(await _issue(admin, o["id"], d))["invoice_number"] for o, d in zip(orders, dates)]
    assert numbers == ["MP/2026-27/0001", "MP/2026-27/0002", "MP/2026-27/0003", "MP/2027-28/0001"]


async def test_issued_invoice_is_frozen_with_decimal_totals(admin):
    order = await confirmed_sale(admin, **GST_SALE)
    inv = await _issue(admin, order["id"])
    assert (inv["subtotal"], inv["tax_amount"], inv["total"]) == (2500.0, 450.0, 2950.0)

    ok(await admin.put(f"/orders/{order['id']}", json={"rate": 9.99}))
    frozen = ok(await admin.get(f"/billing/invoices/{order['id']}/prefill"))
    assert frozen["invoice"]["id"] == inv["id"]
    assert frozen["items"][0]["rate"] == 2.5
    assert frozen["meta"]["invoice_number"] == inv["invoice_number"]

    row = ok(await admin.get("/billing/invoices"))["items"][0]
    assert (row["invoice_number"], row["total"]) == (inv["invoice_number"], 2950.0)

    pdf = await admin.get(f"/billing/issued/{inv['id']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert inv["invoice_number"].replace("/", "-") in pdf.headers["content-disposition"]


async def test_one_live_invoice_per_order_under_concurrency(admin):
    order = await confirmed_sale(admin)
    resps = await asyncio.gather(*(admin.post(f"/billing/invoices/{order['id']}/issue", json={}) for _ in range(5)))
    assert sorted(r.status_code for r in resps) == [201, 409, 409, 409, 409]
    async with async_session() as db:
        counters = (await db.scalars(select(InvoiceCounter))).all()
    assert [c.last_sequence for c in counters] == [1]


async def test_concurrent_issues_take_distinct_consecutive_numbers(admin):
    orders = [await confirmed_sale(admin) for _ in range(6)]
    resps = await asyncio.gather(*(admin.post(f"/billing/invoices/{o['id']}/issue", json={}) for o in orders))
    numbers = sorted(ok(r, 201)["invoice_number"] for r in resps)
    fy = numbers[0].split("/")[1]
    assert numbers == [f"MP/{fy}/{n:04d}" for n in range(1, 7)]


async def test_existing_orders_keep_their_old_number_once(admin):
    old = await confirmed_sale(admin)
    await _set_legacy_cutoff(old["order_number"])
    new = await confirmed_sale(admin)

    draft = ok(await admin.get(f"/billing/invoices/{old['id']}/prefill"))
    assert draft["meta"]["invoice_number"] == f"MP-INV-{old['order_number']:04d}"
    legacy = await _issue(admin, old["id"])
    assert legacy["invoice_number"] == f"MP-INV-{old['order_number']:04d}"
    assert (await _issue(admin, new["id"]))["invoice_number"].endswith("/0001")

    ok(await admin.post(f"/billing/issued/{legacy['id']}/cancel", json={"reason": "Wrong buyer GSTIN"}))
    reissued = await _issue(admin, old["id"])
    assert reissued["invoice_number"].endswith("/0002")
    history = ok(await admin.get("/billing/issued", params={"order_id": old["id"]}))
    assert {(i["invoice_number"], i["status"]) for i in history} == {
        (legacy["invoice_number"], "cancelled"), (reissued["invoice_number"], "issued"),
    }


async def test_issue_rules_and_permissions(admin, manager, operator):
    cust = await customer(admin)
    draft_order = ok(await admin.post("/orders", json=sale_payload(cust["id"])), 201)
    await _issue(admin, draft_order["id"], status=400)

    order = await confirmed_sale(admin)
    ok(await operator.post(f"/billing/invoices/{order['id']}/issue", json={}), 403)
    ok(await manager.post(f"/billing/invoices/{order['id']}/issue", json={}), 403)
    ok(await admin.put("/access/manager", json={"permissions": [
        "orders.manage", "customers.view", "billing.manage"]}))
    inv = await _issue(manager, order["id"])
    ok(await manager.post(f"/billing/issued/{inv['id']}/cancel", json={"reason": "Mistake"}), 403)
    ok(await admin.post(f"/orders/{order['id']}/cancel"), 400)

    ok(await admin.post(f"/billing/issued/{inv['id']}/cancel", json={"reason": "Mistake"}))
    ok(await admin.post(f"/billing/issued/{inv['id']}/cancel", json={"reason": "Mistake"}), 400)
    ok(await admin.post(f"/orders/{order['id']}/cancel"))


async def test_unissued_order_downloads_a_proforma(admin):
    order = await confirmed_sale(admin)
    pdf = await admin.get(f"/billing/invoices/{order['id']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert "Proforma" in pdf.headers["content-disposition"]
    draft = ok(await admin.get(f"/billing/invoices/{order['id']}/prefill"))
    assert draft["invoice"] is None and draft["meta"]["invoice_number"] == ""
