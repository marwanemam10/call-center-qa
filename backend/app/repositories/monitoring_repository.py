from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.analysis_run import AnalysisRun, PipelineStageEvent
from app.models.call import Call
from app.models.selection import CallSelection
from app.models.ticket import Ticket, TicketCategory, TicketSubcategory
from app.models.user import User
from app.repositories.analysis_repository import (
    epoch_seconds,
    latest_runs_subquery,
    nonnegative_elapsed,
)


class MonitoringRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    @property
    def dialect(self) -> str:
        return self.db.get_bind().dialect.name

    def status_counts(self) -> dict[str, int]:
        latest = latest_runs_subquery()
        stmt = (
            select(latest.c.status, func.count())
            .select_from(latest)
            .group_by(latest.c.status)
        )
        return dict(self.db.execute(stmt).all())

    def average_processing_seconds(self) -> float | None:
        latest = latest_runs_subquery()
        diff = (
            epoch_seconds(latest.c.finished_at, self.dialect)
            - epoch_seconds(latest.c.started_at, self.dialect)
        )
        value = self.db.scalar(
            select(func.avg(diff)).where(
                latest.c.status == "completed",
                latest.c.started_at.is_not(None),
                latest.c.finished_at.is_not(None),
            )
        )
        return round(float(value), 2) if value is not None else None

    def average_wait_seconds(self, now: datetime) -> float | None:
        latest = latest_runs_subquery()
        wait = nonnegative_elapsed(now, latest.c.created_at, self.dialect)
        value = self.db.scalar(
            select(func.avg(wait)).where(latest.c.status == "pending")
        )
        return round(float(value), 2) if value is not None else None

    def _run_rows(self, status: str, now: datetime, limit: int | None = None):
        latest = latest_runs_subquery()
        elapsed = nonnegative_elapsed(
            now, func.coalesce(latest.c.started_at, latest.c.created_at), self.dialect
        )
        waiting = nonnegative_elapsed(now, latest.c.created_at, self.dialect)
        stmt = (
            select(
                latest.c.id.label("run_id"),
                latest.c.status,
                latest.c.current_stage_key,
                elapsed.label("elapsed_seconds"),
                waiting.label("waiting_seconds"),
                Call.id.label("call_id"),
                User.id.label("agent_id"),
                User.full_name.label("agent_full_name"),
                TicketCategory.name.label("category"),
                CallSelection.slot_type,
            )
            .select_from(latest)
            .join(CallSelection, latest.c.call_selection_id == CallSelection.id)
            .join(Call, CallSelection.call_id == Call.id)
            .join(User, CallSelection.agent_id == User.id)
            .join(Ticket, Call.ticket_id == Ticket.id)
            .join(TicketSubcategory, Ticket.subcategory_id == TicketSubcategory.id)
            .join(TicketCategory, TicketSubcategory.category_id == TicketCategory.id)
            .where(latest.c.status == status)
            .order_by(latest.c.created_at.asc(), latest.c.id.asc())
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        return self.db.execute(stmt).all()

    def active_run(self, now: datetime):
        return self._run_rows("processing", now, limit=1)

    def pending_queue(self, now: datetime, limit: int):
        return self._run_rows("pending", now, limit=limit)

    def completed_stage_count(self, run_id: int) -> int:
        """Distinct stages whose latest event for `run_id` is completed."""
        ranked = (
            select(
                PipelineStageEvent.stage_key,
                PipelineStageEvent.status,
                func.row_number()
                .over(
                    partition_by=PipelineStageEvent.stage_key,
                    order_by=(
                        PipelineStageEvent.created_at.desc(),
                        PipelineStageEvent.id.desc(),
                    ),
                )
                .label("rn"),
            )
            .where(PipelineStageEvent.analysis_run_id == run_id)
            .subquery()
        )
        value = self.db.scalar(
            select(func.count())
            .select_from(ranked)
            .where(ranked.c.rn == 1, ranked.c.status == "completed")
        )
        return value or 0

    def activity_logs(
        self, analysis_run_id: int | None, limit: int
    ) -> Sequence:
        stmt = (
            select(
                PipelineStageEvent.analysis_run_id,
                PipelineStageEvent.stage_key,
                PipelineStageEvent.status,
                PipelineStageEvent.message,
                PipelineStageEvent.created_at,
                Call.id.label("call_id"),
            )
            .join(AnalysisRun, PipelineStageEvent.analysis_run_id == AnalysisRun.id)
            .join(CallSelection, AnalysisRun.call_selection_id == CallSelection.id)
            .join(Call, CallSelection.call_id == Call.id)
            .order_by(PipelineStageEvent.created_at.desc(), PipelineStageEvent.id.desc())
            .limit(limit)
        )
        if analysis_run_id is not None:
            stmt = stmt.where(PipelineStageEvent.analysis_run_id == analysis_run_id)
        return self.db.execute(stmt).all()
