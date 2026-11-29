from tests.factories import job, ok


async def _printing_job(admin, **overrides):
    """A job card whose printing stage is under way."""
    j = await job(admin, **overrides)
    return ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))


async def _ids(client, **params) -> list[int]:
    return sorted(i["id"] for i in ok(await client.get("/jobs", params=params))["items"])


async def test_operator_lists_only_jobs_at_their_stages(admin, stage_operator):
    printing = await _printing_job(admin)
    later = await _printing_job(admin)
    ok(await admin.put(f"/jobs/{later['id']}", json={"printing_status": "completed", "printing_wastage": 0}))
    printer = await stage_operator("printing")
    laminator = await stage_operator("lamination", "uv")

    assert await _ids(printer) == [printing["id"]]
    assert await _ids(laminator) == [later["id"]]
    assert await _ids(admin) == sorted([printing["id"], later["id"]])
    assert await _ids(printer, stage="lamination") == []


async def test_operator_without_stages_sees_nothing(admin, stage_operator):
    await _printing_job(admin)
    nobody = await stage_operator()
    assert await _ids(nobody) == []
    assert ok(await nobody.get("/jobs/stages")) == {"restricted": True, "stages": []}


async def test_stage_summary_counts_the_users_stages(admin, stage_operator):
    await _printing_job(admin)
    await _printing_job(admin)
    printer = await stage_operator("printing", "packing")
    summary = ok(await printer.get("/jobs/stages"))
    assert summary == {"restricted": True, "stages": [
        {"stage": "printing", "count": 2}, {"stage": "packing", "count": 0},
    ]}
    office = ok(await admin.get("/jobs/stages"))
    assert office["restricted"] is False
    assert {s["stage"]: s["count"] for s in office["stages"]}["printing"] == 2
    assert office["stages"][-1]["stage"] == "done"


async def test_operator_cannot_open_a_job_at_another_stage(admin, stage_operator):
    j = await _printing_job(admin)
    other = await stage_operator("lamination")
    mine = await stage_operator("printing")

    ok(await other.get(f"/jobs/{j['id']}"), 403)
    ok(await other.get(f"/jobs/{j['id']}/pdf"), 403)
    ok(await other.put(f"/jobs/{j['id']}", json={"printing_wastage": 5}), 403)
    assert ok(await mine.get(f"/jobs/{j['id']}"))["id"] == j["id"]
    assert (await mine.get(f"/jobs/{j['id']}/pdf")).status_code == 200


async def test_operator_edits_only_their_stage_fields(admin, stage_operator):
    j = await _printing_job(admin)
    printer = await stage_operator("printing")

    saved = ok(await printer.put(f"/jobs/{j['id']}", json={"printing_wastage": 20, "ink_c": "Cyan"}))
    assert (saved["printing_wastage"], saved["ink_c"]) == (20, "Cyan")
    for forbidden in ({"job_name": "Changed"}, {"paper_type": "Art"}, {"lamination_wastage": 3}, {"packing_bundles": "10"}):
        assert "can only change" in ok(await printer.put(f"/jobs/{j['id']}", json=forbidden), 403)["detail"]


async def test_operator_cannot_change_materials(admin, stage_operator):
    from tests.factories import material
    mat = await material(admin, stock=50)
    j = await _printing_job(admin)
    printer = await stage_operator("printing")
    body = {"materials": [{"material_id": mat["id"], "quantity_assigned": 5}]}
    ok(await printer.put(f"/jobs/{j['id']}", json=body), 403)
    assert ok(await admin.get(f"/inventory/{mat['id']}"))["current_stock"] == 50


async def test_job_leaves_the_operator_when_their_stage_completes(admin, stage_operator):
    j = await _printing_job(admin)
    printer = await stage_operator("printing")
    laminator = await stage_operator("lamination")

    done = ok(await printer.put(f"/jobs/{j['id']}", json={"printing_status": "completed", "printing_wastage": 0}))
    assert done["current_stage"] == "lamination"
    assert await _ids(printer) == []
    ok(await printer.get(f"/jobs/{j['id']}"), 403)
    assert await _ids(laminator) == [j["id"]]


async def test_operator_cannot_change_overall_job_status(admin, stage_operator):
    j = await _printing_job(admin)
    printer = await stage_operator("printing")
    ok(await printer.post(f"/jobs/{j['id']}/status", json={"status": "cancelled"}), 403)
    assert ok(await admin.get(f"/jobs/{j['id']}"))["status"] == "in_production"


async def test_operator_cannot_read_office_data(admin, stage_operator):
    printer = await stage_operator("printing")
    ok(await printer.get("/billing/invoices"), 403)
    ok(await printer.get("/dashboard/summary"), 403)
    ok(await printer.get("/dashboard/overdue-jobs"))


async def test_admin_assigns_and_changes_stages(admin, manager):
    user = ok(await admin.post("/auth/users", json={
        "email": "press@test.local", "password": "Password@123", "full_name": "Press",
        "role": "operator", "production_stages": ["lamination", "printing", "printing"],
    }))
    assert user["production_stages"] == ["printing", "lamination"]

    changed = ok(await admin.put(f"/auth/users/{user['id']}", json={"production_stages": ["packing"]}))
    assert changed["production_stages"] == ["packing"]
    ok(await admin.put(f"/auth/users/{user['id']}", json={"production_stages": ["welding"]}), 422)
    ok(await manager.put(f"/auth/users/{user['id']}", json={"production_stages": []}), 403)

    promoted = ok(await admin.put(f"/auth/users/{user['id']}", json={"role": "manager"}))
    assert (promoted["role"], promoted["production_stages"]) == ("manager", ["packing"])
    ok(await admin.put(f"/auth/users/{user['id']}", json={"role": "super_admin"}), 422)
    made_admin = ok(await admin.put(f"/auth/users/{user['id']}", json={"role": "admin"}))
    assert (made_admin["role"], made_admin["production_stages"]) == ("admin", [])

    me = ok(await admin.get("/auth/me"))
    ok(await admin.put(f"/auth/users/{me['id']}", json={"role": "operator"}), 400)
