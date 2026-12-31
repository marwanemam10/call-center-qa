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


def shift_window_end(business_date: date, start_at: time, end_at: time) -> datetime:
    """End timestamp (business tz) of the shift window starting on `business_date`.

    Overnight windows (end_at <= start_at, e.g. 16:00 -> 00:00) finish the next day.
    """
    end_day = business_date if end_at > start_at else business_date + timedelta(days=1)
    return datetime.combine(end_day, end_at, tzinfo=get_business_tz())


def latest_closed_shift_date(
    start_at: time, end_at: time, now_utc: datetime
) -> date | None:
    """Business date of the most recent closed instance of a daily shift."""
    now_local = to_business_tz(now_utc)
    today = now_local.date()
    for offset in (0, 1):
        candidate = today - timedelta(days=offset)
        if shift_window_end(candidate, start_at, end_at) <= now_local:
            return candidate
    return None


def get_report_week_bounds(target_date: date) -> tuple[date, date]:
    """
    Return (week_start, week_end) for a given date where weeks run Sunday to Saturday.
    Python's weekday(): Monday=0 ... Saturday=5, Sunday=6.
    """
    days_since_sunday = (target_date.weekday() + 1) % 7
    week_start = target_date - timedelta(days=days_since_sunday)
    week_end = week_start + timedelta(days=6)
    return week_start, week_end