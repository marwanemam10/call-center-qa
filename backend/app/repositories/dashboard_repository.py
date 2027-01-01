from datetime import datetime

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.core.dashboard_rules import QUALITY_MIN_BOUNDS
from app.models.evaluation import EvaluationScore
from app.models.selection import CallSelection
from app.models.user import User
from app.repositories.analysis_repository import latest_runs_subquery
from app.repositories.user_repository import parse_employee_code


class DashboardRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def period_stats(
        self,
        *,
        current_start: datetime,
        now: datetime,
        previous_start: datetime,
        threshold: float,
    ) -> dict[str, dict[str, float | int | None]]:
        """Aggregate current/previous window stats in one grouped SQL query."""
        latest = latest_runs_subquery()
        window = case(
            (
                and_(latest.c.created_at >= current_start, latest.c.created_at < now),
                "current",
            ),
            (
                and_(
                    latest.c.created_at >= previous_start,
                    latest.c.created_at < current_start,
                ),
                "previous",
            ),
            else_=None,
        )
        stmt = (
            select(
                window.label("window"),
                func.count().label("total_calls"),
                func.sum(case((latest.c.status == "completed", 1), else_=0)).label(
                    "analyzed_calls"
                ),
                func.sum(case((latest.c.status == "pending", 1), else_=0)).label(
                    "pending_calls"
                ),
                func.sum(case((latest.c.status == "processing", 1), else_=0)).label(
                    "processing_calls"
                ),
                func.avg(EvaluationScore.total_score).label("avg_score"),
                func.sum(
                    case(
                        (
                            and_(
                                EvaluationScore.total_score.is_not(None),
                                EvaluationScore.total_score < threshold,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ).label("low_score_calls"),
            )
            .select_from(latest)
            .outerjoin(EvaluationScore, EvaluationScore.analysis_run_id == latest.c.id)
            .where(window.is_not(None))
            .group_by(window)
        )
        return {row.window: dict(row._mapping) for row in self.db.execute(stmt)}

    def analysis_trend_counts(
        self, buckets: list[tuple[datetime, datetime]]
    ) -> dict[int, tuple[int, int]]:
        """Bucket index -> (completed, pending) for latest runs in the current window."""
        latest = latest_runs_subquery()
        bucket_expr = case(
            *[
                (and_(latest.c.created_at >= start, latest.c.created_at < end), idx)
                for idx, (start, end) in enumerate(buckets)
            ],
            else_=None,
        )
        stmt = (
            select(
                bucket_expr.label("bucket"),
                func.sum(case((latest.c.status == "completed", 1), else_=0)).label(
                    "completed"
                ),
                func.sum(case((latest.c.status == "pending", 1), else_=0)).label(
                    "pending"
                ),
            )
            .select_from(latest)
            .where(bucket_expr.is_not(None))
            .group_by(bucket_expr)
        )
        return {
            row.bucket: (int(row.completed), int(row.pending))
            for row in self.db.execute(stmt)
        }

    def quality_distribution_counts(
        self, *, current_start: datetime, now: datetime
    ) -> dict[int, int]:
        """Score bucket index -> count for evaluated latest runs in the current window."""
        latest = latest_runs_subquery()
        score = EvaluationScore.total_score
        bucket_expr = case(
            *[(score >= minimum, idx) for idx, minimum in enumerate(QUALITY_MIN_BOUNDS)],
            else_=len(QUALITY_MIN_BOUNDS),
        )
        stmt = (
            select(bucket_expr.label("bucket"), func.count().label("count"))
            .select_from(latest)
            .join(EvaluationScore, EvaluationScore.analysis_run_id == latest.c.id)
            .where(
                latest.c.created_at >= current_start,
                latest.c.created_at < now,
            )
            .group_by(bucket_expr)
        )
        return {row.bucket: int(row.count) for row in self.db.execute(stmt)}

    def employee_ranking_rows(
        self,
        *,
        current_start: datetime,
        now: datetime,
        previous_start: datetime,
        search: str | None,
    ):
        """Per-agent evaluated call count and current/previous average scores."""
        latest = latest_runs_subquery()
        in_current = and_(
            latest.c.created_at >= current_start, latest.c.created_at < now
        )
        in_previous = and_(
            latest.c.created_at >= previous_start,
            latest.c.created_at < current_start,
        )
        evaluated_calls = func.sum(case((in_current, 1), else_=0))
        stmt = (
            select(
                User.id,
                User.full_name,
                evaluated_calls.label("evaluated_calls"),
                func.avg(case((in_current, EvaluationScore.total_score))).label(
                    "avg_score"
                ),
                func.avg(case((in_previous, EvaluationScore.total_score))).label(
                    "previous_avg_score"
                ),
            )
            .select_from(latest)
            .join(CallSelection, latest.c.call_selection_id == CallSelection.id)
            .join(User, CallSelection.agent_id == User.id)
            .join(EvaluationScore, EvaluationScore.analysis_run_id == latest.c.id)
            .where(or_(in_current, in_previous))
            .group_by(User.id, User.full_name)
            .having(evaluated_calls > 0)
        )
        if search and search.strip():
            term = search.strip()
            employee_id = parse_employee_code(term)
            if employee_id is not None:
                stmt = stmt.where(User.id == employee_id)
            else:
                stmt = stmt.where(User.full_name.ilike(f"%{term}%"))
        return self.db.execute(stmt).all()
