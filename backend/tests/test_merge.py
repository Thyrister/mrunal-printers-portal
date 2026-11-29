import pytest

from app.core.errors import Conflict
from app.services.merge import three_way_merge


def test_without_base_everything_applies():
    assert three_way_merge({"a": 1, "b": 2}, None, {"a": 0, "b": 0}) == {"a": 1, "b": 2}


def test_untouched_field_keeps_newer_value():
    assert three_way_merge({"a": 1}, {"a": 1}, {"a": 5}) == {}


def test_own_change_applies_when_nobody_else_touched_it():
    assert three_way_merge({"a": 2}, {"a": 1}, {"a": 1}) == {"a": 2}


def test_same_field_changed_twice_conflicts():
    with pytest.raises(Conflict) as exc:
        three_way_merge({"a": 2}, {"a": 1}, {"a": 3})
    assert exc.value.extra["conflicts"] == [{"field": "a", "yours": 2, "current": 3}]


def test_no_conflict_fields_take_the_incoming_value():
    assert three_way_merge({"a": 2}, {"a": 1}, {"a": 3}, no_conflict={"a"}) == {"a": 2}


def test_field_missing_from_base_applies():
    assert three_way_merge({"a": 2, "b": 1}, {"b": 1}, {"a": 3, "b": 1}) == {"a": 2}


def test_formats_compare_by_value():
    incoming = {"qty": "500", "date": "2026-11-29T10:00:00.000Z", "note": ""}
    base = {"qty": 500, "date": "2026-11-29T10:00:00+00:00", "note": None}
    current = {"qty": 600, "date": "2026-12-01T00:00:00+00:00", "note": "x"}
    assert three_way_merge(incoming, base, current) == {}
