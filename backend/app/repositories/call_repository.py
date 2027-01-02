from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import String, and_, false, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.time import local_time_of, time_in_shift_window
from app.repositories.user_repository import parse_employee_code
from app.models.analysis_run import AnalysisRun
from app.models.call import Call
from app.models.evaluation import EvaluationScore
from app.models.selection import CallSelection
from app.models.shift import Shift
from app.models.ticket import Ticket, TicketSubcategory
from app.models.user import User


def _call_options():
    return (
        joinedload(Call.agent),
        joinedload(Call.shift),
        joinedload(Call.ticket)
        .joinedload(Ticket.subcategory)
        .joinedload(TicketSubcategory.category),
    )


def _latest_run_value(column):
    """Correlated scalar subquery: `column` of the call's latest run (highest attempt)."""
    return (
        select(column)
        .join(CallSelection, AnalysisRun.call_selection_id == CallSelection.id)
        .where(CallSelection.call_id == Call.id)
        .order_by(
            CallSelection.id.desc(),
            AnalysisRun.attempt.desc(),
            AnalysisRun.id.desc(),
        )
        .limit(1)
        .correlate(Call)
        .scalar_subquery()
    )


class CallRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- reads -----------------------------------------------------------
    def get(self, call_id: int) -> Call | None:
        stmt = select(Call).options(*_call_options()).where(Call.id == call_id)
        return self.db.scalars(stmt).first()

    def list(
        self,
        *,
        search: str | None = None,
        agent: str | None = None,
        agent_id: int | None = None,
        shift_id: int | None = None,
        category_id: int | None = None,
        subcategory_id: int | None = None,
        is_complaint: bool | None = None,
        analysis_status: str | None = None,
        score_min: float | None = None,
        score_max: float | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        sort: str = "-started_at",
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[Sequence[Call], int]:
        stmt = (
            select(Call)
            .join(Ticket, Call.ticket_id == Ticket.id)
            .join(TicketSubcategory, Ticket.subcategory_id == TicketSubcategory.id)
        )
        need_scores = (
            score_min is not None
            or score_max is not None
            or sort.lstrip("-") == "total_score"
        )
        if need_scores:
            # evaluation_scores.analysis_run_id is UNIQUE -> never duplicates a call.
            stmt = stmt.outerjoin(
                EvaluationScore,
                EvaluationScore.analysis_run_id
                == _latest_run_value(AnalysisRun.id),
            )

        if search and search.strip():
            term = search.strip()
            if term.lower().startswith("call-"):
                term = term[len("call-") :].strip()
            stmt = (
                stmt.where(Call.id.cast(String).ilike(f"%{term}%"))
                if term
                else stmt.where(false())
            )
        if agent and agent.strip():
            agent_term = agent.strip()
            employee_id = parse_employee_code(agent_term)
            if employee_id is not None:
                stmt = stmt.where(Call.agent_id == employee_id)
            else:
                stmt = stmt.join(User, Call.agent_id == User.id).where(
                    User.full_name.ilike(f"%{agent_term}%")
                )
        if agent_id is not None:
            stmt = stmt.where(Call.agent_id == agent_id)
        if shift_id is not None:
            stmt = stmt.where(Call.shift_id == shift_id)
        if category_id is not None:
            stmt = stmt.where(TicketSubcategory.category_id == category_id)
        if subcategory_id is not None:
            stmt = stmt.where(Ticket.subcategory_id == subcategory_id)
        if is_complaint is not None:
            stmt = stmt.where(Ticket.is_complaint.is_(is_complaint))
        if analysis_status is not None:
            if analysis_status == "not_sampled":
                stmt = stmt.where(~Call.selections.any())
            else:
                status_expr = _latest_run_value(AnalysisRun.status)
                if analysis_status == "pending":
                    # Selected calls always have a run; treat a missing run as pending.
                    stmt = stmt.where(
                        or_(
                            status_expr == "pending",
                            and_(Call.selections.any(), status_expr.is_(None)),
                        )
                    )
                else:
                    stmt = stmt.where(status_expr == analysis_status)
        if score_min is not None:
            stmt = stmt.where(EvaluationScore.total_score >= score_min)
        if score_max is not None:
            stmt = stmt.where(EvaluationScore.total_score <= score_max)
        if date_from is not None:
            stmt = stmt.where(Call.business_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Call.business_date <= date_to)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

        sort_map = {
            "started_at": (Call.started_at.asc(), Call.id.asc()),
            "-started_at": (Call.started_at.desc(), Call.id.desc()),
            "duration_seconds": (Call.duration_seconds.asc(), Call.id.asc()),
            "-duration_seconds": (Call.duration_seconds.desc(), Call.id.desc()),
            "total_score": (
                EvaluationScore.total_score.asc().nulls_last(),
                Call.id.asc(),
            ),
            "-total_score": (
                EvaluationScore.total_score.desc().nulls_last(),
                Call.id.desc(),
            ),
        }
        order_cols = sort_map.get(sort, sort_map["-started_at"])
        items = (
            self.db.scalars(
                stmt.options(*_call_options())
                .order_by(*order_cols)
                .offset(offset)
                .limit(limit)
            )
            .unique()
            .all()
        )
        return items, total

    def list_recent_by_started_at(
        self, start: datetime, end: datetime, limit: int
    ) -> Sequence[Call]:
        """Calls started in [start, end), newest first (sampled and not sampled)."""
        stmt = (
            select(Call)
            .options(*_call_options())
            .where(Call.started_at >= start, Call.started_at < end)
            .order_by(Call.started_at.desc(), Call.id.desc())
            .limit(limit)
        )
        return self.db.scalars(stmt).unique().all()

    def get_analysis_context(
        self, call_ids: Sequence[int]
    ) -> dict[int, tuple[CallSelection | None, AnalysisRun | None]]:
        """Batch-load (selection, latest run) per call id in two queries (no N+1)."""
        if not call_ids:
            return {}

        selections = self.db.scalars(
            select(CallSelection)
            .where(CallSelection.call_id.in_(call_ids))
            .order_by(CallSelection.id.desc())
        ).all()
        sel_by_call: dict[int, CallSelection] = {}
        for sel in selections:
            sel_by_call.setdefault(sel.call_id, sel)

        runs_by_sel: dict[int, AnalysisRun] = {}
        if sel_by_call:
            runs = self.db.scalars(
                select(AnalysisRun)
                .options(joinedload(AnalysisRun.evaluation_score))
                .where(
                    AnalysisRun.call_selection_id.in_(
                        [s.id for s in sel_by_call.values()]
                    )
                )
                .order_by(
                    AnalysisRun.call_selection_id,
                    AnalysisRun.attempt.desc(),
                    AnalysisRun.id.desc(),
                )
            ).all()
            for run in runs:
                runs_by_sel.setdefault(run.call_selection_id, run)

        context: dict[int, tuple[CallSelection | None, AnalysisRun | None]] = {}
        for cid in call_ids:
            sel = sel_by_call.get(cid)
            context[cid] = (
                sel,
                runs_by_sel.get(sel.id) if sel is not None else None,
            )
        return context

    # ---- lookups used when registering a call -----------------------------
    def get_user(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def find_shift_containing(
        self, moment: datetime, tz_name: str | None = None
    ) -> Shift | None:
        local_t = local_time_of(moment, tz_name)
        shifts = self.db.scalars(select(Shift).order_by(Shift.id)).all()
        return next(
            (s for s in shifts if time_in_shift_window(s.start_at, s.end_at, local_t)),
            None,
        )

    def storage_uri_exists(self, storage_uri: str) -> bool:
        stmt = select(func.count()).select_from(Call).where(Call.storage_uri == storage_uri)
        return (self.db.scalar(stmt) or 0) > 0

    # ---- writes ----------------------------------------------------------
    def add(self, call: Call) -> Call:
        self.db.add(call)
        self.db.flush()
        return call
