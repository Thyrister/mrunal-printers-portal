from tests.factories import ok


async def test_only_the_label_is_required(admin):
    opt = ok(await admin.post("/settings/dropdowns", json={"category": "paper_type", "label": " Art Card "}), 201)
    assert (opt["label"], opt["value"], opt["sort_order"]) == ("Art Card", "Art Card", 0)
    full = ok(await admin.post("/settings/dropdowns", json={
        "category": "paper_type", "label": "Duplex", "value": "duplex", "sort_order": 3}), 201)
    assert (full["value"], full["sort_order"]) == ("duplex", 3)
    ok(await admin.post("/settings/dropdowns", json={"category": "paper_type", "label": "  "}), 422)
    ok(await admin.post("/settings/dropdowns", json={"category": "paper_type", "value": "x"}), 422)


async def test_options_can_be_edited(admin):
    opt = ok(await admin.post("/settings/dropdowns", json={
        "category": "paper_type", "label": "Duplex", "value": "duplex", "sort_order": 2}), 201)
    saved = ok(await admin.put(f"/settings/dropdowns/{opt['id']}", json={"label": "Duplex 300", "value": None, "sort_order": None}))
    # Renaming keeps the stored value; a blank order is 0.
    assert (saved["label"], saved["value"], saved["sort_order"]) == ("Duplex 300", "duplex", 0)
    saved = ok(await admin.put(f"/settings/dropdowns/{opt['id']}", json={"value": "duplex-300", "sort_order": 5}))
    assert (saved["label"], saved["value"], saved["sort_order"]) == ("Duplex 300", "duplex-300", 5)
    ok(await admin.put(f"/settings/dropdowns/{opt['id']}", json={"label": ""}), 422)
    listed = ok(await admin.get("/settings/dropdowns/paper_type"))
    assert [(o["label"], o["value"]) for o in listed] == [("Duplex 300", "duplex-300")]


async def test_only_admins_edit_options(admin, manager):
    opt = ok(await admin.post("/settings/dropdowns", json={"category": "punching", "label": "Die"}), 201)
    ok(await manager.put(f"/settings/dropdowns/{opt['id']}", json={"label": "Hacked"}), 403)
    ok(await manager.post("/settings/dropdowns", json={"category": "punching", "label": "X"}), 403)
