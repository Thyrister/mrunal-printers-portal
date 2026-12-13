"""Production stages of a job card and the sheet-quantity chain between them.

A job moves through the active stages in order. Each stage takes the previous
stage's output as its QTY, records wastage, and passes on its Net QTY.
Wastage is first absorbed by the job's Wastage Allowance; only the excess
reduces the Net QTY.
"""
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.models.order import Order

PRODUCTION_SECTIONS: tuple[str, ...] = (
    "printing",
    "uv",
    "lamination",
    "aqua",
    "punching",
    "pasting",
    "slitting",
    "coating",
    "final_cutting",
    "packing",
    "transport",
)

WASTAGE_SECTIONS: tuple[str, ...] = (
    "printing",
    "uv",
    "lamination",
    "aqua",
    "punching",
    "pasting",
    "slitting",
    "coating",
    "final_cutting",
)

# section -> (qty-in field, wastage field, net/output field)
STAGE_FIELDS: dict[str, tuple[str | None, str | None, str | None]] = {
    "printing": (None, "printing_wastage", "printing_net_qty"),
    "uv": ("uv_qty", "uv_wastage", "uv_net_qty"),
    "lamination": ("lamination_qty", "lamination_wastage", "lamination_net_qty"),
    "aqua": ("aqua_qty", "aqua_wastage", "aqua_net_qty"),
    "punching": ("punching_qty", "punching_wastage", "punching_net_qty"),
    "pasting": ("pasting_qty", "pasting_wastage", "pasting_net_qty"),
    "slitting": ("slitting_qty", "slitting_wastage", "slitting_net_qty"),
    "coating": ("coating_qty", "coating_wastage", "coating_net_qty"),
    "final_cutting": (None, "final_cutting_wastage", "final_qty"),
    "packing": ("packing_qty", None, None),
}

STAGE_OUTPUT: dict[str, str] = {
    "printing": "printing_net_qty",
    "uv": "uv_net_qty",
    "lamination": "lamination_net_qty",
    "aqua": "aqua_net_qty",
    "punching": "punching_net_qty",
    "pasting": "pasting_net_qty",
    "slitting": "slitting_net_qty",
    "coating": "coating_net_qty",
    "final_cutting": "ready_qty",
}

DERIVED_QTY_FIELDS: frozenset[str] = frozenset(
    f for qty, _w, net in STAGE_FIELDS.values() for f in (qty, net) if f
) | {"ready_qty"}

# Fields that must be filled before a stage can be marked Completed.
SECTION_COMPLETION_REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "printing": ("printing_net_qty", "printing_wastage"),
    "uv": ("uv_qty", "uv_wastage", "uv_net_qty"),
    "lamination": ("lamination_qty", "lamination_wastage", "lamination_net_qty"),
    "aqua": ("aqua_qty", "aqua_wastage", "aqua_net_qty"),
    "punching": ("punching_qty", "punching_wastage", "punching_net_qty"),
    "pasting": ("pasting_qty", "pasting_wastage", "pasting_net_qty"),
    "slitting": ("slitting_qty", "slitting_wastage", "slitting_net_qty"),
    "coating": ("coating_qty", "coating_wastage", "coating_net_qty"),
    "final_cutting": ("final_cutting_wastage", "final_qty"),
    "packing": ("packing_qty",),
}

DONE_STAGE = "done"


def section_label(section: str) -> str:
    return section.replace("_", " ").title()


def section_status(order: "Order", section: str) -> str:
    return getattr(order, f"{section}_status", None) or "pending"


# Job descriptions with a fixed route through production. Whatever the order
# ticked under Surface and Finishing or Pasting, these jobs go through exactly
# these stages, in this order. Final Cutting is the "cutting" step.
CARTON_FLOW: tuple[str, ...] = ("printing", "punching", "pasting", "packing", "transport")
BLISTER_CARD_FLOW: tuple[str, ...] = (
    "printing", "punching", "lamination", "slitting", "coating", "final_cutting", "packing", "transport",
)


def product_flow(job_description: str | None) -> tuple[str, ...] | None:
    """The fixed production route for a carton or a blister card, or None for
    any other job (Job Work, ...), whose stages follow the order's choices."""
    text = (job_description or "").strip().lower()
    if "carton" in text:
        return CARTON_FLOW
    if "blister" in text:
        return BLISTER_CARD_FLOW
    return None


SURFACE_SECTIONS = ("uv", "lamination", "aqua")


def order_choice_fields(job_description: str | None) -> tuple[str, ...]:
    """The production choices a sales order asks for, given its job description.
    A carton or blister card follows a fixed route, so only the choices for stages
    on that route apply (a blister card has no Pasting, a carton no Surface and
    Finishing). Any other job keeps all of them. HSL Coating goes with the
    Coating stage."""
    flow = product_flow(job_description)
    if flow is None:
        return ("surface_finishing", "punching", "pasting", "hsl_coating")  # Slitting: only on a blister card's route
    fields = []
    if any(s in flow for s in SURFACE_SECTIONS):
        fields.append("surface_finishing")
    if "punching" in flow:
        fields.append("punching")
    if "pasting" in flow:
        fields.append("pasting")
    if "slitting" in flow:
        fields.append("slitting")
    if "coating" in flow:
        fields.append("hsl_coating")
    return tuple(fields)


def active_sections(order: "Order") -> tuple[str, ...]:
    """Production sections this order's job card goes through.

    Cartons and blister cards follow their fixed route (``product_flow``).
    For other jobs, UV/Drip, Lamination and Aqua each appear only when ticked on
    the order, Pasting only when pasting was selected, and Slitting only once it
    has been started. A section already started remains visible."""
    flow = product_flow(getattr(order, "job_description", None))
    if flow is not None:
        return flow
    chosen = [v for v in (order.surface_finishing or []) if v != "none"]
    skipped: set[str] = set()
    for section, finish in (("uv", "uv_drip"), ("lamination", "lamination"), ("aqua", "aqua")):
        if finish not in chosen and section_status(order, section) == "pending":
            skipped.add(section)
    if not [v for v in (order.pasting or []) if v != "none"] and section_status(order, "pasting") == "pending":
        skipped.add("pasting")
    if section_status(order, "slitting") == "pending":
        skipped.add("slitting")
    return tuple(s for s in PRODUCTION_SECTIONS if s not in skipped)


def current_stage(order: "Order") -> str | None:
    """The production stage a job card is waiting on: the first active stage
    not yet completed, ``"done"`` once every stage is completed, or ``None``
    for orders without a live job card."""
    if order.job_number is None or order.job_status == "cancelled":
        return None
    for sec in active_sections(order):
        if section_status(order, sec) != "completed":
            return sec
    return DONE_STAGE


def next_section(active: tuple[str, ...], sec: str) -> str | None:
    if sec not in active:
        return None
    idx = active.index(sec)
    return active[idx + 1] if idx + 1 < len(active) else None


def finished_unit(job_description: str | None) -> str:
    """The finished unit named by the sales order's Job Description.

    Blister card → Card, Box Carton → Carton, Job Work (and anything else) → Sheet.
    Final Cutting labels its output with this."""
    text = (job_description or "").strip().lower()
    if text == "blister card":
        return "Card"
    if text == "box carton":
        return "Carton"
    return "Sheet"


def final_ready_qty_label(job_description: str | None) -> str:
    return f"Final Ready {finished_unit(job_description)} Qty"


def ready_qty_label(job_description: str | None) -> str:
    return f"Ready {finished_unit(job_description)} Qty"


def coating_needs_thinner(hsl_coating: list[str] | None) -> bool:
    """Thinner is only used for solvent based coating. Water based coating (or
    "None of the above") has no thinner. With no HSL Coating choice at all the
    section keeps its original behaviour, so Thinner stays available."""
    values = [v for v in (hsl_coating or []) if v]
    if not values:
        return True
    return any("solvent" in v.lower() for v in values if v != "none")


def allowance_trail(order: "Order", active: tuple[str, ...] | None = None) -> dict[str, dict[str, int]]:
    """How the Wastage Allowance is consumed section by section."""
    left = int(order.wastage_allowance or 0)
    trail: dict[str, dict[str, int]] = {}
    for sec in active if active is not None else active_sections(order):
        available = left
        wastage = int(getattr(order, f"{sec}_wastage", 0) or 0) if sec in WASTAGE_SECTIONS else 0
        deducted = max(0, wastage - max(available, 0))
        left = available - wastage
        trail[sec] = {"available": available, "left": left, "deducted": deducted}
    return trail


def sync_ready_qty(order: "Order") -> None:
    """Ready Sheet = Final Cutting sheets x cards per sheet (ups)."""
    sheets = order.final_qty or 0
    ups = order.ups or 0
    order.ready_qty = sheets * ups if sheets > 0 and ups > 0 else None


def recompute_production_chain(
    order: "Order",
    active: tuple[str, ...] | None = None,
    closed: set[str] | None = None,
) -> None:
    """Carry sheet quantity through active production stages on the single order row.

    Stages in ``closed`` (default: stages whose status is Completed) keep the
    numbers they were closed with."""
    secs = active if active is not None else active_sections(order)
    sync_ready_qty(order)
    trail = allowance_trail(order, secs)
    carried = order.sheet_quantity
    for sec in secs:
        qty_f, _wastage_f, net_f = STAGE_FIELDS.get(sec, (None, None, None))
        locked = sec in closed if closed is not None else section_status(order, sec) == "completed"
        if qty_f and not locked and carried not in (None, 0):
            setattr(order, qty_f, carried)
        qty_in = getattr(order, qty_f, None) if qty_f else carried
        if net_f and not locked and qty_in:
            setattr(order, net_f, max(0, int(qty_in) - trail[sec]["deducted"]))
        if sec == "final_cutting":
            sync_ready_qty(order)
        out_f = STAGE_OUTPUT.get(sec)
        if out_f:
            carried = getattr(order, out_f, None)


def missing_completion_fields(section: str, value_of: Any) -> list[str]:
    """Required fields still empty for ``section`` to be marked Completed.
    ``value_of(field)`` returns the effective value of a field."""
    missing: list[str] = []
    for f in SECTION_COMPLETION_REQUIREMENTS.get(section, ()):
        val = value_of(f)
        if val is None:
            missing.append(f)
        elif not f.endswith("_wastage") and val in (0, ""):
            missing.append(f)
    return missing
