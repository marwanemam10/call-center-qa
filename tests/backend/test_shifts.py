from datetime import datetime, time, timezone

from app.core.time import time_in_shift_window
from app.repositories.call_repository import CallRepository


def test_list_shifts_returns_time_strings(env):
    client, _, _ = env
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "supervisor@test.com", "password": "sup-secret"},
    ).json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    res = client.get("/api/v1/shifts", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["meta"]["totalItems"] == 3
    assert data["data"][0] == {
        "id": 1,
        "name": "Shift 1",
        "start_at": "08:00:00",
        "end_at": "16:00:00",
    }

    bad = client.get(
        "/api/v1/shifts?date_from=2026-12-20&date_to=2026-12-10", headers=headers
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "INVALID_DATE_RANGE"


def test_time_in_shift_window_handles_overnight():
    assert time_in_shift_window(time(8, 0), time(16, 0), time(8, 0)) is True
    assert time_in_shift_window(time(8, 0), time(16, 0), time(16, 0)) is False
    # Overnight 16:00 -> 00:00
    assert time_in_shift_window(time(16, 0), time(0, 0), time(18, 30)) is True
    assert time_in_shift_window(time(16, 0), time(0, 0), time(23, 59)) is True
    assert time_in_shift_window(time(16, 0), time(0, 0), time(0, 0)) is False
    assert time_in_shift_window(time(16, 0), time(0, 0), time(12, 0)) is False


def test_find_shift_containing_in_business_timezone(env):
    client, _, _ = env
    from app.db.session import get_db

    db = next(client.app.dependency_overrides[get_db]())
    repo = CallRepository(db)

    # 14:30 UTC in December = 16:30 Africa/Cairo -> Shift 2 (16:00-00:00)
    shift2 = repo.find_shift_containing(datetime(2026, 12, 13, 14, 30, tzinfo=timezone.utc))
    assert shift2 is not None and shift2.id == 2

    # 22:30 UTC in December = 00:30 next day Africa/Cairo -> Shift 3 (00:00-08:00)
    shift3 = repo.find_shift_containing(datetime(2026, 12, 13, 22, 30, tzinfo=timezone.utc))
    assert shift3 is not None and shift3.id == 3
