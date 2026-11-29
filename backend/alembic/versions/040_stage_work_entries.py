"""Stage work ledger for the work reports.

Creates stage_work_entries and fills it from the job card change history
(print_job_update_log), so reports cover work done before this release.
Imported rows are marked source='backfill'. The history only kept the fields
that changed in each save, so for a stage's final completion the sheet counts
and materials are taken from the job card as it is now; earlier completions
that were later reopened keep whatever that save recorded. Stage times are
known only where the start was saved by hand.

The stage and material lists below are a frozen copy of domain.production and
domain.work as of this revision, so the migration gives the same result
whatever those modules look like later.

Revision ID: 040
Revises: 039
"""
import re
from collections import defaultdict

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "040"
down_revision = "039"
branch_labels = None
depends_on = None

STAGES = ("printing", "uv", "lamination", "aqua", "punching", "pasting",
          "coating", "final_cutting", "packing", "transport")
STAGE_FIELDS = {
    "printing": (None, "printing_wastage", "printing_net_qty"),
    "uv": ("uv_qty", "uv_wastage", "uv_net_qty"),
    "lamination": ("lamination_qty", "lamination_wastage", "lamination_net_qty"),
    "aqua": ("aqua_qty", "aqua_wastage", "aqua_net_qty"),
    "punching": ("punching_qty", "punching_wastage", "punching_net_qty"),
    "pasting": ("pasting_qty", "pasting_wastage", "pasting_net_qty"),
    "coating": ("coating_qty", "coating_wastage", "coating_net_qty"),
    "final_cutting": (None, "final_cutting_wastage", "final_qty"),
    "packing": ("packing_qty", None, None),
}
DERIVED = {f for q, _w, n in STAGE_FIELDS.values() for f in (q, n) if f} | {"ready_qty"}
MATERIALS = {
    "printing": {f: None for f in ("ink_c", "ink_m", "ink_y", "ink_k", "ink_sp1", "ink_sp2", "ink_sp3", "ink_sp4")},
    "uv": {"gloss_uv": "Ltr", "matt_uv": "Ltr", "drip": "Ltr", "food_grade": "Ltr"},
    "lamination": {"uv_film": "Kg", "uv_gum": "Kg"},
    "aqua": {"aqua": "Ltr"},
    "coating": {"thinner": "Ltr"},
}
_AMOUNT = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*([A-Za-z]*)")


def _materials(values: dict, stage: str) -> dict:
    out = {}
    for field, unit in MATERIALS.get(stage, {}).items():
        raw = values.get(field)
        if raw in (None, ""):
            continue
        match = _AMOUNT.match(str(raw))
        value = float(match.group(1).replace(",", ".")) if match else None
        if value == 0:
            continue
        out[field] = {"raw": str(raw), "value": value, "unit": (match.group(2) if match else None) or unit}
    return out


def _int(v):
    try:
        return int(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _counts(values: dict, stage: str):
    qty_f, wastage_f, net_f = STAGE_FIELDS.get(stage, (None, None, None))
    qty = _int(values.get(qty_f)) if qty_f else None
    wastage = _int(values.get(wastage_f)) if wastage_f else None
    net = _int(values.get(net_f)) if net_f else None
    if qty is None and net is not None:
        qty = net + (wastage or 0)
    return qty, wastage, net


def _create_table() -> None:
    op.create_table(
        "stage_work_entries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_number", sa.Integer(), nullable=True),
        sa.Column("stage", sa.String(40), nullable=False),
        sa.Column("event", sa.String(20), nullable=False),
        sa.Column("source", sa.String(20), nullable=False, server_default=sa.text("'user'")),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_name", sa.String(255), nullable=True),
        sa.Column("user_role", sa.String(20), nullable=True),
        sa.Column("qty_in", sa.Integer(), nullable=True),
        sa.Column("wastage", sa.Integer(), nullable=True),
        sa.Column("net_qty", sa.Integer(), nullable=True),
        sa.Column("materials", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("changed_fields", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("event IN ('started', 'updated', 'completed', 'reopened')", name="ck_stage_work_event"),
        sa.CheckConstraint("source IN ('user', 'auto', 'backfill')", name="ck_stage_work_source"),
    )
    op.create_index("ix_stage_work_entries_occurred_at", "stage_work_entries", ["occurred_at"])
    op.create_index("ix_stage_work_user_time", "stage_work_entries", ["user_id", "occurred_at"])
    op.create_index("ix_stage_work_order_stage", "stage_work_entries", ["order_id", "stage", "id"])


def _plan_from_history(conn) -> list[dict]:
    names = dict(conn.execute(sa.text("SELECT id, full_name FROM users")).all())
    jobs = dict(conn.execute(sa.text("SELECT id, job_number FROM orders WHERE job_number IS NOT NULL")).all())
    logs = conn.execute(sa.text(
        "SELECT order_id, section, user_id, user_email, user_role, changes, created_at "
        "FROM print_job_update_log ORDER BY id"
    )).mappings().all()

    planned: list[dict] = []
    for log in logs:
        changes = log["changes"] or {}
        new_values = {f: (c or {}).get("new") for f, c in changes.items() if isinstance(c, dict)}
        base = {
            "order_id": log["order_id"], "job_number": jobs.get(log["order_id"]),
            "user_id": log["user_id"], "user_role": log["user_role"],
            "user_name": names.get(log["user_id"]) or log["user_email"],
            "occurred_at": log["created_at"], "source": "backfill",
        }
        status_events = set()
        for stage in STAGES:
            change = changes.get(f"{stage}_status")
            if not isinstance(change, dict):
                continue
            old, new = change.get("old") or "pending", change.get("new") or "pending"
            event = None
            if old != "completed" and new == "completed":
                event = "completed"
            elif old == "completed" and new != "completed":
                event = "reopened"
            elif old == "pending" and new == "in_progress":
                event = "started"
            if event:
                status_events.add(stage)
                planned.append({**base, "stage": stage, "event": event, "_values": new_values,
                                "changed_fields": sorted(f for f in changes if f != f"{stage}_status")})
        stage = log["section"]
        if stage in STAGES and stage not in status_events:
            typed = sorted(f for f in changes if f not in DERIVED and not f.endswith("_status"))
            if typed:
                planned.append({**base, "stage": stage, "event": "updated", "_values": new_values,
                                "changed_fields": typed})
    return planned


def _fill_counts(conn, planned: list[dict]) -> None:
    last_completion: dict[tuple[int, str], int] = {}
    for i, e in enumerate(planned):
        if e["event"] == "completed":
            last_completion[(e["order_id"], e["stage"])] = i
        elif e["event"] == "reopened":
            last_completion.pop((e["order_id"], e["stage"]), None)

    order_ids = sorted({oid for oid, _ in last_completion})
    current: dict[int, dict] = {}
    if order_ids:
        rows = conn.execute(sa.text("SELECT * FROM orders WHERE id = ANY(:ids)"), {"ids": order_ids}).mappings()
        current = {r["id"]: dict(r) for r in rows}

    last_start: dict[tuple[int, str], object] = {}
    for i, e in enumerate(planned):
        key = (e["order_id"], e["stage"])
        values = e.pop("_values")
        if last_completion.get(key) == i and key[0] in current:
            row = current[key[0]]
            if (row.get(f"{e['stage']}_status") or "pending") == "completed":
                values = row
        e["qty_in"], e["wastage"], e["net_qty"] = _counts(values, e["stage"])
        e["materials"] = _materials(values, e["stage"])
        e["duration_seconds"] = None
        if e["event"] in ("started", "reopened"):
            last_start[key] = e["occurred_at"]
        elif e["event"] == "completed" and key in last_start:
            e["duration_seconds"] = max(0, int((e["occurred_at"] - last_start.pop(key)).total_seconds()))


def upgrade() -> None:
    _create_table()
    conn = op.get_bind()
    planned = _plan_from_history(conn)
    if not planned:
        return
    _fill_counts(conn, planned)
    table = sa.table(
        "stage_work_entries",
        *(sa.column(c) for c in ("order_id", "job_number", "stage", "event", "source", "user_id", "user_name",
                                 "user_role", "qty_in", "wastage", "net_qty", "duration_seconds", "occurred_at")),
        sa.column("materials", JSONB()), sa.column("changed_fields", JSONB()),
    )
    by_batch = defaultdict(list)
    for i, e in enumerate(planned):
        by_batch[i // 1000].append(e)
    for batch in by_batch.values():
        op.bulk_insert(table, batch)


def downgrade() -> None:
    op.drop_table("stage_work_entries")
