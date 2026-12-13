from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.api.reports import _cell
from app.config import settings
from app.database import async_session
from app.domain import periods
from app.domain.production import DERIVED_QTY_FIELDS
from app.domain.work import STAGE_MATERIALS, efficiency, parse_amount, stage_inputs, sum_materials
from app.models.work import StageWorkEntry
from app.schemas.print_job import SECTION_FIELDS
from tests.factories import job, ok


# ---- pure rules ---------------------------------------------------------------------------------

@pytest.mark.parametrize("kind,on,start,end", [
    ("day", date(2026, 11, 29), date(2026, 11, 29), date(2026, 11, 30)),
    ("week", date(2026, 11, 29), date(2026, 11, 23), date(2026, 11, 30)),  # Sunday belongs to Monday's week
    ("week", date(2026, 12, 31), date(2026, 12, 28), date(2027, 1, 4)),
    ("month", date(2026, 2, 14), date(2026, 2, 1), date(2026, 3, 1)),
    ("month", date(2026, 12, 5), date(2026, 12, 1), date(2027, 1, 1)),
    ("quarter", date(2026, 4, 1), date(2026, 4, 1), date(2026, 7, 1)),
    ("quarter", date(2026, 11, 29), date(2026, 10, 1), date(2027, 1, 1)),
    ("quarter", date(2027, 3, 31), date(2027, 1, 1), date(2027, 4, 1)),
])
def test_periods(kind, on, start, end):
    p = periods.resolve(kind, on)
    assert (p.start, p.end) == (start, end)


def test_quarter_labels_follow_the_financial_year():
    assert periods.resolve("quarter", date(2026, 5, 10)).label == "Q1 FY 2026-27"
    assert periods.resolve("quarter", date(2027, 2, 10)).label == "Q4 FY 2026-27"
    assert periods.previous(periods.resolve("quarter", date(2026, 5, 10))).start == date(2026, 1, 1)


def test_period_bounds_are_local_midnight():
    start, end = periods.resolve("day", date(2026, 11, 29)).bounds(settings.business_tz)
    assert start.astimezone(timezone.utc) == datetime(2026, 11, 28, 18, 30, tzinfo=timezone.utc)
    assert end - start == timedelta(days=1)


@pytest.mark.parametrize("raw,expected", [
    ("2.5", (2.5, None)), ("2,5 kg", (2.5, "kg")), (" 3Ltr", (3.0, "Ltr")), (4, (4.0, None)),
    ("", (None, None)), ("Yes", (None, None)), (None, (None, None)),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


def test_stage_materials_are_inputs_of_their_stage():
    for stage, materials in STAGE_MATERIALS.items():
        inputs = stage_inputs(stage, SECTION_FIELDS, DERIVED_QTY_FIELDS)
        assert {m.field for m in materials} <= set(inputs), stage


def test_sum_materials_groups_by_stage_material_and_unit():
    lines = sum_materials([
        ("printing", {"ink_c": {"raw": "2", "value": 2.0, "unit": "kg"}}),
        ("printing", {"ink_c": {"raw": "1.5kg", "value": 1.5, "unit": "kg"},
                      "ink_k": {"raw": "some", "value": None, "unit": None}}),
        ("uv", {"gloss_uv": {"raw": "3", "value": 3.0, "unit": "Ltr"}}),
    ])
    assert [(m["stage"], m["label"], m["total"], m["entries"], m["unreadable"]) for m in lines] == [
        ("printing", "Ink C", 3.5, 2, 0), ("printing", "Ink K", 0.0, 1, 1), ("uv", "Gloss UV", 3.0, 1, 0),
    ]


def test_efficiency_has_no_ratio_without_a_base():
    assert set(efficiency(completed=0, reworked=0, qty_in=0, wastage=0, net=0,
                          timed_stages=0, timed_seconds=0, timed_net=0).values()) == {None}
    e = efficiency(completed=3, reworked=1, qty_in=1000, wastage=50, net=950,
                   timed_stages=2, timed_seconds=7200, timed_net=600)
    assert (e["wastage_pct"], e["yield_pct"], e["rework_pct"], e["avg_stage_minutes"], e["sheets_per_hour"]) == (
        5.0, 95.0, 25.0, 60.0, 300.0)


def test_csv_cells_cannot_carry_formulas():
    assert _cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert _cell("@SUM") == "'@SUM"
    assert _cell(-5) == "-5"
    assert _cell(None) == ""


# ---- ledger and reports -------------------------------------------------------------------------

async def _entries(order_id: int) -> list[StageWorkEntry]:
    async with async_session() as db:
        return list((await db.scalars(
            select(StageWorkEntry).where(StageWorkEntry.order_id == order_id).order_by(StageWorkEntry.id)
        )).all())


async def _printed_by(admin, printer, **printing) -> dict:
    j = await job(admin)
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))
    body = {"printing_status": "completed", "printing_wastage": 40, "ink_c": "2.5", "ink_k": "1 kg", **printing}
    ok(await printer.put(f"/jobs/{j['id']}", json=body))
    return j


def _person(report: dict, name: str) -> dict:
    return next(p for p in report["people"] if p["name"] == name)


async def test_job_card_saves_write_the_ledger(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    j = await _printed_by(admin, printer)

    entries = await _entries(j["id"])
    assert [(e.stage, e.event, e.source, e.user_name) for e in entries] == [
        ("printing", "started", "user", "admin"),
        ("printing", "completed", "user", "printer-0"),
        (entries[2].stage, "started", "auto", "printer-0"),
    ]
    done = entries[1]
    assert done.wastage == 40 and done.net_qty is not None and done.qty_in == done.net_qty + 40
    assert done.materials == {
        "ink_c": {"raw": "2.5", "value": 2.5, "unit": "Kg"},
        "ink_k": {"raw": "1 kg", "value": 1.0, "unit": "kg"},
    }
    assert done.duration_seconds is not None
    assert set(done.changed_fields) >= {"ink_c", "ink_k", "printing_wastage"}


async def test_saves_that_change_nothing_add_no_entries(admin):
    j = await job(admin)
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_wastage": 5}))
    assert [e.event for e in await _entries(j["id"])] == ["started", "updated"]


async def test_summary_reports_each_persons_work(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    await _printed_by(admin, printer)
    await _printed_by(admin, printer, ink_c="1.5")

    report = ok(await admin.get("/reports/work", params={"period": "week"}))
    me = _person(report, "printer-0")
    assert (me["stages_completed"], me["jobs_worked"], me["active_days"], me["wastage"]) == (2, 2, 1, 80)
    assert me["sheets_in"] == me["net_output"] + 80
    assert me["wastage_pct"] == round(80 * 100 / me["sheets_in"], 2)
    assert {(m["label"], m["total"]) for m in me["materials"]} == {("Ink C", 4.0), ("Ink K", 2.0)}
    assert _person(report, "admin")["stages_completed"] == 0
    assert _person(report, "admin")["updates"] == 2
    assert report["team"]["stages_completed"] == 2
    assert report["period"]["kind"] == "week"


async def test_reopened_stage_counts_as_rework(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    j = await _printed_by(admin, printer)
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))

    me = _person(ok(await admin.get("/reports/work")), "printer-0")
    assert (me["stages_completed"], me["reworked"], me["wastage"], me["materials"]) == (0, 1, 0, [])
    assert me["rework_pct"] == 100.0

    ok(await printer.put(f"/jobs/{j['id']}", json={"printing_status": "completed", "printing_wastage": 10}))
    me = _person(ok(await admin.get("/reports/work")), "printer-0")
    assert (me["stages_completed"], me["reworked"], me["wastage"]) == (1, 1, 10)


async def test_work_is_reported_in_the_period_it_happened(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    j = await _printed_by(admin, printer)
    async with async_session() as db:
        await db.execute(update(StageWorkEntry).where(StageWorkEntry.order_id == j["id"])
                         .values(occurred_at=StageWorkEntry.occurred_at - timedelta(days=40)))
        await db.commit()

    today = datetime.now(settings.business_tz).date()
    now = _person(ok(await admin.get("/reports/work", params={"period": "day"})), "printer-0")
    assert (now["stages_completed"], now["updates"]) == (0, 0)
    then = ok(await admin.get("/reports/work", params={"period": "day", "on": str(today - timedelta(days=40))}))
    assert _person(then, "printer-0")["stages_completed"] == 1


async def test_stage_time_gives_sheets_per_hour(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    j = await job(admin)
    ok(await admin.put(f"/jobs/{j['id']}", json={"printing_status": "in_progress"}))
    async with async_session() as db:
        await db.execute(update(StageWorkEntry).where(StageWorkEntry.order_id == j["id"])
                         .values(occurred_at=StageWorkEntry.occurred_at - timedelta(hours=2)))
        await db.commit()
    ok(await printer.put(f"/jobs/{j['id']}", json={"printing_status": "completed", "printing_wastage": 0}))

    me = _person(ok(await admin.get("/reports/work")), "printer-0")
    assert 119 <= me["avg_stage_minutes"] <= 121
    assert me["sheets_per_hour"] == pytest.approx(me["net_output"] / 2, rel=0.02)


async def test_detail_lists_stages_jobs_days_and_entries(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    j = await _printed_by(admin, printer)
    printer_id = _person(ok(await admin.get("/reports/work")), "printer-0")["user_id"]

    detail = ok(await admin.get(f"/reports/work/{printer_id}", params={"period": "month"}))
    assert detail["person"]["stages_completed"] == 1
    assert [(s["stage"], s["completed"], s["wastage"]) for s in detail["by_stage"]] == [("printing", 1, 40)]
    assert [(x["order_id"], x["completed_stages"]) for x in detail["jobs"]] == [(j["id"], ["printing"])]
    assert sum(d["stages_completed"] for d in detail["by_day"]) == 1
    assert [(e["stage"], e["event"], e["standing"]) for e in detail["entries"]][-1] == ("printing", "completed", True)
    ok(await admin.get("/reports/work/999999"), 404)


async def test_reports_need_the_reports_permission(admin, manager, operator):
    for client in (manager, operator):
        ok(await client.get("/reports/work"), 403)
        ok(await client.get("/reports/work/export"), 403)
    granted = ok(await admin.get("/access"))
    manager_now = next(r for r in granted["roles"] if r["role"] == "manager")["granted"]
    ok(await admin.put("/access/manager", json={"permissions": manager_now + ["reports.view"]}))
    ok(await manager.get("/reports/work"))


async def test_bad_period_is_rejected(admin):
    ok(await admin.get("/reports/work", params={"period": "year"}), 422)
    ok(await admin.get("/reports/work", params={"on": "not-a-date"}), 422)


async def test_csv_export(admin, stage_operator):
    printer = await stage_operator("printing", name="printer")
    await _printed_by(admin, printer)
    resp = await admin.get("/reports/work/export", params={"period": "quarter"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert 'filename="work-report-quarter-' in resp.headers["content-disposition"]
    lines = resp.text.lstrip("\ufeff").splitlines()
    assert lines[0].startswith("Work report: Q")
    assert lines[1].startswith("Name,Role,Jobs worked")
    row = next(line for line in lines if line.startswith("printer-0"))
    assert "printing Ink C: 2.5" in row
