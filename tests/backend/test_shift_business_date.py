from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.core.time import get_shift_business_date

TZ = "Africa/Cairo"


@pytest.mark.parametrize(
    ("day", "clock", "start", "end", "expected_day"),
    [
        (2, time(23, 30), time(22), time(6), 2),  # overnight, before midnight
        (3, time(0, 0), time(22), time(6), 2),  # exactly midnight
        (3, time(2, 0), time(22), time(6), 2),  # overnight, after midnight
        (3, time(22, 0), time(22), time(6), 3),  # next shift starts
        (3, time(10, 0), time(8), time(16), 3),  # day shift
        (2, time(23, 0), time(16), time(0), 2),  # ends at midnight
        (3, time(0, 0), time(0), time(8), 3),  # starts at midnight
    ],
)
def test_shift_business_date(day, clock, start, end, expected_day):
    started_at = datetime.combine(date(2027, 1, day), clock, tzinfo=ZoneInfo(TZ))
    assert get_shift_business_date(started_at, start, end, TZ) == date(2027, 1, expected_day)