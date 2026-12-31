from collections.abc import Sequence
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.models.analysis_run import AnalysisRun
from app.models.call import Call
from app.models.selection import CallSelection, SelectionRun
from app.models.shift import Shift
from app.models.ticket import Ticket, TicketSubcategory

# Run statuses that block a second run for the same shift.
# (Failed runs may be retried.)
BLOCKING_STATUSES = ("running", "completed")


class SelectionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- inputs for the rules --------------------------------------------
    def get_shift(self, shift_id: int) -> Shift | None:
        return self.db.get(Shift, shift_id)

    def list_shift_calls(
        self, shift_id: int, business_date: date
    ) -> Sequence[tuple]:
        """(call_id, agent_id, duration_seconds, is_complaint, avg_duration_min)"""
        stmt = (
            select(
                Call.id,
                Call.agent_id,
                Call.duration_seconds,
                Ticket.is_complaint,
                TicketSubcategory.avg_duration_min,
            )
            .join(Ticket, Call.ticket_id == Ticket.id)
            .join(TicketSubcategory, Ticket.subcategory_id == TicketSubcategory.id)
            .where(Call.shift_id == shift_id, Call.business_date == business_date)
            .order_by(Call.id)
        )
        return self.db.execute(stmt).all()

    # ---- runs --------------------------------------------------------------
    def find_blocking_run(
        self, shift_id: int, business_date: date
    ) -> SelectionRun | None:
        stmt = select(SelectionRun).where(
            SelectionRun.shift_id == shift_id,
            SelectionRun.business_date == business_date,
            SelectionRun.status.in_(BLOCKING_STATUSES),
        )
        return self.db.scalars(stmt).first()

    def find_failed_run(
        self, shift_id: int, business_date: date
    ) -> SelectionRun | None:
        """Reusable failed run for the same shift/date (retry in place)."""
        stmt = (
            select(SelectionRun)
            .where(
                SelectionRun.shift_id == shift_id,
                SelectionRun.business_date == business_date,
                SelectionRun.status == "failed",
            )
            .order_by(SelectionRun.id.desc())
        )
        return self.db.scalars(stmt).first()

    def add_run(self, run: SelectionRun) -> SelectionRun:
        self.db.add(run)
        self.db.flush()
        return run

    def clear_selections(self, run: SelectionRun) -> None:
        """Delete prior selections and their analysis runs for an in-place retry."""
        selection_ids = select(CallSelection.id).where(
            CallSelection.selection_run_id == run.id
        )
        self.db.execute(
            delete(AnalysisRun).where(AnalysisRun.call_selection_id.in_(selection_ids))
        )
        self.db.execute(
            delete(CallSelection).where(CallSelection.selection_run_id == run.id)
        )
        self.db.expire(run, ["call_selections"])

    def add_selections(self, selections: Sequence[CallSelection]) -> None:
        self.db.add_all(selections)
        self.db.flush()

    def add_analysis_runs(self, runs: Sequence[AnalysisRun]) -> None:
        self.db.add_all(runs)
        self.db.flush()

    def get_run_with_count(self, run_id: int) -> tuple[SelectionRun, int] | None:
        row = self.db.execute(self._runs_stmt().where(SelectionRun.id == run_id)).first()
        return (row[0], row[1]) if row else None

    def list_runs(
        self,
        *,
        shift_id: int | None,
        business_date: date | None,
        date_from: date | None,
        date_to: date | None,
        status: str | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[tuple], int]:
        stmt = self._runs_stmt()
        if shift_id is not None:
            stmt = stmt.where(SelectionRun.shift_id == shift_id)
        if business_date is not None:
            stmt = stmt.where(SelectionRun.business_date == business_date)
        if date_from is not None:
            stmt = stmt.where(SelectionRun.business_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(SelectionRun.business_date <= date_to)
        if status is not None:
            stmt = stmt.where(SelectionRun.status == status)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = self.db.execute(
            stmt.order_by(SelectionRun.started_at.desc(), SelectionRun.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return rows, total

    @staticmethod
    def _runs_stmt():
        return (
            select(SelectionRun, func.count(CallSelection.id))
            .outerjoin(CallSelection, CallSelection.selection_run_id == SelectionRun.id)
            .group_by(SelectionRun.id)
        )

    # ---- selections ----------------------------------------------------------
    def list_selections(
        self,
        *,
        selection_run_id: int | None,
        shift_id: int | None,
        business_date: date | None,
        date_from: date | None,
        date_to: date | None,
        agent_id: int | None,
        slot_type: str | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[CallSelection], int]:
        """Selections with `call` and `agent` eagerly loaded (no N+1 queries)."""
        stmt = select(CallSelection).join(
            SelectionRun, CallSelection.selection_run_id == SelectionRun.id
        )
        if selection_run_id is not None:
            stmt = stmt.where(CallSelection.selection_run_id == selection_run_id)
        if shift_id is not None:
            stmt = stmt.where(CallSelection.shift_id == shift_id)
        if business_date is not None:
            stmt = stmt.where(SelectionRun.business_date == business_date)
        if date_from is not None:
            stmt = stmt.where(SelectionRun.business_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(SelectionRun.business_date <= date_to)
        if agent_id is not None:
            stmt = stmt.where(CallSelection.agent_id == agent_id)
        if slot_type is not None:
            stmt = stmt.where(CallSelection.slot_type == slot_type)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = self.db.scalars(
            stmt.options(
                selectinload(CallSelection.call),
                selectinload(CallSelection.agent),
            )
            .order_by(CallSelection.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return rows, total