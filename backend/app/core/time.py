from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import settings


def get_business_tz(tz_name: str | None = None) -> ZoneInfo:
    """Return the business ZoneInfo; falls back to `settings.BUSINESS_TIMEZONE`.

    No database access here: callers that need the runtime `app_settings` value
    resolve it from their DB session and pass `tz_name` explicitly.
    """
    return ZoneInfo(tz_name or settings.BUSINESS_TIMEZONE)


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def to_business_tz(dt: datetime, tz_name: str | None = None) -> datetime:
    """Convert a timezone-aware datetime to the effective business timezone."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(get_business_tz(tz_name))


def get_business_date(dt: datetime, tz_name: str | None = None) -> date:
    """Calculate business_date in the effective business timezone from a UTC timestamp."""
    return to_business_tz(dt, tz_name).date()


def get_shift_business_date(
    started_at: datetime, start_at: time, end_at: time, tz_name: str | None = None
) -> date:
    """Business date of a call: the local date on which its shift instance started.

    For an overnight shift (start_at > end_at, e.g. 22:00 -> 06:00), a call made
    after midnight belongs to the previous day.
    """
    local = to_business_tz(started_at, tz_name)
    if start_at > end_at and local.time() < end_at:
        return local.date() - timedelta(days=1)
    return local.date()


def local_time_of(dt: datetime, tz_name: str | None = None) -> time:
    """Return the wall-clock time of `dt` in the effective business timezone."""
    return to_business_tz(dt, tz_name).time()


def time_in_shift_window(start: time, end: time, moment: time) -> bool:
    """True if `moment` (business-tz time of day) falls in a daily shift window.

    Supports overnight windows where end < start (e.g. 16:00 -> 00:00 or 22:00 -> 06:00).
    The end boundary is exclusive so adjacent shifts do not overlap.
    """
    if start < end:
        return start <= moment < end
    return moment >= start or moment < end


def shift_window_end(
    business_date: date, start_at: time, end_at: time, tz_name: str | None = None
) -> datetime:
    """End timestamp (business tz) of the shift window starting on `business_date`.

    Overnight windows (end_at <= start_at, e.g. 16:00 -> 00:00) finish the next day.
    """
    end_day = business_date if end_at > start_at else business_date + timedelta(days=1)
    return datetime.combine(end_day, end_at, tzinfo=get_business_tz(tz_name))


def latest_closed_shift_date(
    start_at: time, end_at: time, now_utc: datetime, tz_name: str | None = None
) -> date | None:
    """Business date of the most recent closed instance of a daily shift."""
    now_local = to_business_tz(now_utc, tz_name)
    today = now_local.date()
    for offset in (0, 1):
        candidate = today - timedelta(days=offset)
        if shift_window_end(candidate, start_at, end_at, tz_name) <= now_local:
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