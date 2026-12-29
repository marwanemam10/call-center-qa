from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import (
    Pagination,
    get_db,
    get_pagination,
    require_service_key,
    require_supervisor,
)
from app.integrations.storage import get_audio_storage
from app.integrations.storage.base import AudioStorage
from app.schemas.call import AudioUrlResponse, CallCreate, CallRead
from app.schemas.common import COMMON_ERROR_RESPONSES, Page
from app.schemas.transcript import TranscriptRead
from app.services.call_service import CallService

router = APIRouter(
    prefix="/calls",
    tags=["calls"],
    responses=COMMON_ERROR_RESPONSES,
)


def get_call_service(
    db: Session = Depends(get_db),
    storage: AudioStorage = Depends(get_audio_storage),
) -> CallService:
    return CallService(db, storage)


@router.get("", response_model=Page[CallRead], dependencies=[Depends(require_supervisor)])
def list_calls(
    agent_id: int | None = Query(None),
    shift_id: int | None = Query(None),
    category_id: int | None = Query(None),
    subcategory_id: int | None = Query(None),
    is_complaint: bool | None = Query(None),
    date_from: date | None = Query(None, description="Business date, inclusive"),
    date_to: date | None = Query(None, description="Business date, inclusive"),
    pagination: Pagination = Depends(get_pagination),
    service: CallService = Depends(get_call_service),
):
    """Calls, newest first."""
    return service.list_calls(
        agent_id=agent_id,
        shift_id=shift_id,
        category_id=category_id,
        subcategory_id=subcategory_id,
        is_complaint=is_complaint,
        date_from=date_from,
        date_to=date_to,
        pagination=pagination,
    )


@router.post(
    "",
    response_model=CallRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_service_key)],
)
def register_call(
    payload: CallCreate,
    service: CallService = Depends(get_call_service),
):
    """Register a call that already exists in storage. Does NOT trigger analysis."""
    return service.create_call(payload)


@router.get("/{call_id}", response_model=CallRead, dependencies=[Depends(require_supervisor)])
def get_call(call_id: int, service: CallService = Depends(get_call_service)):
    return service.get_call(call_id)


@router.get(
    "/{call_id}/audio",
    response_model=AudioUrlResponse,
    dependencies=[Depends(require_supervisor)],
)
def get_call_audio_url(
    call_id: int, service: CallService = Depends(get_call_service)
):
    """Short-lived signed playback URL for the recording."""
    return service.get_audio_url(call_id)


@router.get(
    "/{call_id}/transcript",
    response_model=TranscriptRead,
    dependencies=[Depends(require_supervisor)],
)
def get_call_transcript(
    call_id: int, service: CallService = Depends(get_call_service)
):
    return service.get_transcript(call_id)
