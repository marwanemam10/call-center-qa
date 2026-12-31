from datetime import datetime, time, timezone

import pytest
from sqlalchemy import select

from app.core.errors import ConflictError, ValidationError
from app.core.time import latest_closed_shift_date, shift_window_end
from app.models.analysis_run import AnalysisRun
from app.models.selection import CallSelection, SelectionRun
from app.services.selection_service import SelectionService
from tests.backend.conftest import SELECTION_DAY_1, SELECTION_DAY_2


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


def test_run_same_shift_on_different_business_dates_and_block_duplicate(selection_env):
    _, db, _ = selection_env
    service = SelectionService(db)

    first = service.run_for_shift(
        shift_id=1, business_date=SELECTION_DAY_1, seed=7
    )
    assert first.business_date == SELECTION_DAY_1
    assert first.shift_id == 1
    assert first.status == "completed"
    assert first.selections_count == 2  # only day-1 calls

    with pytest.raises(ConflictError) as exc_info:
        service.run_for_shift(shift_id=1, business_date=SELECTION_DAY_1, seed=8)
    assert exc_info.value.code == "SELECTION_ALREADY_RUN"

    second_day = service.run_for_shift(
        shift_id=1, business_date=SELECTION_DAY_2, seed=9
    )
    assert second_day.business_date == SELECTION_DAY_2
    assert second_day.selections_count == 1  # only day-2 call
    assert second_day.id != first.id

    runs = db.scalars(
        select(SelectionRun).where(SelectionRun.shift_id == 1)
    ).all()
    assert len(runs) == 2
    assert {run.business_date for run in runs} == {SELECTION_DAY_1, SELECTION_DAY_2}


def test_failed_run_is_retried_in_place_and_old_analysis_runs_are_cleared(selection_env):
    _, db, _ = selection_env
    service = SelectionService(db)

    created = service.run_for_shift(
        shift_id=1, business_date=SELECTION_DAY_1, seed=7
    )
    run = db.get(SelectionRun, created.id)
    assert run is not None
    run.status = "failed"
    db.commit()

    retried = service.run_for_shift(
        shift_id=1, business_date=SELECTION_DAY_1, seed=11
    )

    assert retried.id == created.id  # retry in place; no duplicate SelectionRun
    assert retried.random_seed == 11
    assert retried.status == "completed"
    assert retried.selections_count == 2

    selections = db.scalars(
        select(CallSelection).where(CallSelection.selection_run_id == created.id)
    ).all()
    assert len(selections) == 2
    assert {selection.call_id for selection in selections} == {1, 2}

    analysis_runs = db.scalars(
        select(AnalysisRun).where(
            AnalysisRun.call_selection_id.in_([selection.id for selection in selections])
        )
    ).all()
    # Exactly one fresh pending analysis run per retried selection remains.
    assert len(analysis_runs) == 2
    assert all(run.status == "pending" for run in analysis_runs)

    all_runs = db.scalars(
        select(SelectionRun).where(
            SelectionRun.shift_id == 1,
            SelectionRun.business_date == SELECTION_DAY_1,
        )
    ).all()
    assert len(all_runs) == 1


def test_default_business_date_is_latest_closed_shift(selection_env, monkeypatch):
    _, db, _ = selection_env
    import app.services.selection_service as selection_service_module

    # 17:00 Cairo on Dec 27 -> Shift 1 (08:00-16:00) has closed.
    monkeypatch.setattr(
        selection_service_module,
        "utc_now",
        lambda: datetime(2026, 12, 27, 15, 0, tzinfo=timezone.utc),
    )

    result = SelectionService(db).run_for_shift(shift_id=1, seed=3)
    assert result.business_date == SELECTION_DAY_1
    assert result.status == "completed"


def test_future_business_date_is_rejected(selection_env, monkeypatch):
    _, db, _ = selection_env
    import app.services.selection_service as selection_service_module

    # Freeze time on Dec 27 so Dec 29 is unambiguously a future business date.
    monkeypatch.setattr(
        selection_service_module,
        "utc_now",
        lambda: datetime(2026, 12, 27, 15, 0, tzinfo=timezone.utc),
    )

    with pytest.raises(ValidationError) as exc_info:
        SelectionService(db).run_for_shift(
            shift_id=1, business_date=SELECTION_DAY_2.replace(day=29), seed=1
        )
    assert exc_info.value.code == "INVALID_BUSINESS_DATE"


def test_open_shift_is_rejected(selection_env, monkeypatch):
    _, db, _ = selection_env
    import app.services.selection_service as selection_service_module

    # 09:00 Cairo on Dec 27 -> Shift 1 is still open.
    monkeypatch.setattr(
        selection_service_module,
        "utc_now",
        lambda: datetime(2026, 12, 27, 7, 0, tzinfo=timezone.utc),
    )

    with pytest.raises(ValidationError) as exc_info:
        SelectionService(db).run_for_shift(
            shift_id=1, business_date=SELECTION_DAY_1
        )
    assert exc_info.value.code == "SHIFT_NOT_CLOSED"


def test_nonexistent_shift_is_rejected(selection_env):
    _, db, _ = selection_env

    from app.core.errors import NotFoundError

    with pytest.raises(NotFoundError) as exc_info:
        SelectionService(db).run_for_shift(
            shift_id=999, business_date=SELECTION_DAY_1
        )
    assert exc_info.value.code == "SHIFT_NOT_FOUND"
