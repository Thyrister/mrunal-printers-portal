"""Three-way merge of an edit against the record as it is now.

The client sends the values it wants (``incoming``) together with the values
it originally loaded (``base``). For each field:

* unchanged by this user (incoming == base): skipped, so a stale form never
  overwrites someone else's newer change;
* already at the wanted value (incoming == current): skipped;
* changed by this user and untouched by others (current == base): applied;
* changed by this user *and* by someone else: a conflict, reported as 409.

Without ``base`` (older clients) every field is applied as before.
"""
from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from app.core.errors import Conflict

Normalizer = Callable[[Any], Any]


def _parse_datetime(text: str) -> datetime | date | None:
    try:
        if len(text) == 10:
            return date.fromisoformat(text)
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def normalize(value: Any) -> Any:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float, Decimal)):
        return round(float(value), 6)
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text[:1].isdigit() and ("-" in text[:5] or ":" in text):
            parsed = _parse_datetime(text)
            if parsed is not None:
                return parsed
        try:
            return round(float(text), 6)
        except ValueError:
            return text
    if isinstance(value, (list, tuple)):
        return [normalize(v) for v in value]
    if isinstance(value, Mapping):
        return {k: normalize(v) for k, v in value.items()}
    return value


def three_way_merge(
    incoming: Mapping[str, Any],
    base: Mapping[str, Any] | None,
    current: Mapping[str, Any],
    *,
    no_conflict: Iterable[str] = (),
    normalizers: Mapping[str, Normalizer] | None = None,
) -> dict[str, Any]:
    """Return the subset of ``incoming`` to apply, or raise Conflict."""
    if base is None:
        return dict(incoming)
    skip_conflict = set(no_conflict)
    norms = normalizers or {}
    applied: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []
    for field, wanted in incoming.items():
        if field not in base:
            applied[field] = wanted
            continue
        norm = norms.get(field, normalize)
        mine, theirs_before = norm(wanted), norm(base[field])
        if mine == theirs_before:
            continue
        now = norm(current.get(field))
        if mine == now:
            continue
        if field in current and now != theirs_before and field not in skip_conflict:
            conflicts.append({"field": field, "yours": wanted, "current": current.get(field)})
            continue
        applied[field] = wanted
    if conflicts:
        names = ", ".join(c["field"].replace("_", " ") for c in conflicts)
        raise Conflict(
            f"Someone else changed {names} while you were editing. Reload to see their changes.",
            conflicts=conflicts,
        )
    return applied
