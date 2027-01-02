"""QC review service (Phase 3)."""

from datetime import date
from typing import get_args

from sqlalchemy.orm import Session

from app.api.deps import Pagination
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.time import utc_now
from app.models.evaluation import QCReview
from app.repositories.qc_repository import QCRepository
from app.schemas.analysis import (
    AnalysisResultsBlock,
    ComplianceResultRead,
    EvaluationScoresBlock,
    KPIScoreRead,
    SentimentResultRead,
    SupervisorResultRead,
    TicketValidationResultRead,
)
from app.schemas.common import Page
from app.schemas.qc import (
    QCCallSummary,
    QCCompleteRequest,
    QCReviewActionResponse,
    QCReviewDetail,
    QCReviewListItem,
    QCReviewerSummary,
    QCSummaryRead,
    QCTicketSummary,
    QCStatusFilterLiteral,
    QCSortLiteral,
)
from app.services.ticket_service import enum_str
from app.schemas.common import AgentInfo

VALID_STATUSES = set(get_args(QCStatusFilterLiteral))
VALID_SORTS = set(get_args(QCSortLiteral))
OPEN_STATUSES = {"pending_review", "under_review"}


def _reviewer_summary(user) -> QCReviewerSummary | None:
    if user is None:
        return None
    return QCReviewerSummary(id=user.id, full_name=user.full_name)


def _call_summary(call) -> QCCallSummary:
    return QCCallSummary(
        id=call.id,
        call_code=f"CALL-{call.id}",
        started_at=call.started_at,
        business_date=call.business_date,
        duration_seconds=call.duration_seconds,
    )


def _ticket_summary(ticket) -> QCTicketSummary:
    sub = ticket.subcategory
    return QCTicketSummary(
        id=ticket.id,
        ticket_code=f"TKT-{ticket.id}",
        category=sub.category.name,
        subcategory=sub.name,
        is_complaint=ticket.is_complaint,
    )


def _results_block(run) -> AnalysisResultsBlock:
    compliance = run.compliance_result
    ticket_validation = run.ticket_validation_result
    sentiment = run.sentiment_result
    supervisor = run.supervisor_result
    return AnalysisResultsBlock(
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
            SupervisorResultRead(final_explanation=supervisor.final_explanation)
            if supervisor is not None
            else None
        ),
    )


def _scores_block(run) -> EvaluationScoresBlock | None:
    score = run.evaluation_score
    if score is None:
        return None
    kpis = sorted(run.kpi_scores or [], key=lambda k: k.kpi_id)
    return EvaluationScoresBlock(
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


def _to_list_item(review: QCReview) -> QCReviewListItem:
    run = review.analysis_run
    selection = run.call_selection
    call = selection.call
    score = run.evaluation_score
    return QCReviewListItem(
        id=review.id,
        status=enum_str(review.status),
        call=_call_summary(call),
        agent=(
            AgentInfo.from_user(selection.agent)
            if selection.agent is not None
            else AgentInfo.from_identity(selection.agent_id, "")
        ),
        ticket=_ticket_summary(call.ticket),
        total_score=float(score.total_score) if score is not None else None,
        reviewer=_reviewer_summary(review.reviewer),
        created_at=review.created_at,
        reviewed_at=review.reviewed_at,
    )


def _to_detail(review: QCReview) -> QCReviewDetail:
    run = review.analysis_run
    selection = run.call_selection
    call = selection.call
    return QCReviewDetail(
        id=review.id,
        status=enum_str(review.status),
        analysis_run_id=run.id,
        call=_call_summary(call),
        agent=(
            AgentInfo.from_user(selection.agent)
            if selection.agent is not None
            else AgentInfo.from_identity(selection.agent_id, "")
        ),
        ticket=_ticket_summary(call.ticket),
        results=_results_block(run),
        scores=_scores_block(run),
        review_notes=review.review_notes,
        reviewer=_reviewer_summary(review.reviewer),
        created_at=review.created_at,
        reviewed_at=review.reviewed_at,
    )


def _to_action_response(review: QCReview) -> QCReviewActionResponse:
    return QCReviewActionResponse(
        id=review.id,
        status=enum_str(review.status),
        reviewer=_reviewer_summary(review.reviewer),
        review_notes=review.review_notes,
        reviewed_at=review.reviewed_at,
    )


class QCService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = QCRepository(db)

    def get_summary(self) -> QCSummaryRead:
        return QCSummaryRead(**self.repo.get_summary())

    def list_reviews(
        self,
        *,
        status: str | None,
        call_search: str | None,
        agent: str | None,
        ticket_search: str | None,
        category_id: int | None,
        date_from: date | None,
        date_to: date | None,
        sort: str | None,
        pagination: Pagination,
    ) -> Page[QCReviewListItem]:
        effective_status = status or "open"
        if effective_status not in VALID_STATUSES:
            raise ValidationError(
                f"Unsupported status filter: {effective_status}",
                details={"status": sorted(VALID_STATUSES)},
            )
        if date_from and date_to and date_from > date_to:
            raise ValidationError(
                "date_from must be on or before date_to.", code="INVALID_DATE_RANGE"
            )
        effective_sort = sort or "-created_at"
        if effective_sort not in VALID_SORTS:
            raise ValidationError(
                f"Unsupported sort field: {effective_sort}",
                details={"sort": sorted(VALID_SORTS)},
            )

        rows, total = self.repo.list_reviews(
            status=effective_status,
            call_search=call_search,
            agent=agent,
            ticket_search=ticket_search,
            category_id=category_id,
            date_from=date_from,
            date_to=date_to,
            sort=effective_sort,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        return Page.create(
            [_to_list_item(r) for r in rows],
            total,
            pagination.page,
            pagination.page_size,
        )

    def get_review(self, review_id: int) -> QCReviewDetail:
        review = self.repo.get_review(review_id)
        if review is None:
            raise NotFoundError(
                f"QC review {review_id} does not exist.", code="QC_REVIEW_NOT_FOUND"
            )
        return _to_detail(review)

    def _load_after_mutation(self, review_id: int) -> QCReview:
        review = self.repo.get_review(review_id)
        if review is None:
            raise NotFoundError(
                f"QC review {review_id} does not exist.", code="QC_REVIEW_NOT_FOUND"
            )
        return review

    def start_review(
        self, review_id: int, *, reviewer_id: int
    ) -> QCReviewActionResponse:
        updated = self.repo.start_review(review_id, reviewer_id)
        if updated == 1:
            self.db.commit()
            self.db.expire_all()
            return _to_action_response(self._load_after_mutation(review_id))

        self.db.rollback()
        existing = self.repo.get_review_for_update(review_id)
        if existing is None:
            raise NotFoundError(
                f"QC review {review_id} does not exist.", code="QC_REVIEW_NOT_FOUND"
            )
        raise ConflictError(
            f"QC review {review_id} cannot be started from status '{enum_str(existing.status)}'.",
            code="INVALID_STATE_TRANSITION",
            details={"current_status": enum_str(existing.status), "action": "start"},
        )

    def complete_review(
        self,
        review_id: int,
        *,
        reviewer_id: int,
        payload: QCCompleteRequest,
    ) -> QCReviewActionResponse:
        notes = payload.review_notes.strip()
        if not notes:
            raise ValidationError(
                "review_notes must not be empty.",
                details={"field": "review_notes"},
            )

        updated = self.repo.complete_review(
            review_id,
            reviewer_id=reviewer_id,
            review_notes=notes,
            reviewed_at=utc_now(),
        )
        if updated == 1:
            self.db.commit()
            self.db.expire_all()
            return _to_action_response(self._load_after_mutation(review_id))

        self.db.rollback()
        existing = self.repo.get_review_for_update(review_id)
        if existing is None:
            raise NotFoundError(
                f"QC review {review_id} does not exist.", code="QC_REVIEW_NOT_FOUND"
            )
        raise ConflictError(
            f"QC review {review_id} cannot be completed from status '{enum_str(existing.status)}'.",
            code="INVALID_STATE_TRANSITION",
            details={"current_status": enum_str(existing.status), "action": "complete"},
        )
