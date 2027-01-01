from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_supervisor
from app.models.user import User
from app.schemas.common import COMMON_ERROR_RESPONSES, ApiResponse
from app.schemas.setting import SettingUpdate, SettingsRead
from app.services.setting_service import SettingService

router = APIRouter(
    prefix="/settings",
    tags=["settings"],
    dependencies=[Depends(require_supervisor)],
    responses=COMMON_ERROR_RESPONSES,
)


def get_setting_service(db: Session = Depends(get_db)) -> SettingService:
    return SettingService(db)


@router.get("", response_model=ApiResponse[SettingsRead])
def get_settings(service: SettingService = Depends(get_setting_service)):
    """Tunable settings; missing keys return the code defaults."""
    return ApiResponse(data=service.get_settings())


@router.put("/{key}", response_model=ApiResponse[SettingsRead])
def update_setting(
    key: str,
    payload: SettingUpdate,
    user: User = Depends(require_supervisor),
    service: SettingService = Depends(get_setting_service),
):
    """Update one known setting (qc_score_threshold, business_timezone, week_start_day)."""
    return ApiResponse(data=service.update_setting(key, payload.value, user.id))
