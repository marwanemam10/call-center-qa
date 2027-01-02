from datetime import datetime

from sqlalchemy.orm import Session

from app.core.dashboard_rules import (
    QUALITY_BUCKET_LABELS,
    bucket_label,
    bucket_windows,
    completion_rate,
    trend_for,
    window_bounds,
)
from app.core.time import utc_now
from app.repositories.call_repository import CallRepository
from app.repositories.dashboard_repository import DashboardRepository
from app.schemas.call import CallRead
from app.schemas.common import AgentInfo
from app.schemas.dashboard import (
    AnalysisTrendBucketRead,
    DashboardSummaryRead,
    EmployeeRankingRead,
    QualityBucketRead,
)
from app.services.call_service import to_call_read
from app.services.setting_service import SettingService


class DashboardService:
    def __init__(self, db: Session) -> None:
        self.repo = DashboardRepository(db)
        self.calls = CallRepository(db)
        self.setting_service = SettingService(db)

    def _threshold(self) -> float:
        return float(self.setting_service.get_settings().qc_score_threshold)

    def get_summary(self, period: str) -> DashboardSummaryRead:
        now = utc_now()
        current_start, _, previous_start, _ = window_bounds(now, period)
        stats = self.repo.period_stats(
            current_start=current_start,
            now=now,
            previous_start=previous_start,
            threshold=self._threshold(),
        )
        current = stats.get("current", {})
        previous = stats.get("previous", {})
        total_calls = int(current.get("total_calls") or 0)
        analyzed_calls = int(current.get("analyzed_calls") or 0)
        avg_score = current.get("avg_score")
        return DashboardSummaryRead(
            total_calls=total_calls,
            analyzed_calls=analyzed_calls,
            completion_rate=completion_rate(analyzed_calls, total_calls),
            pending_calls=int(current.get("pending_calls") or 0),
            processing_calls=int(current.get("processing_calls") or 0),
            avg_quality_score=round(float(avg_score), 1) if avg_score is not None else None,
            avg_quality_score_change=trend_for(
                previous.get("avg_score"), current.get("avg_score")
            ),
            low_score_calls=int(current.get("low_score_calls") or 0),
            total_calls_change=abs(
                total_calls - int(previous.get("total_calls") or 0)
            ),
        )

    def get_analysis_trend(self, period: str) -> list[AnalysisTrendBucketRead]:
        now = utc_now()
        buckets = bucket_windows(now, period)
        counts = self.repo.analysis_trend_counts(buckets)
        return [
            AnalysisTrendBucketRead(
                label=bucket_label(start, end, period),
                completed=counts.get(idx, (0, 0))[0],
                pending=counts.get(idx, (0, 0))[1],
            )
            for idx, (start, end) in enumerate(buckets)
        ]

    def get_quality_distribution(self, period: str) -> list[QualityBucketRead]:
        now = utc_now()
        current_start, _, _, _ = window_bounds(now, period)
        counts = self.repo.quality_distribution_counts(
            current_start=current_start, now=now
        )
        return [
            QualityBucketRead(label=label, count=counts.get(idx, 0))
            for idx, label in enumerate(QUALITY_BUCKET_LABELS)
        ]

    def get_employee_ranking(
        self, *, period: str, search: str | None, order: str, limit: int
    ) -> list[EmployeeRankingRead]:
        now = utc_now()
        current_start, _, previous_start, _ = window_bounds(now, period)
        rows = self.repo.employee_ranking_rows(
            current_start=current_start,
            now=now,
            previous_start=previous_start,
            search=search,
        )
        ordered = sorted(
            rows,
            key=lambda row: (
                row.avg_score if order == "asc" else -row.avg_score,
                row.id,
            ),
        )
        return [
            EmployeeRankingRead(
                rank=rank,
                agent=AgentInfo.from_identity(row.id, row.full_name),
                evaluated_calls=int(row.evaluated_calls),
                avg_score=round(float(row.avg_score), 1),
                trend=trend_for(row.previous_avg_score, row.avg_score),
            )
            for rank, row in enumerate(ordered[:limit], 1)
        ]

    def get_recent_activity(self, *, period: str, limit: int) -> list[CallRead]:
        now: datetime = utc_now()
        current_start, _, _, _ = window_bounds(now, period)
        calls = self.calls.list_recent_by_started_at(current_start, now, limit)
        context = self.calls.get_analysis_context([call.id for call in calls])
        return [
            to_call_read(call, *context.get(call.id, (None, None))) for call in calls
        ]
