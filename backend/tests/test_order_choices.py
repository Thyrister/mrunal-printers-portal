from app.domain.production import order_choice_fields
from tests.factories import customer, ok, sale_payload


def test_choices_follow_the_stage_route():
    every = ("surface_finishing", "punching", "pasting", "hsl_coating")
    assert order_choice_fields("Box Carton") == every
    assert order_choice_fields("Job Work") == every
    assert order_choice_fields("Blister Card") == ("surface_finishing", "punching", "slitting", "hsl_coating")


async def test_blister_card_order_needs_no_pasting(admin):
    c = await customer(admin)
    payload = {**sale_payload(c["id"]), "job_description": "Blister Card", "pasting": ["x"], "slitting": ["none"]}
    created = ok(await admin.post("/orders", json=payload), 201)
    assert created["pasting"] == [] and created["slitting"] == ["none"]  # no Pasting on a blister card's route

    # No Pasting is asked for, but Punching still is.
    ok(await admin.post("/orders", json={**payload, "pasting": [], "punching": []}), 400)
    ok(await admin.post("/orders", json={**payload, "pasting": []}), 201)


async def test_blister_card_order_needs_a_slitting_choice(admin):
    c = await customer(admin)
    payload = {**sale_payload(c["id"]), "job_description": "Blister Card", "slitting": []}
    ok(await admin.post("/orders", json=payload), 400)
    ok(await admin.post("/orders", json={**payload, "slitting": ["Strip cut"]}), 201)
    # Carton and other jobs have no Slitting choice and do not save one.
    carton = ok(await admin.post("/orders", json={**sale_payload(c["id"]), "job_description": "Carton", "slitting": ["x"]}), 201)
    assert carton["slitting"] == []


async def test_carton_order_keeps_every_choice(admin):
    c = await customer(admin)
    payload = {**sale_payload(c["id"]), "job_description": "Box Carton"}
    created = ok(await admin.post("/orders", json=payload), 201)
    assert created["surface_finishing"] == ["lamination"] and created["hsl_coating"] == ["Water Based"]
    ok(await admin.post("/orders", json={**payload, "surface_finishing": []}), 400)
    ok(await admin.post("/orders", json={**payload, "pasting": []}), 400)


async def test_other_jobs_still_need_every_choice(admin):
    c = await customer(admin)
    payload = {**sale_payload(c["id"]), "job_description": "Job Work"}
    ok(await admin.post("/orders", json={**payload, "pasting": []}), 400)
    ok(await admin.post("/orders", json={**payload, "surface_finishing": []}), 400)


async def test_changing_the_job_description_drops_choices_off_the_route(admin):
    c = await customer(admin)
    order = ok(await admin.post("/orders", json={**sale_payload(c["id"]), "job_description": "Job Work"}), 201)
    assert order["pasting"]
    updated = ok(await admin.put(f"/orders/{order['id']}", json={"job_description": "Blister Card", "slitting": ["none"]}))
    assert updated["pasting"] == [] and updated["slitting"] == ["none"]
