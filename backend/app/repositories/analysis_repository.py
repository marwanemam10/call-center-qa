from collections.abc import Sequence
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import DateTime, Float, case, cast, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.time import get_business_tz
from app.models.analysis_run import AnalysisRun, PipelineStageEvent
from app.models.evaluation import KPIScore
from app.models.selection import CallSelection


def latest_runs_subquery():
    """Latest run (highest attempt, then highest id) per call selection."""
    ranked = (
        select(
            AnalysisRun.id,
            AnalysisRun.call_selection_id,
            AnalysisRun.status,
            AnalysisRun.current_stage_key,
            AnalysisRun.created_at,
            AnalysisRun.started_at,
            AnalysisRun.finished_at,
            func.row_number()
            .over(
                partition_by=AnalysisRun.call_selection_id,
                order_by=(AnalysisRun.attempt.desc(), AnalysisRun.id.desc()),
            )
            .label("rn"),
        )
        .subquery()
    )
    return select(ranked).where(ranked.c.rn == 1).subquery()


def epoch_seconds(column, dialect_name: str):
    """Unix epoch seconds of a UTC DateTime column (SQLite and PostgreSQL)."""
    if dialect_name == "sqlite":
        return func.strftime("%s", column).cast(Float)
    return func.extract("epoch", column)


def epoch_now(now: datetime, dialect_name: str):
    """Unix epoch seconds of a UTC `now` value (SQLite and PostgreSQL)."""
    if dialect_name == "sqlite":
        return func.strftime("%s", now.strftime("%Y-%m-%d %H:%M:%S.%f")).cast(Float)
    return func.extract("epoch", now)


def nonnegative_elapsed(now: datetime, column, dialect_name: str):
    """Elapsed seconds since `column` (clamped at 0), portable across SQLite/Postgres."""
    diff = epoch_now(now, dialect_name) - epoch_seconds(column, dialect_name)
    return case((diff >= 0, diff), else_=0)


def _run_detail_options():
    return (
        joinedload(AnalysisRun.call_selection),
        joinedload(AnalysisRun.compliance_result),
        joinedload(AnalysisRun.ticket_validation_result),
        joinedload(AnalysisRun.sentiment_result),
        joinedload(AnalysisRun.supervisor_result),
        joinedload(AnalysisRun.evaluation_score),
        selectinload(AnalysisRun.kpi_scores).joinedload(KPIScore.kpi),
        joinedload(AnalysisRun.qc_review),
    )


class AnalysisRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_run(self, run_id: int) -> AnalysisRun | None:
        stmt = (
            select(AnalysisRun)
            .options(*_run_detail_options())
            .where(AnalysisRun.id == run_id)
        )
        return self.db.scalars(stmt).first()

    def get_latest_run_for_call(self, call_id: int) -> AnalysisRun | None:
        """Latest analysis run (highest attempt) across the call's selections."""
        stmt = (
            select(AnalysisRun)
            .join(CallSelection, AnalysisRun.call_selection_id == CallSelection.id)
            .options(*_run_detail_options())
            .where(CallSelection.call_id == call_id)
            .order_by(
                CallSelection.id.desc(),
                AnalysisRun.attempt.desc(),
                AnalysisRun.id.desc(),
            )
            .limit(1)
        )
        return self.db.scalars(stmt).first()

    def list_runs(
        self,
        *,
        status: str | None,
        call_id: int | None,
        agent_id: int | None,
        date_from: date | None,
        date_to: date | None,
        sort: str,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[AnalysisRun], int]:
        stmt = select(AnalysisRun).join(
            CallSelection, AnalysisRun.call_selection_id == CallSelection.id
        )
        if status is not None:
            stmt = stmt.where(AnalysisRun.status == status)
        if call_id is not None:
            stmt = stmt.where(CallSelection.call_id == call_id)
        if agent_id is not None:
            stmt = stmt.where(CallSelection.agent_id == agent_id)

        # README 1.2: date_from/date_to are inclusive calendar dates in business tz.
        tz = get_business_tz()
        if date_from is not None:
            start_local = datetime.combine(date_from, time.min, tzinfo=tz)
            stmt = stmt.where(AnalysisRun.created_at >= start_local.astimezone(timezone.utc))
        if date_to is not None:
            end_local = datetime.combine(
                date_to + timedelta(days=1), time.min, tzinfo=tz
            )
            stmt = stmt.where(AnalysisRun.created_at < end_local.astimezone(timezone.utc))

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        order = (
            AnalysisRun.created_at.asc()
            if sort == "created_at"
            else AnalysisRun.created_at.desc()
        )
        tiebreak = (
            AnalysisRun.id.asc() if sort == "created_at" else AnalysisRun.id.desc()
        )
        items = (
            self.db.scalars(
                stmt.options(
                    joinedload(AnalysisRun.call_selection).joinedload(
                        CallSelection.agent
                    ),
                    joinedload(AnalysisRun.evaluation_score),
                )
                .order_by(order, tiebreak)
                .offset(offset)
                .limit(limit)
            )
            .unique()
            .all()
        )
        return items, total

    def list_stage_events(
        self, run_id: int
    ) -> Sequence[PipelineStageEvent]:
        stmt = (
            select(PipelineStageEvent)
            .where(PipelineStageEvent.analysis_run_id == run_id)
            .order_by(
                PipelineStageEvent.created_at.asc(),
                PipelineStageEvent.id.asc(),
            )
        )
        return self.db.scalars(stmt).all()
