from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.api.deps import Pagination
from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.time import get_shift_business_date, utc_now
from app.integrations.storage.base import AudioStorage
from app.models.call import Call
from app.repositories.call_repository import CallRepository
from app.repositories.setting_repository import SettingRepository
from app.repositories.ticket_repository import TicketRepository
from app.repositories.transcript_repository import TranscriptRepository
from app.models.analysis_run import AnalysisRun
from app.models.selection import CallSelection
from app.schemas.call import (
    AgentSummary,
    AudioUrlResponse,
    CallCreate,
    CallRead,
    CallShiftSummary,
    CallTicketSummary,
)
from app.schemas.common import Page
from app.schemas.transcript import TranscriptRead
from app.services.ticket_service import enum_str

ANALYSIS_STATUSES = frozenset(
    {"not_sampled", "pending", "processing", "completed", "failed"}
)
SORTABLE_FIELDS = frozenset(
    {
        "started_at",
        "-started_at",
        "duration_seconds",
        "-duration_seconds",
        "total_score",
        "-total_score",
    }
)


def to_call_read(
    call: Call,
    selection: CallSelection | None = None,
    latest_run: AnalysisRun | None = None,
) -> CallRead:
    ticket = call.ticket
    sub = ticket.subcategory
    avg_min = sub.avg_duration_min
    avg_seconds = float(avg_min) * 60 if avg_min is not None else None
    ratio = round(call.duration_seconds / avg_seconds, 2) if avg_seconds else None

    if selection is None:
        analysis_status = "not_sampled"
    elif latest_run is None:
        analysis_status = "pending"
    else:
        analysis_status = enum_str(latest_run.status)

    score = latest_run.evaluation_score if latest_run is not None else None
    return CallRead(
        id=call.id,
        call_code=f"CALL-{call.id}",
        agent=AgentSummary(id=call.agent.id, full_name=call.agent.full_name),
        ticket=CallTicketSummary(
            id=ticket.id,
            ticket_code=f"TKT-{ticket.id}",
            category=sub.category.name,
            subcategory=sub.name,
            is_complaint=ticket.is_complaint,
        ),
        shift=CallShiftSummary(id=call.shift.id, name=call.shift.name),
        started_at=call.started_at,
        business_date=call.business_date,
        duration_seconds=call.duration_seconds,
        analysis_status=analysis_status,
        slot_type=enum_str(selection.slot_type) if selection is not None else None,
        total_score=float(score.total_score) if score is not None else None,
        audio_format=call.audio_format,
        avg_duration_seconds=avg_seconds,
        duration_ratio=ratio,
        created_at=call.created_at,
    )


class CallService:
    def __init__(self, db: Session, storage: AudioStorage) -> None:
        self.db = db
        self.storage = storage
        self.calls = CallRepository(db)
        self.tickets = TicketRepository(db)
        self.transcripts = TranscriptRepository(db)
        self.settings_repo = SettingRepository(db)

    # ---- helpers ---------------------------------------------------------
    def _get_call_or_404(self, call_id: int) -> Call:
        call = self.calls.get(call_id)
        if call is None:
            raise NotFoundError(f"Call {call_id} does not exist.", code="CALL_NOT_FOUND")
        return call

    # ---- reads -----------------------------------------------------------
    def list_calls(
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
        sort: str | None = None,
        pagination: Pagination,
    ) -> Page[CallRead]:
        if date_from and date_to and date_from > date_to:
            raise ValidationError(
                "date_from must be on or before date_to.", code="INVALID_DATE_RANGE"
            )
        if analysis_status is not None and analysis_status not in ANALYSIS_STATUSES:
            raise ValidationError(
                f"Unsupported analysis_status: {analysis_status}",
                details={"analysis_status": sorted(ANALYSIS_STATUSES)},
            )
        if score_min is not None and not 0 <= score_min <= 100:
            raise ValidationError("score_min must be between 0 and 100.")
        if score_max is not None and not 0 <= score_max <= 100:
            raise ValidationError("score_max must be between 0 and 100.")
        if score_min is not None and score_max is not None and score_min > score_max:
            raise ValidationError(
                "score_min must be less than or equal to score_max.",
                code="INVALID_SCORE_RANGE",
            )
        effective_sort = sort or "-started_at"
        if effective_sort not in SORTABLE_FIELDS:
            raise ValidationError(
                f"Unsupported sort field: {effective_sort}",
                details={"sort": sorted(SORTABLE_FIELDS)},
            )

        items, total = self.calls.list(
            search=search,
            agent=agent,
            agent_id=agent_id,
            shift_id=shift_id,
            category_id=category_id,
            subcategory_id=subcategory_id,
            is_complaint=is_complaint,
            analysis_status=analysis_status,
            score_min=score_min,
            score_max=score_max,
            date_from=date_from,
            date_to=date_to,
            sort=effective_sort,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        context = self.calls.get_analysis_context([c.id for c in items])
        reads = []
        for call in items:
            selection, latest_run = context.get(call.id, (None, None))
            reads.append(to_call_read(call, selection, latest_run))
        return Page.create(
            reads, total, pagination.page, pagination.page_size
        )

    def get_call(self, call_id: int) -> CallRead:
        call = self._get_call_or_404(call_id)
        selection, latest_run = self.calls.get_analysis_context([call.id]).get(
            call.id, (None, None)
        )
        return to_call_read(call, selection, latest_run)

    def get_audio_url(self, call_id: int) -> AudioUrlResponse:
        call = self._get_call_or_404(call_id)
        if not self.storage.exists(call.storage_uri):
            raise NotFoundError(
                f"Recording for call {call_id} was not found in storage.",
                code="AUDIO_NOT_FOUND",
            )
        # Single source of truth for the signed URL TTL and its expiry timestamp.
        expires = settings.SUPABASE_SIGNED_URL_EXPIRES
        return AudioUrlResponse(
            url=self.storage.get_playback_url(call.storage_uri, expires),
            expires_at=utc_now() + timedelta(seconds=expires),
            audio_format=call.audio_format,
            duration_seconds=call.duration_seconds,
        )

    def get_transcript(self, call_id: int) -> TranscriptRead:
        self._get_call_or_404(call_id)
        transcript = self.transcripts.get_by_call_id(call_id)
        if transcript is None:
            raise NotFoundError(
                f"Call {call_id} has no transcript yet.", code="TRANSCRIPT_NOT_FOUND"
            )
        return TranscriptRead.model_validate(transcript)

    # ---- register a call (by storage reference) ---------------------------
    def create_call(self, payload: CallCreate) -> CallRead:
        agent = self.calls.get_user(payload.agent_id)
        if agent is None:
            raise NotFoundError(
                f"User {payload.agent_id} does not exist.", code="AGENT_NOT_FOUND"
            )
        if enum_str(agent.role) != "agent":
            raise ValidationError("The user is not an agent.", code="USER_NOT_AN_AGENT")
        if not agent.is_active:
            raise ValidationError("The agent is inactive.", code="AGENT_INACTIVE")

        if self.tickets.get(payload.ticket_id) is None:
            raise NotFoundError(
                f"Ticket {payload.ticket_id} does not exist.", code="TICKET_NOT_FOUND"
            )

        if self.calls.storage_uri_exists(payload.storage_uri):
            raise ConflictError(
                "A call with this recording is already registered.",
                code="DUPLICATE_STORAGE_URI",
            )
        if not self.storage.exists(payload.storage_uri):
            raise ValidationError(
                "The recording was not found in storage.", code="AUDIO_NOT_FOUND"
            )

        # Resolve the runtime timezone from `app_settings` on every registration so a
        # PUT /settings/business_timezone takes effect immediately.
        tz_name = self.settings_repo.get_business_timezone()
        shift = self.calls.find_shift_containing(payload.started_at, tz_name)
        if shift is None:
            raise ValidationError(
                "No shift covers the call's start time.", code="CALL_OUTSIDE_SHIFT"
            )

        call = Call(
            agent_id=payload.agent_id,
            ticket_id=payload.ticket_id,
            shift_id=shift.id,
            storage_uri=payload.storage_uri,
            audio_format=payload.audio_format,
            duration_seconds=payload.duration_seconds,
            started_at=payload.started_at,
            business_date=get_shift_business_date(
                payload.started_at, shift.start_at, shift.end_at, tz_name
            ),
        )
        self.calls.add(call)
        self.db.commit()
        return self.get_call(call.id)