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
from app.api.v1.routes.analysis import get_analysis_service
from app.integrations.storage import get_audio_storage
from app.integrations.storage.base import AudioStorage
from app.schemas.analysis import AnalysisRunRead
from app.schemas.call import AnalysisStatusLiteral, AudioUrlResponse, CallCreate, CallRead
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse, Page
from app.schemas.transcript import TranscriptRead
from app.services.analysis_service import AnalysisService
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
    search: str | None = Query(
        None, description="Call code or number (e.g. CALL-9040 or 9040)"
    ),
    agent: str | None = Query(None, description="Agent full name or employee code (EMP-<id>)"),
    agent_id: int | None = Query(None),
    category_id: int | None = Query(None),
    subcategory_id: int | None = Query(None),
    analysis_status: AnalysisStatusLiteral | None = Query(
        None,
        description="not_sampled, pending, processing, completed or failed",
    ),
    score_min: float | None = Query(None, ge=0, le=100),
    score_max: float | None = Query(None, ge=0, le=100),
    date_from: date | None = Query(None, description="Business date, inclusive"),
    date_to: date | None = Query(None, description="Business date, inclusive"),
    sort: str | None = Query(
        None,
        description="started_at, -started_at (default), duration_seconds, -duration_seconds, total_score, -total_score",
    ),
    shift_id: int | None = Query(None),
    is_complaint: bool | None = Query(None),
    pagination: Pagination = Depends(get_pagination),
    service: CallService = Depends(get_call_service),
):
    """All registered calls (sampled and not sampled), newest first by default."""
    return service.list_calls(
        search=search,
        agent=agent,
        agent_id=agent_id,
        category_id=category_id,
        subcategory_id=subcategory_id,
        analysis_status=analysis_status,
        score_min=score_min,
        score_max=score_max,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        shift_id=shift_id,
        is_complaint=is_complaint,
        pagination=pagination,
    )


@router.post(
    "",
    response_model=ApiResponse[CallRead],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_service_key)],
)
def register_call(
    payload: CallCreate,
    service: CallService = Depends(get_call_service),
):
    """Register a call that already exists in storage. Does NOT trigger analysis."""
    return ApiResponse(data=service.create_call(payload))


@router.get("/{call_id}", response_model=ApiResponse[CallRead], dependencies=[Depends(require_supervisor)])
def get_call(call_id: int, service: CallService = Depends(get_call_service)):
    return ApiResponse(data=service.get_call(call_id))


@router.get(
    "/{call_id}/audio",
    response_model=ApiResponse[AudioUrlResponse],
    dependencies=[Depends(require_supervisor)],
)
def get_call_audio_url(
    call_id: int, service: CallService = Depends(get_call_service)
):
    """Short-lived signed playback URL for the recording."""
    return ApiResponse(data=service.get_audio_url(call_id))


@router.get(
    "/{call_id}/transcript",
    response_model=ApiResponse[TranscriptRead],
    dependencies=[Depends(require_supervisor)],
)
def get_call_transcript(
    call_id: int, service: CallService = Depends(get_call_service)
):
    return ApiResponse(data=service.get_transcript(call_id))


@router.get(
    "/{call_id}/analysis",
    response_model=ApiResponse[AnalysisRunRead],
    dependencies=[Depends(require_supervisor)],
)
def get_call_analysis(
    call_id: int,
    service: AnalysisService = Depends(get_analysis_service),
):
    """Latest analysis run for this call (same body as GET /analysis-runs/{id})."""
    return ApiResponse(data=service.get_call_analysis(call_id))
