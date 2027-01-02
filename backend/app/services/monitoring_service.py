from sqlalchemy.orm import Session

from app.core.pipeline_stages import PIPELINE_STAGES
from app.core.time import utc_now
from app.repositories.monitoring_repository import MonitoringRepository
from app.schemas.analysis import CallCodeRef
from app.schemas.common import AgentInfo
from app.schemas.monitoring import (
    ActiveRunRead,
    ActivityLogRead,
    MonitoringSummaryRead,
    PipelineStageRead,
    QueueItemRead,
)


def list_pipeline_stages() -> list[PipelineStageRead]:
    """All code-defined pipeline stages in order, without database access."""
    return [
        PipelineStageRead(
            stage_key=stage.stage_key,
            name=stage.name,
            group=stage.group,
            description=stage.description,
            order=stage.order,
        )
        for stage in sorted(PIPELINE_STAGES, key=lambda s: s.order)
    ]


def _call_ref(call_id: int) -> CallCodeRef:
    return CallCodeRef(id=call_id, call_code=f"CALL-{call_id}")


def _agent_info(agent_id: int, full_name: str) -> AgentInfo:
    return AgentInfo.from_identity(agent_id, full_name)


class MonitoringService:
    def __init__(self, db: Session) -> None:
        self.repo = MonitoringRepository(db)

    def get_summary(self) -> MonitoringSummaryRead:
        counts = self.repo.status_counts()
        pending = counts.get("pending", 0)
        processing = counts.get("processing", 0)
        return MonitoringSummaryRead(
            total_in_queue=pending + processing,
            pending=pending,
            processing=processing,
            completed=counts.get("completed", 0),
            failed=counts.get("failed", 0),
            avg_processing_seconds=self.repo.average_processing_seconds(),
            avg_wait_seconds=self.repo.average_wait_seconds(utc_now()),
        )

    def get_active_run(self) -> ActiveRunRead | None:
        rows = self.repo.active_run(utc_now())
        if not rows:
            return None
        row = rows[0]
        progress = (
            100 * self.repo.completed_stage_count(row.run_id) / len(PIPELINE_STAGES)
        )
        return ActiveRunRead(
            id=row.run_id,
            call=_call_ref(row.call_id),
            agent=_agent_info(row.agent_id, row.agent_full_name),
            category=row.category,
            slot_type=row.slot_type,
            current_stage_key=row.current_stage_key,
            elapsed_seconds=int(row.elapsed_seconds),
            progress_percent=round(progress, 1),
        )

    def get_queue(self, *, limit: int) -> list[QueueItemRead]:
        return [
            QueueItemRead(
                position=position,
                call=_call_ref(row.call_id),
                agent=_agent_info(row.agent_id, row.agent_full_name),
                category=row.category,
                waiting_seconds=int(row.waiting_seconds),
                status=row.status,
            )
            for position, row in enumerate(self.repo.pending_queue(utc_now(), limit), 1)
        ]

    def get_activity_logs(
        self, *, analysis_run_id: int | None, limit: int
    ) -> list[ActivityLogRead]:
        return [
            ActivityLogRead(
                analysis_run_id=row.analysis_run_id,
                call=_call_ref(row.call_id),
                stage_key=row.stage_key,
                status=row.status,
                message=row.message,
                created_at=row.created_at,
            )
            for row in self.repo.activity_logs(analysis_run_id, limit)
        ]
