from datetime import datetime, time, timezone

from app.core.time import latest_closed_shift_date, shift_window_end
from app.repositories.selection_repository import SelectionRepository
from tests.backend.conftest import SELECTION_DAY_1, SELECTION_DAY_2


def _headers(client):
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "supervisor@test.com", "password": "sup-secret"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_shift_window_end_and_latest_closed_date():
    # Overnight shift 16:00 -> 00:00 closes at midnight of the following day.
    assert shift_window_end(SELECTION_DAY_1, time(16, 0), time(0, 0)) == datetime(
        2026, 12, 27, 22, 0, tzinfo=timezone.utc
    )

    # 00:05 Cairo on Dec 28 (22:05 UTC Dec 27) -> last closed instance is Shift 2 of Dec 27.
    now = datetime(2026, 12, 27, 22, 5, tzinfo=timezone.utc)
    assert latest_closed_shift_date(time(16, 0), time(0, 0), now) == SELECTION_DAY_1
    assert latest_closed_shift_date(time(8, 0), time(16, 0), now) == SELECTION_DAY_1
    assert latest_closed_shift_date(time(0, 0), time(8, 0), now) == SELECTION_DAY_1


def test_repeat_shift_across_dates_and_block_same_date(selection_env):
    client, _, _ = selection_env
    headers = _headers(client)

    first = client.post(
        "/api/v1/selection-runs",
        json={"shift_id": 1, "business_date": str(SELECTION_DAY_1), "seed": 7},
        headers=headers,
    )
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["business_date"] == str(SELECTION_DAY_1)
    assert body["shift_id"] == 1
    assert body["selections_count"] == 2  # only day-1 calls

    duplicate = client.post(
        "/api/v1/selection-runs",
        json={"shift_id": 1, "business_date": str(SELECTION_DAY_1), "seed": 8},
        headers=headers,
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "SELECTION_ALREADY_RUN"

    second_day = client.post(
        "/api/v1/selection-runs",
        json={"shift_id": 1, "business_date": str(SELECTION_DAY_2), "seed": 9},
        headers=headers,
    )
    assert second_day.status_code == 201, second_day.text
    assert second_day.json()["business_date"] == str(SELECTION_DAY_2)
    assert second_day.json()["selections_count"] == 1  # only day-2 call
    assert second_day.json()["id"] != body["id"]

    runs = client.get("/api/v1/selection-runs?shift_id=1", headers=headers)
    assert runs.status_code == 200
    assert runs.json()["total"] == 2
    assert {r["business_date"] for r in runs.json()["items"]} == {
        str(SELECTION_DAY_1),
        str(SELECTION_DAY_2),
    }

    selections = client.get(
        f"/api/v1/selection-runs?shift_id=1&business_date={SELECTION_DAY_2}",
        headers=headers,
    )
    assert selections.json()["total"] == 1


def test_list_shift_calls_scoped_by_business_date(selection_env):
    _, db, _ = selection_env
    repo = SelectionRepository(db)
    assert [row[0] for row in repo.list_shift_calls(1, SELECTION_DAY_1)] == [1, 2]
    assert [row[0] for row in repo.list_shift_calls(1, SELECTION_DAY_2)] == [3]
    assert [row[0] for row in repo.list_shift_calls(2, SELECTION_DAY_1)] == []


def test_failed_run_is_retryable_same_day(selection_env):
    client, db, _ = selection_env
    headers = _headers(client)

    created = client.post(
        "/api/v1/selection-runs",
        json={"shift_id": 1, "business_date": str(SELECTION_DAY_1), "seed": 7},
        headers=headers,
    )
    assert created.status_code == 201
    run_id = created.json()["id"]

    from app.models.selection import CallSelection, SelectionRun

    run = db.get(SelectionRun, run_id)
    run.status = "failed"
    db.commit()

    retry = client.post(
        "/api/v1/selection-runs",
        json={"shift_id": 1, "business_date": str(SELECTION_DAY_1), "seed": 11},
        headers=headers,
    )
    assert retry.status_code == 201, retry.text
    retried = retry.json()
    assert retried["id"] == run_id  # retry in place, no duplicate row
    assert retried["random_seed"] == 11
    assert retried["status"] == "completed"
    assert retried["selections_count"] == 2

    from sqlalchemy import select

    from app.models.analysis_run import AnalysisRun

    selections = db.scalars(
        select(CallSelection).where(CallSelection.selection_run_id == run_id)
    ).all()
    assert len(selections) == 2
    assert {s.call_id for s in selections} == {1, 2}
    analysis_runs = db.scalars(
        select(AnalysisRun).where(
            AnalysisRun.call_selection_id.in_([s.id for s in selections])
        )
    ).all()
    assert len(analysis_runs) == 2  # old ones cascaded with cleared selections


def test_default_business_date_and_future_or_open_shift(selection_env, monkeypatch):
    client, _, _ = selection_env
    headers = _headers(client)
    import app.services.selection_service as svc

    # 17:00 Cairo on Dec 27 -> Shift 1 (08-16) already closed.
    monkeypatch.setattr(
        svc, "utc_now", lambda: datetime(2026, 12, 27, 15, 0, tzinfo=timezone.utc)
    )
    defaulted = client.post(
        "/api/v1/selection-runs", json={"shift_id": 1, "seed": 3}, headers=headers
    )
    assert defaulted.status_code == 201, defaulted.text
    assert defaulted.json()["business_date"] == str(SELECTION_DAY_1)

    future = client.post(
        "/api/v1/selection-runs",
        json={"shift_id": 1, "business_date": "2026-12-29"},
        headers=headers,
    )
    assert future.status_code == 422
    assert future.json()["error"]["code"] == "INVALID_BUSINESS_DATE"

    # 09:00 Cairo on Dec 27 -> Shift 1 still open.
    monkeypatch.setattr(
        svc, "utc_now", lambda: datetime(2026, 12, 27, 7, 0, tzinfo=timezone.utc)
    )
    too_early = client.post(
        "/api/v1/selection-runs",
        json={"shift_id": 1, "business_date": str(SELECTION_DAY_1)},
        headers=headers,
    )
    assert too_early.status_code == 422
    assert too_early.json()["error"]["code"] == "SHIFT_NOT_CLOSED"
