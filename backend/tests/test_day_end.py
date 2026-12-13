from datetime import datetime, time, timedelta

from app.config import settings
from app.services import day_end
from app.services.notifier import DAY_END_INPUTS, run_job
from tests.factories import job, ok


def _today() -> str:
    return day_end.local_now().date().isoformat()


def _at(clock: time) -> datetime:
    return datetime.combine(day_end.local_now().date(), clock, tzinfo=settings.business_tz)


async def _printing_worked_by(admin, printer) -> dict:
    j = await job(admin)
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))
    ok(await printer.put(f"/jobs/{j['id']}", json={"printing_wastage": 10, "printing_remarks": "Plate 2 scratched"}))
    return j


async def test_each_stage_keeps_its_operator_remarks(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    j = await _printing_worked_by(admin, printer)
    saved = ok(await admin.get(f"/jobs/{j['id']}"))
    assert saved["printing_remarks"] == "Plate 2 scratched"
    assert saved["uv_remarks"] is None
    uv = await stage_operator("uv", name="uv")
    ok(await uv.put(f"/jobs/{j['id']}", json={"printing_remarks": "not mine"}), 403)


async def test_day_end_lists_the_job_cards_worked_and_totals_materials(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    j = await _printing_worked_by(admin, printer)

    sheet = ok(await printer.get("/day-end"))
    assert sheet["date"] == _today() and sheet["submitted_at"] is None
    assert [(r["order_id"], r["stage"]) for r in sheet["rows"]] == [(j["id"], "printing")]
    fields = {m["field"]: m["unit"] for m in sheet["rows"][0]["materials"]}
    assert fields["ink_c"] == "Kg" and "food_grade" not in fields

    entry = {"order_id": j["id"], "stage": "printing", "materials": {"ink_c": 2.5, "ink_k": 1}}
    sheet = ok(await printer.put("/day-end", json={"date": _today(), "entries": [entry]}))
    assert sheet["submitted_at"] is not None
    assert {m["field"]: m["value"] for m in sheet["rows"][0]["materials"]}["ink_c"] == 2.5
    assert ok(await admin.get(f"/jobs/{j['id']}"))["ink_c"] == "2.5"

    # Handing the day in again replaces that day's figures rather than adding to them.
    entry["materials"] = {"ink_c": 3, "ink_k": None}
    ok(await printer.put("/day-end", json={"date": _today(), "entries": [entry]}))
    saved = ok(await admin.get(f"/jobs/{j['id']}"))
    assert (saved["ink_c"], saved["ink_k"]) == ("3", None)

    report = ok(await admin.get("/reports/work", params={"period": "day"}))
    me = next(p for p in report["people"] if p["name"] == "printer-0")
    assert [(m["label"], m["total"], m["unit"]) for m in me["materials"]] == [("Ink C", 3.0, "Kg")]


async def test_day_end_only_takes_your_own_work(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    uv = await stage_operator("uv", name="uv")
    j = await _printing_worked_by(admin, printer)
    entry = {"order_id": j["id"], "stage": "printing", "materials": {"ink_c": 1}}

    assert ok(await uv.get("/day-end"))["rows"] == []
    ok(await uv.put("/day-end", json={"date": _today(), "entries": [entry]}), 403)
    ok(await printer.put("/day-end", json={"date": _today(), "entries": [
        {**entry, "materials": {"gloss_uv": 1}}]}), 400)
    ok(await printer.put("/day-end", json={"date": _today(), "entries": [
        {**entry, "materials": {"ink_c": -1}}]}), 422)
    tomorrow = (day_end.local_now().date() + timedelta(days=1)).isoformat()
    ok(await printer.put("/day-end", json={"date": tomorrow, "entries": []}), 400)


async def test_reminder_goes_out_once_after_closing_time(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    await _printing_worked_by(admin, printer)

    assert await run_job(DAY_END_INPUTS, _at(time(0, 1))) == 0  # before the 19:00 default
    assert await run_job(DAY_END_INPUTS, _at(time(23, 58))) == 2  # admin started it, printer worked it
    assert await run_job(DAY_END_INPUTS, _at(time(23, 59))) == 0

    notes = [n for n in ok(await printer.get("/notifications")) if n["title"] == day_end.NOTIFICATION_TITLE]
    assert len(notes) == 1 and notes[0]["link"] == f"/day-end?date={_today()}" and not notes[0]["is_read"]

    ok(await printer.put("/day-end", json={"date": _today(), "entries": []}))
    assert ok(await printer.get("/notifications/unread-count"))["count"] == 0


async def test_closing_time_comes_from_settings(admin, stage_operator):
    ok(await admin.put("/settings/day_end_time", json={"value": {"time": "21:30"}}))
    printer = await stage_operator("printing", name="printer")
    await _printing_worked_by(admin, printer)
    assert ok(await printer.get("/day-end"))["closing_time"] == "21:30"
    assert await run_job(DAY_END_INPUTS, _at(time(21, 0))) == 0
    assert await run_job(DAY_END_INPUTS, _at(time(21, 31))) == 2


async def test_day_end_is_only_pending_for_people_who_worked_a_stage_with_material(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    packer = await stage_operator("packing", name="packer")
    bystander = await stage_operator("uv", name="bystander")
    j = await _printing_worked_by(admin, printer)

    pending = ok(await printer.get("/day-end/pending"))
    assert pending["count"] == 1 and pending["days"] == [{"date": _today(), "stages": 1}]
    # Someone who worked nothing, or only a stage without material, has nothing to enter.
    assert ok(await bystander.get("/day-end/pending")) == {"count": 0, "days": []}
    assert ok(await bystander.get("/day-end"))["rows"] == []
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "completed"}))
    assert ok(await packer.get("/day-end/pending"))["count"] == 0

    # Handing the day in clears it.
    ok(await printer.put("/day-end", json={"date": _today(), "entries": []}))
    assert ok(await printer.get("/day-end/pending")) == {"count": 0, "days": []}


async def test_reminder_only_goes_to_people_who_worked_a_stage_with_material(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    await stage_operator("packing", name="packer")  # worked nothing
    await _printing_worked_by(admin, printer)
    # The admin started printing and the printer worked it: two reminders, none for the packer.
    assert await run_job(DAY_END_INPUTS, _at(time(23, 58))) == 2
