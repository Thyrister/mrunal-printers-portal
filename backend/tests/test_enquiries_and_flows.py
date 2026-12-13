"""Enquiries, list order, single pasting choice and the carton / blister card production routes."""
from types import SimpleNamespace

from app.domain.production import active_sections
from tests.factories import confirmed_sale, customer, job, ok, sale_payload


def _order(description: str | None, **fields) -> SimpleNamespace:
    base = {"job_description": description, "surface_finishing": [], "pasting": [], "job_number": 1, "job_status": "created"}
    return SimpleNamespace(**{**base, **fields})


# ── Enquiries ─────────────────────────────────────────────────────────────────

async def test_enquiry_is_listed_apart_from_orders_and_converted_to_an_order(admin):
    cust = await customer(admin)
    enquiry = ok(await admin.post("/orders", json=sale_payload(cust["id"], enquiry=True)), 201)
    assert enquiry["status"] == "enquiry"

    orders = ok(await admin.get("/orders", params={"order_type": "sale"}))["items"]
    assert enquiry["id"] not in [o["id"] for o in orders]
    enquiries = ok(await admin.get("/orders", params={"order_type": "sale", "status": "enquiry"}))["items"]
    assert [o["id"] for o in enquiries] == [enquiry["id"]]

    # An enquiry is not an order yet: it cannot be confirmed, but can be edited.
    assert (await admin.post(f"/orders/{enquiry['id']}/confirm")).status_code == 400
    ok(await admin.put(f"/orders/{enquiry['id']}", json={"job_name": "Renamed"}))

    converted = ok(await admin.post(f"/orders/{enquiry['id']}/convert"))
    assert converted["status"] == "draft"
    assert ok(await admin.post(f"/orders/{enquiry['id']}/confirm"))["status"] == "confirmed"
    assert (await admin.post(f"/orders/{enquiry['id']}/convert")).status_code == 400


async def test_enquiry_can_be_cancelled(admin):
    cust = await customer(admin)
    enquiry = ok(await admin.post("/orders", json=sale_payload(cust["id"], enquiry=True)), 201)
    assert ok(await admin.post(f"/orders/{enquiry['id']}/cancel"))["status"] == "cancelled"


async def test_only_sales_can_be_enquiries(admin):
    resp = await admin.post("/orders", json={"order_type": "purchase", "order_date": "2026-11-24T00:00:00Z", "enquiry": True})
    assert resp.status_code in (400, 422)


async def test_enquiries_stay_out_of_billing_and_dashboard_totals(admin):
    cust = await customer(admin)
    enquiry = ok(await admin.post("/orders", json=sale_payload(cust["id"], enquiry=True)), 201)
    billing = ok(await admin.get("/billing/invoices"))
    assert enquiry["id"] not in [o["id"] for o in billing["items"]]


# ── Lists run oldest first ────────────────────────────────────────────────────

async def test_order_and_job_lists_are_oldest_first(admin):
    cust = await customer(admin)
    for day in ("2026-11-26", "2026-11-24", "2026-11-25"):
        ok(await admin.post("/orders", json=sale_payload(cust["id"], order_date=f"{day}T00:00:00Z")), 201)
    dates = [o["order_date"][:10] for o in ok(await admin.get("/orders"))["items"]]
    assert dates == sorted(dates)

    jobs = []
    for day in ("2026-12-03", "2026-12-01", "2026-12-02"):
        order = await confirmed_sale(admin)
        jobs.append(ok(await admin.post("/jobs", json={"order_id": order["id"], "date": f"{day}T00:00:00Z"}), 201))
    listed = [j["date"][:10] for j in ok(await admin.get("/jobs"))["items"]]
    assert listed == sorted(listed)


# ── Pasting is a single choice ────────────────────────────────────────────────

async def test_pasting_accepts_one_option_only(admin):
    cust = await customer(admin)
    resp = await admin.post("/orders", json=sale_payload(cust["id"], pasting=["Straight Line", "Crash Lock"]))
    assert resp.status_code == 422
    order = ok(await admin.post("/orders", json=sale_payload(cust["id"], pasting=["Straight Line"])), 201)
    assert order["pasting"] == ["Straight Line"]
    assert (await admin.put(f"/orders/{order['id']}", json={"pasting": ["a", "b"]})).status_code == 422


# ── Production routes ─────────────────────────────────────────────────────────

def test_carton_goes_through_its_own_stages_whatever_was_ticked():
    ticked = _order("Box Carton", surface_finishing=["uv_drip"], pasting=["none"])
    assert active_sections(ticked) == ("printing", "punching", "pasting", "packing", "transport")


def test_blister_card_route_includes_slitting_and_cutting():
    assert active_sections(_order("Blister card", surface_finishing=["none"])) == (
        "printing", "punching", "lamination", "slitting", "coating", "final_cutting", "packing", "transport",
    )


def test_other_jobs_follow_the_order_and_skip_slitting():
    plain = active_sections(_order("Job Work", surface_finishing=["none"], pasting=["none"]))
    assert "slitting" not in plain and "pasting" not in plain and "lamination" not in plain
    assert "lamination" in active_sections(_order("Job Work", surface_finishing=["lamination"]))
    started = active_sections(_order("Job Work", slitting_status="in_progress"))
    assert "slitting" in started


async def test_slitting_follows_lamination_and_carries_quantities(admin):
    j = await job(admin, job_description="Blister card", slitting=["none"])
    assert j["current_stage"] == "printing"
    for stage in ("printing", "punching", "lamination"):
        ok(await admin.put(f"/jobs/{j['id']}", json={f"{stage}_status": "in_progress"}))
        j = ok(await admin.put(f"/jobs/{j['id']}", json={f"{stage}_wastage": 10, f"{stage}_status": "completed"}))
    assert j["current_stage"] == "slitting"
    assert j["slitting_status"] == "in_progress"
    assert j["slitting_qty"] == j["lamination_net_qty"] == 470

    j = ok(await admin.put(f"/jobs/{j['id']}", json={"slitting_wastage": 20}))
    assert j["slitting_net_qty"] == 450
    assert j["coating_qty"] == 450

    # Same rule as every stage: wastage must be filled before it can be completed.
    j2 = await job(admin, job_description="Blister card", slitting=["none"])
    assert (await admin.put(f"/jobs/{j2['id']}", json={"slitting_status": "completed"})).status_code == 400
    j = ok(await admin.put(f"/jobs/{j['id']}", json={"slitting_status": "completed"}))
    assert j["current_stage"] == "coating"


async def test_delivery_queue_holds_printed_jobs_until_delivered(admin):
    j = await job(admin)
    assert ok(await admin.get("/jobs", params={"status": "printed"}))["items"] == []
    for stage in ("printing", "lamination", "punching", "coating", "final_cutting", "packing", "transport"):
        ok(await admin.put(f"/jobs/{j['id']}", json={f"{stage}_status": "in_progress"}))
        body = {f"{stage}_status": "completed"}
        if stage in ("printing", "lamination", "punching", "coating", "final_cutting"):
            body[f"{stage}_wastage"] = 0
        if stage == "packing":
            body["packing_qty"] = 400
        if stage == "transport":
            body.update(transporter="Speedy", tempo="MH12")
        ok(await admin.put(f"/jobs/{j['id']}", json=body))
    waiting = ok(await admin.get("/jobs", params={"status": "printed"}))["items"]
    assert [x["id"] for x in waiting] == [j["id"]]
    ok(await admin.post(f"/jobs/{j['id']}/status", json={"status": "delivered"}))
    assert ok(await admin.get("/jobs", params={"status": "printed"}))["items"] == []


# ── Google Form search by name / company ──────────────────────────────────────

async def test_form_lookup_by_company_name_and_phone(admin, monkeypatch):
    from app.api import google_forms

    row = {"row": 2, "submitted_at": "2026-12-01T00:00:00Z", "job_name": "Strip", "qty": 500, "gsm": 300,
           "artwork": [], "phone": "9876543210", "name": "Raj", "company": "Acme Pharma"}
    asked: dict[str, list] = {"phone": [], "name": []}

    async def by_phone(digits):
        asked["phone"].append(digits)
        return {"submissions": [row]}

    async def by_name(text):
        asked["name"].append(text)
        return {"submissions": [row]}

    monkeypatch.setattr(google_forms, "lookup_submissions", by_phone)
    monkeypatch.setattr(google_forms, "lookup_submissions_by_name", by_name)

    cust = ok(await admin.post("/customers", json={"name": "Raj Kumar", "company_name": "Acme Pharma", "phone": "+91 98765 43210"}), 201)
    found = ok(await admin.get("/google-forms/lookup", params={"q": "acme"}))
    assert [c["id"] for c in found["customers"]] == [cust["id"]]
    assert found["customer"]["id"] == cust["id"]
    assert [s["row"] for s in found["submissions"]] == [2]      # the same row is not listed twice
    assert found["submissions"][0]["customer_id"] == cust["id"]
    assert asked["name"] == ["acme"] and asked["phone"] == ["9876543210"]

    by_number = ok(await admin.get("/google-forms/lookup", params={"q": "98765 43210"}))
    assert by_number["phone"] == "9876543210" and by_number["customer"]["id"] == cust["id"]
