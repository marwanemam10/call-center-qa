"""Selection use cases. The slot rules themselves live in selection_rules.py."""

import secrets
from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.api.deps import Pagination
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.time import (
    get_business_date,
    latest_closed_shift_date,
    shift_window_end,
    to_business_tz,
    utc_now,
)
from app.models.analysis_run import AnalysisRun
from app.models.selection import CallSelection, SelectionRun
from app.repositories.selection_repository import SelectionRepository
from app.schemas.call import AgentSummary
from app.schemas.common import Page
from app.schemas.selection import SelectionRead, SelectionRunRead
from app.services.selection_rules import CallCandidate, agent_rng, select_slots
from app.services.ticket_service import enum_str

# If your status columns are Enums, replace these with your enum members.
RUN_RUNNING = "running"
RUN_COMPLETED = "completed"


def to_run_read(run: SelectionRun, selections_count: int) -> SelectionRunRead:
    return SelectionRunRead(
        id=run.id,
        shift_id=run.shift_id,
        business_date=run.business_date,
        random_seed=run.random_seed,
        status=enum_str(run.status),
        started_at=run.started_at,
        finished_at=run.finished_at,
        selections_count=selections_count,
    )


class SelectionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = SelectionRepository(db)

    # ---- run selection for one shift -----------------------------------------
    def run_for_shift(
        self,
        shift_id: int,
        seed: int | None = None,
        business_date: date | None = None,
    ) -> SelectionRunRead:
        shift = self.repo.get_shift(shift_id)
        if shift is None:
            raise NotFoundError(f"Shift {shift_id} does not exist.", code="SHIFT_NOT_FOUND")

        now = utc_now()
        if business_date is None:
            business_date = latest_closed_shift_date(shift.start_at, shift.end_at, now)
            if business_date is None:
                raise ValidationError(
                    "No closed instance of this shift is available yet.",
                    code="SHIFT_NOT_CLOSED",
                )
        else:
            if business_date > get_business_date(now):
                raise ValidationError(
                    "Selection cannot run for a future business date.",
                    code="INVALID_BUSINESS_DATE",
                )
            if shift_window_end(
                business_date, shift.start_at, shift.end_at
            ) > to_business_tz(now):
                raise ValidationError(
                    "Selection can only run after the shift's daily time window has closed.",
                    code="SHIFT_NOT_CLOSED",
                )

        if self.repo.find_blocking_run(shift_id, business_date) is not None:
            raise ConflictError(
                f"Selection already ran for shift {shift_id} on {business_date}.",
                code="SELECTION_ALREADY_RUN",
            )

        seed = seed if seed is not None else secrets.randbelow(2**31)

        # Group the shift's calls for this business date by agent and compute ratios.
        # avg_duration_min is stored in minutes; duration is in seconds.
        by_agent: dict[int, list[CallCandidate]] = defaultdict(list)
        for call_id, agent_id, duration, is_complaint, avg in self.repo.list_shift_calls(
            shift_id, business_date
        ):
            avg_seconds = float(avg) * 60 if avg is not None else 0.0
            ratio = round(duration / avg_seconds, 4) if avg_seconds > 0 else 1.0
            by_agent[agent_id].append(CallCandidate(call_id, bool(is_complaint), ratio))

        try:
            failed_run = self.repo.find_failed_run(shift_id, business_date)
            if failed_run is not None:
                # Retry in place: clear prior selections (and their analysis runs)
                # so `shift_agent_call` stays clean and no active duplicate is created.
                self.repo.clear_selections(failed_run)
                run = failed_run
                run.random_seed = seed
                run.status = RUN_RUNNING
                run.started_at = now
                run.finished_at = None
            else:
                run = self.repo.add_run(
                    SelectionRun(
                        shift_id=shift_id,
                        business_date=business_date,
                        random_seed=seed,
                        status=RUN_RUNNING,
                        started_at=now,
                    )
                )
            selections: list[CallSelection] = []
            for agent_id, candidates in by_agent.items():
                for pick in select_slots(candidates, agent_rng(seed, agent_id)):
                    selections.append(
                        CallSelection(
                            selection_run_id=run.id,
                            call_id=pick.candidate.call_id,
                            agent_id=agent_id,
                            shift_id=shift_id,
                            slot_type=pick.slot_type,
                            duration_ratio=pick.candidate.duration_ratio,
                        )
                    )
            self.repo.add_selections(selections)
            # README 5: each selection gets an initial pending analysis run.
            self.repo.add_analysis_runs(
                [
                    AnalysisRun(
                        call_selection_id=sel.id,
                        attempt=1,
                        status="pending",
                    )
                    for sel in selections
                ]
            )

            run.status = RUN_COMPLETED
            run.finished_at = utc_now()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return to_run_read(run, len(selections))

    # ---- reads -------------------------------------------------------------------
    def get_run(self, run_id: int) -> SelectionRunRead:
        found = self.repo.get_run_with_count(run_id)
        if found is None:
            raise NotFoundError(
                f"Selection run {run_id} does not exist.", code="SELECTION_RUN_NOT_FOUND"
            )
        return to_run_read(*found)

    def list_runs(
        self,
        *,
        shift_id: int | None,
        business_date: date | None,
        status: str | None,
        pagination: Pagination,
    ) -> Page[SelectionRunRead]:
        rows, total = self.repo.list_runs(
            shift_id=shift_id,
            business_date=business_date,
            status=status,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        return Page.create(
            [to_run_read(run, count) for run, count in rows],
            total,
            pagination.page,
            pagination.page_size,
        )

    def list_selections(
        self,
        *,
        run_id: int | None,
        shift_id: int | None,
        business_date: date | None,
        agent_id: int | None,
        slot_type: str | None,
        pagination: Pagination,
    ) -> Page[SelectionRead]:
        rows, total = self.repo.list_selections(
            run_id=run_id,
            shift_id=shift_id,
            business_date=business_date,
            agent_id=agent_id,
            slot_type=slot_type,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        items = [
            SelectionRead(
                id=sel.id,
                selection_run_id=sel.selection_run_id,
                call_id=sel.call_id,
                agent=AgentSummary(id=agent_pk, full_name=full_name),
                shift_id=sel.shift_id,
                slot_type=enum_str(sel.slot_type),
                duration_ratio=sel.duration_ratio,
            )
            for sel, agent_pk, full_name in rows
        ]
        return Page.create(items, total, pagination.page, pagination.page_size)