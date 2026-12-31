from datetime import date
from typing import get_args

from sqlalchemy.orm import Session

from app.api.deps import Pagination
from app.core.errors import NotFoundError, ValidationError
from app.core.pipeline_stages import (
    STAGE_WAITING,
    PIPELINE_STAGES,
)
from app.models.analysis_run import AnalysisRun
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.call_repository import CallRepository
from app.schemas.analysis import (
    AnalysisResultsBlock,
    AnalysisRunListItem,
    AnalysisRunRead,
    AnalysisRunStatusLiteral,
    CallCodeRef,
    ComplianceResultRead,
    EvaluationScoresBlock,
    KPIScoreRead,
    PipelineStageStatusRead,
    QCReviewRef,
    SentimentResultRead,
    SupervisorResultRead,
    TicketValidationResultRead,
)
from app.schemas.call import AgentSummary
from app.schemas.common import Page
from app.services.ticket_service import enum_str

RUN_STATUSES = frozenset(get_args(AnalysisRunStatusLiteral))
SORTABLE_FIELDS = frozenset({"created_at", "-created_at"})


def _to_run_read(run: AnalysisRun) -> AnalysisRunRead:
    compliance = run.compliance_result
    ticket_validation = run.ticket_validation_result
    sentiment = run.sentiment_result
    supervisor = run.supervisor_result
    score = run.evaluation_score

    scores = None
    if score is not None:
        kpis = sorted(run.kpi_scores or [], key=lambda k: k.kpi_id)
        scores = EvaluationScoresBlock(
            total_score=float(score.total_score),
            kpis=[
                KPIScoreRead(
                    kpi_id=k.kpi_id,
                    name=k.kpi.name if k.kpi is not None else "",
                    score=float(k.score),
                    weight_used=float(k.weight_used),
                )
                for k in kpis
            ],
        )

    call_id = run.call_selection.call_id
    return AnalysisRunRead(
        id=run.id,
        call=CallCodeRef(id=call_id, call_code=f"CALL-{call_id}"),
        attempt=run.attempt,
        status=enum_str(run.status),
        current_stage_key=run.current_stage_key,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        error_type=run.error_type,
        error_message=run.error_message,
        results=AnalysisResultsBlock(
            compliance=(
                ComplianceResultRead(
                    is_compliant=compliance.is_compliant,
                    explanation=compliance.explanation,
                )
                if compliance is not None
                else None
            ),
            
            ticket_validation=(
                TicketValidationResultRead(
                    status=enum_str(ticket_validation.status),
                    details=ticket_validation.details,
                    explanation=ticket_validation.explanation,
                )
                if ticket_validation is not None
                else None
            ),

            sentiment=(
                SentimentResultRead(
                    sentiment=enum_str(sentiment.sentiment),
                    customer_satisfied=sentiment.customer_satisfied,
                    complaint_detected=sentiment.complaint_detected,
                    complaint_summary=sentiment.complaint_summary,
                    explanation=sentiment.explanation,
                )
                if sentiment is not None
                else None
            ),
            supervisor=(
                SupervisorResultRead(
                    final_explanation=supervisor.final_explanation,
                )
                if supervisor is not None
                else None
            ),
        ),
        scores=scores,
        qc_review=(
            QCReviewRef(id=run.qc_review.id, status=enum_str(run.qc_review.status))
            if run.qc_review is not None
            else None
        ),
    )


def _to_run_list_item(run: AnalysisRun) -> AnalysisRunListItem:
    selection = run.call_selection
    agent = selection.agent
    score = run.evaluation_score
    return AnalysisRunListItem(
        id=run.id,
        call=CallCodeRef(
            id=selection.call_id, call_code=f"CALL-{selection.call_id}"
        ),
        agent=AgentSummary(
            id=agent.id if agent is not None else selection.agent_id,
            full_name=agent.full_name if agent is not None else "",
        ),
        attempt=run.attempt,
        status=enum_str(run.status),
        current_stage_key=run.current_stage_key,
        total_score=float(score.total_score) if score is not None else None,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        error_type=run.error_type,
        error_message=run.error_message,
    )


class AnalysisService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AnalysisRepository(db)
        self.calls = CallRepository(db)

    def _get_run_or_404(self, run_id: int) -> AnalysisRun:
        run = self.repo.get_run(run_id)
        if run is None:
            raise NotFoundError(
                f"Analysis run {run_id} does not exist.",
                code="ANALYSIS_RUN_NOT_FOUND",
            )
        return run

    def list_runs(
        self,
        *,
        status: str | None,
        call_id: int | None,
        agent_id: int | None,
        date_from: date | None,
        date_to: date | None,
        sort: str | None,
        pagination: Pagination,
    ) -> Page[AnalysisRunListItem]:
        if status is not None and status not in RUN_STATUSES:
            raise ValidationError(
                f"Unsupported analysis run status: {status}",
                details={"status": sorted(RUN_STATUSES)},
            )
        if date_from and date_to and date_from > date_to:
            raise ValidationError(
                "date_from must be on or before date_to.", code="INVALID_DATE_RANGE"
            )
        effective_sort = sort or "-created_at"
        if effective_sort not in SORTABLE_FIELDS:
            raise ValidationError(
                f"Unsupported sort field: {effective_sort}",
                details={"sort": sorted(SORTABLE_FIELDS)},
            )

        rows, total = self.repo.list_runs(
            status=status,
            call_id=call_id,
            agent_id=agent_id,
            date_from=date_from,
            date_to=date_to,
            sort=effective_sort,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        return Page.create(
            [_to_run_list_item(r) for r in rows],
            total,
            pagination.page,
            pagination.page_size,
        )

    def get_run(self, run_id: int) -> AnalysisRunRead:
        return _to_run_read(self._get_run_or_404(run_id))

    def get_call_analysis(self, call_id: int) -> AnalysisRunRead:
        """Latest run for a call. 404 when the call is missing or was not sampled."""
        run = self.repo.get_latest_run_for_call(call_id)
        if run is not None:
            return _to_run_read(run)
        if self.calls.get(call_id) is None:
            raise NotFoundError(
                f"Call {call_id} does not exist.", code="CALL_NOT_FOUND"
            )
        raise NotFoundError(
            f"Call {call_id} was not sampled for analysis.",
            code="CALL_NOT_SAMPLED",
        )

    def get_run_stages(self, run_id: int) -> list[PipelineStageStatusRead]:
        self._get_run_or_404(run_id)
        events = self.repo.list_stage_events(run_id)
        by_key: dict[str, list] = {}
        for ev in events:
            by_key.setdefault(ev.stage_key, []).append(ev)

        stages: list[PipelineStageStatusRead] = []
        for definition in PIPELINE_STAGES:
            evs = by_key.get(definition.stage_key, [])
            if not evs:
                stages.append(
                    PipelineStageStatusRead(
                        stage_key=definition.stage_key,
                        name=definition.name,
                        group=definition.group,
                        status=STAGE_WAITING,
                        started_at=None,
                        finished_at=None,
                        error_type=None,
                        message=None,
                    )
                )
                continue
            latest = evs[-1]
            started_at = next(
                (e.started_at for e in evs if e.started_at is not None), None
            )
            stages.append(
                PipelineStageStatusRead(
                    stage_key=definition.stage_key,
                    name=definition.name,
                    group=definition.group,
                    status=enum_str(latest.status),
                    started_at=started_at,
                    finished_at=latest.finished_at,
                    error_type=latest.error_type,
                    message=latest.message,
                )
            )
        return stages
