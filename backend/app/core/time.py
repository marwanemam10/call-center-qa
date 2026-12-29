from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import settings


def get_business_tz() -> ZoneInfo:
    return ZoneInfo(settings.BUSINESS_TIMEZONE)


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def to_business_tz(dt: datetime) -> datetime:
    """Convert a timezone-aware datetime to the configured business timezone."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(get_business_tz())


def get_business_date(dt: datetime) -> date:
    """Calculate business_date in Africa/Cairo from a UTC timestamp."""
    return to_business_tz(dt).date()


def local_time_of(dt: datetime) -> time:
    """Return the wall-clock time of `dt` in the business timezone."""
    return to_business_tz(dt).time()


def time_in_shift_window(start: time, end: time, moment: time) -> bool:
    """True if `moment` (business-tz time of day) falls in a daily shift window.

    Supports overnight windows where end < start (e.g. 16:00 -> 00:00 or 22:00 -> 06:00).
    The end boundary is exclusive so adjacent shifts do not overlap.
    """
    if start < end:
        return start <= moment < end
    return moment >= start or moment < end


def get_report_week_bounds(target_date: date) -> tuple[date, date]:
    """
    Return (week_start, week_end) for a given date where weeks run Sunday to Saturday.
    Python's weekday(): Monday=0 ... Saturday=5, Sunday=6.
    """
    days_since_sunday = (target_date.weekday() + 1) % 7
    week_start = target_date - timedelta(days=days_since_sunday)
    week_end = week_start + timedelta(days=6)
    return week_start, week_end