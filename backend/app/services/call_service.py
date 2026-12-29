from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.api.deps import Pagination
from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.time import get_business_date, utc_now
from app.integrations.storage.base import AudioStorage
from app.models.call import Call
from app.repositories.call_repository import CallRepository
from app.repositories.ticket_repository import TicketRepository
from app.repositories.transcript_repository import TranscriptRepository
from app.schemas.call import AgentSummary, AudioUrlResponse, CallCreate, CallRead
from app.schemas.common import Page
from app.schemas.transcript import TranscriptRead
from app.services.ticket_service import enum_str


def to_call_read(call: Call) -> CallRead:
    ticket = call.ticket
    sub = ticket.subcategory
    avg_min = sub.avg_duration_min
    avg_seconds = float(avg_min) * 60 if avg_min is not None else None
    ratio = round(call.duration_seconds / avg_seconds, 2) if avg_seconds else None
    return CallRead(
        id=call.id,
        agent=AgentSummary(id=call.agent.id, full_name=call.agent.full_name),
        ticket_id=call.ticket_id,
        shift_id=call.shift_id,
        category=sub.category.name,
        subcategory=sub.name,
        is_complaint=ticket.is_complaint,
        audio_format=call.audio_format,
        duration_seconds=call.duration_seconds,
        avg_duration_seconds=avg_seconds,
        duration_ratio=ratio,
        started_at=call.started_at,
        business_date=call.business_date,
        created_at=call.created_at,
    )


class CallService:
    def __init__(self, db: Session, storage: AudioStorage) -> None:
        self.db = db
        self.storage = storage
        self.calls = CallRepository(db)
        self.tickets = TicketRepository(db)
        self.transcripts = TranscriptRepository(db)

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
        agent_id: int | None,
        shift_id: int | None,
        category_id: int | None,
        subcategory_id: int | None,
        is_complaint: bool | None,
        date_from: date | None,
        date_to: date | None,
        pagination: Pagination,
    ) -> Page[CallRead]:
        if date_from and date_to and date_from > date_to:
            raise ValidationError(
                "date_from must be on or before date_to.", code="INVALID_DATE_RANGE"
            )
        items, total = self.calls.list(
            agent_id=agent_id,
            shift_id=shift_id,
            category_id=category_id,
            subcategory_id=subcategory_id,
            is_complaint=is_complaint,
            date_from=date_from,
            date_to=date_to,
            offset=pagination.offset,
            limit=pagination.limit,
        )
        return Page.create(
            [to_call_read(c) for c in items], total, pagination.page, pagination.page_size
        )

    def get_call(self, call_id: int) -> CallRead:
        return to_call_read(self._get_call_or_404(call_id))

    def get_audio_url(self, call_id: int) -> AudioUrlResponse:
        call = self._get_call_or_404(call_id)
        if not self.storage.exists(call.storage_uri):
            raise NotFoundError(
                f"Recording for call {call_id} was not found in storage.",
                code="AUDIO_NOT_FOUND",
            )
        expires = settings.AUDIO_URL_EXPIRES_SECONDS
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
            raise ValidationError("The user is not an agent.", code="USER_NOT_AGENT")
        if not agent.is_active:
            raise ValidationError("The agent is inactive.", code="AGENT_INACTIVE")

        if self.tickets.get(payload.ticket_id) is None:
            raise NotFoundError(
                f"Ticket {payload.ticket_id} does not exist.", code="TICKET_NOT_FOUND"
            )

        if self.calls.storage_uri_exists(payload.storage_uri):
            raise ConflictError(
                "A call with this recording is already registered.",
                code="CALL_ALREADY_REGISTERED",
            )
        if not self.storage.exists(payload.storage_uri):
            raise ValidationError(
                "The recording was not found in storage.", code="AUDIO_NOT_FOUND"
            )

        shift = self.calls.find_shift_containing(payload.started_at)
        if shift is None:
            raise ValidationError(
                "No shift covers the call's start time.", code="NO_SHIFT_FOR_CALL"
            )

        call = Call(
            agent_id=payload.agent_id,
            ticket_id=payload.ticket_id,
            shift_id=shift.id,
            storage_uri=payload.storage_uri,
            audio_format=payload.audio_format,
            duration_seconds=payload.duration_seconds,
            started_at=payload.started_at,
            business_date=get_business_date(payload.started_at),
        )
        self.calls.add(call)
        self.db.commit()
        return self.get_call(call.id)