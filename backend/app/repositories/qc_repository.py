"""QC review repository (Phase 3)."""

from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import String, and_, case, func, or_, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.analysis_run import AnalysisRun
from app.models.call import Call
from app.models.evaluation import EvaluationScore, KPI, KPIScore, QCReview
from app.models.selection import CallSelection
from app.models.ticket import Ticket, TicketCategory, TicketSubcategory
from app.models.user import User
from app.repositories.user_repository import parse_employee_code


def _normalize_call_search(value: str) -> str | None:
    term = value.strip()
    if not term:
        return None
    if term.lower().startswith("call-"):
        term = term[len("call-") :].strip()
    return term or None


def _normalize_ticket_search(value: str) -> str | None:
    term = value.strip()
    if not term:
        return None
    if term.lower().startswith("tkt-"):
        term = term[len("tkt-") :].strip()
    return term or None


def _review_list_options():
    return (
        joinedload(QCReview.analysis_run)
        .joinedload(AnalysisRun.call_selection)
        .joinedload(CallSelection.call)
        .joinedload(Call.agent),
        joinedload(QCReview.analysis_run)
        .joinedload(AnalysisRun.call_selection)
        .joinedload(CallSelection.call)
        .joinedload(Call.ticket)
        .joinedload(Ticket.subcategory)
        .joinedload(TicketSubcategory.category),
        joinedload(QCReview.analysis_run).joinedload(AnalysisRun.evaluation_score),
        joinedload(QCReview.reviewer),
    )


def _review_detail_options():
    return (
        joinedload(QCReview.analysis_run)
        .joinedload(AnalysisRun.call_selection)
        .joinedload(CallSelection.call)
        .joinedload(Call.agent),
        joinedload(QCReview.analysis_run)
        .joinedload(AnalysisRun.call_selection)
        .joinedload(CallSelection.call)
        .joinedload(Call.ticket)
        .joinedload(Ticket.subcategory)
        .joinedload(TicketSubcategory.category),
        joinedload(QCReview.analysis_run).joinedload(AnalysisRun.compliance_result),
        joinedload(QCReview.analysis_run).joinedload(
            AnalysisRun.ticket_validation_result
        ),
        joinedload(QCReview.analysis_run).joinedload(AnalysisRun.sentiment_result),
        joinedload(QCReview.analysis_run).joinedload(AnalysisRun.supervisor_result),
        joinedload(QCReview.analysis_run).joinedload(AnalysisRun.evaluation_score),
        joinedload(QCReview.analysis_run)
        .selectinload(AnalysisRun.kpi_scores)
        .joinedload(KPIScore.kpi),
        joinedload(QCReview.reviewer),
    )


class QCRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_summary(self) -> dict:
        stmt = (
            select(
                func.count(QCReview.id).label("total_low_score"),
                func.coalesce(
                    func.sum(case((QCReview.status == "pending_review", 1), else_=0)), 0
                ).label("pending_review"),
                func.coalesce(
                    func.sum(case((QCReview.status == "under_review", 1), else_=0)), 0
                ).label("under_review"),
                func.coalesce(
                    func.sum(case((QCReview.status == "reviewed", 1), else_=0)), 0
                ).label("reviewed"),
                func.coalesce(func.avg(EvaluationScore.total_score), 0.0).label(
                    "avg_low_score"
                ),
            )
            .select_from(QCReview)
            .outerjoin(AnalysisRun, QCReview.analysis_run_id == AnalysisRun.id)
            .outerjoin(
                EvaluationScore, EvaluationScore.analysis_run_id == AnalysisRun.id
            )
        )
        row = self.db.execute(stmt).one()
        pending = int(row.pending_review or 0)
        under_review = int(row.under_review or 0)
        reviewed = int(row.reviewed or 0)
        total = int(row.total_low_score or 0)
        avg = float(row.avg_low_score or 0.0)
        return {
            "total_low_score": total,
            "pending_review": pending,
            "under_review": under_review,
            "reviewed": reviewed,
            "open_count": pending + under_review,
            "avg_low_score": round(avg, 2) if total > 0 else 0.0,
        }

    def _base_stmt(self):
        return (
            select(QCReview)
            .join(AnalysisRun, QCReview.analysis_run_id == AnalysisRun.id)
            .join(CallSelection, AnalysisRun.call_selection_id == CallSelection.id)
            .join(Call, CallSelection.call_id == Call.id)
            .join(User, CallSelection.agent_id == User.id)
            .join(Ticket, Call.ticket_id == Ticket.id)
            .join(TicketSubcategory, Ticket.subcategory_id == TicketSubcategory.id)
            .join(TicketCategory, TicketSubcategory.category_id == TicketCategory.id)
            .outerjoin(
                EvaluationScore, EvaluationScore.analysis_run_id == AnalysisRun.id
            )
        )

    def list_reviews(
        self,
        *,
        status: str,
        call_search: str | None,
        agent: str | None,
        ticket_search: str | None,
        category_id: int | None,
        date_from: date | None,
        date_to: date | None,
        sort: str,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[QCReview], int]:
        stmt = self._base_stmt()

        if status == "open":
            stmt = stmt.where(QCReview.status.in_(["pending_review", "under_review"]))
        elif status != "all":
            stmt = stmt.where(QCReview.status == status)

        if call_search:
            term = _normalize_call_search(call_search)
            if term is None:
                stmt = stmt.where(Call.id == -1)
            else:
                stmt = stmt.where(Call.id.cast(String).ilike(f"%{term}%"))

        if agent:
            agent_term = agent.strip()
            employee_id = parse_employee_code(agent_term)
            if employee_id is not None:
                stmt = stmt.where(User.id == employee_id)
            else:
                stmt = stmt.where(User.full_name.ilike(f"%{agent_term}%"))

        if ticket_search:
            term = _normalize_ticket_search(ticket_search)
            if term is None:
                stmt = stmt.where(Ticket.id == -1)
            else:
                stmt = stmt.where(Ticket.id.cast(String).ilike(f"%{term}%"))

        if category_id is not None:
            stmt = stmt.where(TicketSubcategory.category_id == category_id)
        if date_from is not None:
            stmt = stmt.where(Call.business_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Call.business_date <= date_to)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

        sort_key = sort.lstrip("-")
        desc = sort.startswith("-")
        sort_columns = {
            "total_score": EvaluationScore.total_score,
            "started_at": Call.started_at,
            "created_at": QCReview.created_at,
        }
        column = sort_columns[sort_key]
        # Null scores sort last in both directions for deterministic behavior.
        if sort_key == "total_score":
            primary = column.is_(None).asc(), (column.desc() if desc else column.asc())
        else:
            primary = ((column.desc() if desc else column.asc()),)
        secondary = QCReview.id.desc() if desc else QCReview.id.asc()

        items = (
            self.db.scalars(
                stmt.options(*_review_list_options())
                .order_by(*primary, secondary)
                .offset(offset)
                .limit(limit)
            )
            .unique()
            .all()
        )
        return items, total

    def get_review(self, review_id: int) -> QCReview | None:
        stmt = (
            select(QCReview)
            .options(*_review_detail_options())
            .where(QCReview.id == review_id)
        )
        return self.db.scalars(stmt).unique().first()

    def get_review_for_update(self, review_id: int) -> QCReview | None:
        # Simple existence/status lookup; mutation uses conditional UPDATE.
        return self.db.get(QCReview, review_id)

    def start_review(self, review_id: int, reviewer_id: int) -> int:
        stmt = (
            update(QCReview)
            .where(QCReview.id == review_id, QCReview.status == "pending_review")
            .values(status="under_review", reviewer_id=reviewer_id)
        )
        result = self.db.execute(stmt)
        return result.rowcount or 0

    def complete_review(
        self,
        review_id: int,
        *,
        reviewer_id: int,
        review_notes: str,
        reviewed_at: datetime,
    ) -> int:
        stmt = (
            update(QCReview)
            .where(
                QCReview.id == review_id,
                QCReview.status.in_(["pending_review", "under_review"]),
            )
            .values(
                status="reviewed",
                reviewer_id=reviewer_id,
                review_notes=review_notes,
                reviewed_at=reviewed_at,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount or 0
