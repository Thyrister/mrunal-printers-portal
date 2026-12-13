"""What a production stage's work consists of, for the work ledger and reports.

Pure rules, no database: which inputs are raw material consumption at each
stage, how a typed amount is read, and how a stage's sheet counts are taken.
"""
import re
from dataclasses import dataclass
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from app.domain.production import PRODUCTION_SECTIONS, STAGE_FIELDS, coating_needs_thinner

if TYPE_CHECKING:
    from app.models.order import Order


@dataclass(frozen=True)
class StageMaterial:
    field: str
    label: str
    unit: str | None  # None: whatever unit the operator types


# Raw material an operator records at each stage (all typed as text on the job card).
STAGE_MATERIALS: dict[str, tuple[StageMaterial, ...]] = {
    "printing": (
        StageMaterial("ink_c", "Ink C", "Kg"),
        StageMaterial("ink_m", "Ink M", "Kg"),
        StageMaterial("ink_y", "Ink Y", "Kg"),
        StageMaterial("ink_k", "Ink K", "Kg"),
        StageMaterial("ink_sp1", "Special ink 1", "Kg"),
        StageMaterial("ink_sp2", "Special ink 2", "Kg"),
        StageMaterial("ink_sp3", "Special ink 3", "Kg"),
        StageMaterial("ink_sp4", "Special ink 4", "Kg"),
    ),
    "uv": (
        StageMaterial("gloss_uv", "Gloss UV", "Ltr"),
        StageMaterial("matt_uv", "Matt UV", "Ltr"),
        StageMaterial("drip", "Drip", "Ltr"),
        StageMaterial("food_grade", "OGR", "Ltr"),
    ),
    "lamination": (
        StageMaterial("uv_film", "Film", "Kg"),
        StageMaterial("uv_gum", "Gum", "Kg"),
    ),
    "aqua": (StageMaterial("aqua", "Chemical", "Ltr"),),
    "coating": (StageMaterial("thinner", "Thinner", "Ltr"),),
}

MATERIAL_FIELDS: dict[str, StageMaterial] = {m.field: m for ms in STAGE_MATERIALS.values() for m in ms}

SURFACE_STAGES = ("uv", "lamination", "aqua")
OGR = MATERIAL_FIELDS["food_grade"]


def day_end_materials(order: "Order", stage: str) -> tuple[StageMaterial, ...]:
    """What the operator of this stage of this job card enters at the end of the day.
    OGR (Food Grade) belongs to whichever surface stage the job has, when the order
    ticked it; thinner only goes with solvent based coating."""
    items = [m for m in STAGE_MATERIALS.get(stage, ()) if m.field != OGR.field]
    if stage in SURFACE_STAGES and "ogr" in (order.surface_finishing or []):
        items.append(OGR)
    if stage == "coating" and not coating_needs_thinner(order.hsl_coating):
        items = [m for m in items if m.field != "thinner"]
    return tuple(items)


# Ledger event kinds.
STARTED, UPDATED, COMPLETED, REOPENED = "started", "updated", "completed", "reopened"
EVENTS = (STARTED, UPDATED, COMPLETED, REOPENED)
# Who caused it: the user directly, the system on their behalf (the next stage
# starting when one completes, later stages reopening with an earlier one), or
# the one-off import of history.
SOURCES = ("user", "auto", "backfill")

_AMOUNT = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*([A-Za-z]*)")


def parse_amount(raw: Any) -> tuple[float | None, str | None]:
    """Read "2.5", "2,5 kg" or "3 Ltr" as (2.5, None), (2.5, "kg"), (3.0, "Ltr").
    Anything else (blank, "yes", "-") has no amount."""
    if raw is None:
        return None, None
    if isinstance(raw, (int, float)):
        return float(raw), None
    match = _AMOUNT.match(str(raw))
    if not match:
        return None, None
    return float(match.group(1).replace(",", ".")), (match.group(2) or None)


def materials_snapshot(order: "Order", stage: str) -> dict[str, dict[str, Any]]:
    """The stage's recorded consumption: {field: {"raw": text, "value": number|None, "unit": ...}}."""
    out: dict[str, dict[str, Any]] = {}
    for m in STAGE_MATERIALS.get(stage, ()):
        raw = getattr(order, m.field, None)
        if raw in (None, ""):
            continue
        value, typed_unit = parse_amount(raw)
        if value == 0:
            continue
        out[m.field] = {"raw": str(raw), "value": value, "unit": typed_unit or m.unit}
    return out


def sheet_counts(order: "Order", stage: str) -> tuple[int | None, int | None, int | None]:
    """(sheets in, wastage, net out) at a stage. Stages without their own QTY field
    (printing, final cutting) took in what they put out plus what they wasted."""
    qty_field, wastage_field, net_field = STAGE_FIELDS.get(stage, (None, None, None))
    qty = getattr(order, qty_field, None) if qty_field else None
    wastage = getattr(order, wastage_field, None) if wastage_field else None
    net = getattr(order, net_field, None) if net_field else None
    if qty is None and net is not None:
        qty = net + (wastage or 0)
    return qty, wastage, net


def stage_inputs(stage: str, section_fields: dict[str, tuple[str, ...]], derived: frozenset[str]) -> tuple[str, ...]:
    """The fields a person types at the stage (not its status, not quantities the server works out)."""
    return tuple(f for f in section_fields.get(stage, ()) if f != f"{stage}_status" and f not in derived)


def day_end_snapshot(amounts: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Day-end amounts ({field: number}) in the shape of a completion snapshot."""
    return {
        field: {"value": value, "unit": MATERIAL_FIELDS[field].unit if field in MATERIAL_FIELDS else None}
        for field, value in (amounts or {}).items()
    }


def sum_materials(rows: Iterable[tuple[str, dict[str, Any] | None]]) -> list[dict[str, Any]]:
    """Total consumption from (stage, materials snapshot) pairs, one line per
    stage, material and unit. Entries typed without a number are counted but
    add nothing to the total."""
    totals: dict[tuple[str, str, str | None], dict[str, Any]] = {}
    for stage, materials in rows:
        for field, item in (materials or {}).items():
            unit = item.get("unit")
            key = (stage, field, unit)
            line = totals.get(key)
            if line is None:
                known = MATERIAL_FIELDS.get(field)
                line = totals[key] = {
                    "stage": stage, "field": field, "label": known.label if known else field,
                    "unit": unit, "total": 0.0, "entries": 0, "unreadable": 0,
                }
            line["entries"] += 1
            if item.get("value") is None:
                line["unreadable"] += 1
            else:
                line["total"] += float(item["value"])
    order = {s: i for i, s in enumerate(PRODUCTION_SECTIONS)}
    lines = sorted(totals.values(), key=lambda m: (order.get(m["stage"], 99), m["label"], m["unit"] or ""))
    for line in lines:
        line["total"] = round(line["total"], 3)
    return lines


def efficiency(*, completed: int, reworked: int, qty_in: int, wastage: int, net: int,
               timed_stages: int, timed_seconds: int, timed_net: int) -> dict[str, float | None]:
    """Ratios for comparing people fairly across periods. None when there is
    nothing to divide by, so a quiet week does not look like a bad one."""
    hours = timed_seconds / 3600 if timed_seconds else 0
    attempts = completed + reworked
    return {
        "wastage_pct": round(wastage * 100 / qty_in, 2) if qty_in else None,
        "yield_pct": round(net * 100 / qty_in, 2) if qty_in else None,
        "rework_pct": round(reworked * 100 / attempts, 2) if attempts else None,
        "avg_stage_minutes": round(timed_seconds / 60 / timed_stages, 1) if timed_stages else None,
        "sheets_per_hour": round(timed_net / hours, 1) if hours and timed_net else None,
    }
