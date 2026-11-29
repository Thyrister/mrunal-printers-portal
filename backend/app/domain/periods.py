"""Reporting periods: a day, an ISO week (Monday to Sunday), a calendar month or
a financial-year quarter (Q1 is April to June), in the business's time zone."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.domain.invoicing import financial_year

@dataclass(frozen=True)
class Period:
    kind: str
    start: date  # first day, inclusive
    end: date    # day after the last day, exclusive
    label: str

    def bounds(self, tz: ZoneInfo) -> tuple[datetime, datetime]:
        """[start, end) as time-zone aware instants, for querying timestamps."""
        return datetime.combine(self.start, time.min, tz), datetime.combine(self.end, time.min, tz)

    @property
    def days(self) -> int:
        return (self.end - self.start).days


def _add_months(d: date, months: int) -> date:
    total = d.year * 12 + (d.month - 1) + months
    return date(total // 12, total % 12 + 1, 1)


def resolve(kind: str, on: date) -> Period:
    """The period of ``kind`` that contains ``on``."""
    if kind == "day":
        return Period(kind, on, on + timedelta(days=1), on.strftime("%d %b %Y"))
    if kind == "week":
        start = on - timedelta(days=on.weekday())
        end = start + timedelta(days=7)
        last = end - timedelta(days=1)
        return Period(kind, start, end, f"Week {on.isocalendar().week}: {start:%d %b} - {last:%d %b %Y}")
    if kind == "month":
        start = on.replace(day=1)
        return Period(kind, start, _add_months(start, 1), start.strftime("%B %Y"))
    if kind == "quarter":
        # Financial-year quarters: Apr-Jun, Jul-Sep, Oct-Dec, Jan-Mar.
        fy_month = (on.month - 4) % 12
        start = _add_months(on.replace(day=1), -(fy_month % 3))
        quarter = fy_month // 3 + 1
        return Period(kind, start, _add_months(start, 3), f"Q{quarter} FY {financial_year(start)}")
    raise ValueError(f"Unknown period: {kind}")


def previous(period: Period) -> Period:
    return resolve(period.kind, period.start - timedelta(days=1))
