"""Pure dashboard period, trend and bucketing rules (no database access)."""

from datetime import datetime, timedelta
from typing import Literal

TrendLiteral = Literal["stable", "improving", "declining"]

PERIOD_DAYS: dict[str, int] = {"7d": 7, "30d": 30, "90d": 90}
BUCKET_SPECS: dict[str, tuple[int, int]] = {
    "7d": (7, 1),
    "30d": (6, 5),
    "90d": (6, 15),
}
QUALITY_MIN_BOUNDS: tuple[int, ...] = (90, 80, 70, 50)
QUALITY_BUCKET_LABELS: tuple[str, ...] = (
    "90-100",
    "80-89",
    "70-79",
    "50-69",
    "below-50",
)


def window_bounds(
    now: datetime, period: str
) -> tuple[datetime, datetime, datetime, datetime]:
    """Return (current_start, current_end, previous_start, previous_end).

    Windows are half-open [start, end) in UTC and never overlap.
    """
    days = PERIOD_DAYS[period]
    current_start = now - timedelta(days=days)
    previous_start = current_start - timedelta(days=days)
    return current_start, now, previous_start, current_start


def bucket_windows(now: datetime, period: str) -> list[tuple[datetime, datetime]]:
    """Split the current window into half-open (start, end) buckets, oldest first."""
    count, step_days = BUCKET_SPECS[period]
    step = timedelta(days=step_days)
    start = now - timedelta(days=PERIOD_DAYS[period])
    return [(start + i * step, start + (i + 1) * step) for i in range(count)]


def bucket_label(start: datetime, _end: datetime, _period: str) -> str:
    """ISO date of the bucket start (UTC)."""
    return start.date().isoformat()


def quality_bucket_index(score: float) -> int:
    """Index into QUALITY_BUCKET_LABELS; decimals like 89.99 stay in 80-89."""
    for index, minimum in enumerate(QUALITY_MIN_BOUNDS):
        if score >= minimum:
            return index
    return len(QUALITY_MIN_BOUNDS)


def trend_for(previous: float | None, current: float | None) -> TrendLiteral:
    """Stable when the average changes by less than 1 point or is missing."""
    if previous is None or current is None:
        return "stable"
    delta = current - previous
    if abs(delta) < 1:
        return "stable"
    return "improving" if delta > 0 else "declining"


def completion_rate(completed: int, total: int) -> float:
    """Percentage with one decimal; 0 when there are no calls."""
    return round(completed * 100 / total, 1) if total else 0.0
