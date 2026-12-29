import calendar
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ValidationError
from app.models.system import AppSetting
from app.repositories.setting_repository import SettingRepository
from app.schemas.setting import SettingsRead

KNOWN_KEYS = frozenset(
    {"qc_score_threshold", "business_timezone", "week_start_day"}
)
WEEK_DAYS = frozenset(day.lower() for day in calendar.day_name)


def _validate(key: str, value: Any) -> None:
    if key == "qc_score_threshold":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValidationError(
                "qc_score_threshold must be a number.", details={"key": key}
            )
        if not 0 <= value <= 100:
            raise ValidationError(
                "qc_score_threshold must be between 0 and 100.",
                details={"key": key, "allowed_range": [0, 100]},
            )
    elif key == "business_timezone":
        if not isinstance(value, str):
            raise ValidationError(
                "business_timezone must be an IANA timezone name.",
                details={"key": key},
            )
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, KeyError):
            raise ValidationError(
                f"Unknown IANA timezone: {value}", details={"key": key}
            ) from None
    elif key == "week_start_day":
        if not isinstance(value, str) or value.lower() not in WEEK_DAYS:
            raise ValidationError(
                "week_start_day must be a weekday name (e.g. sunday).",
                details={"key": key, "allowed": sorted(WEEK_DAYS)},
            )


class SettingService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = SettingRepository(db)

    def get_settings(self) -> SettingsRead:
        stored = {row.key: row.value for row in self.settings.list()}
        return SettingsRead(
            qc_score_threshold=stored.get(
                "qc_score_threshold", settings.DEFAULT_QC_SCORE_THRESHOLD
            ),
            business_timezone=stored.get(
                "business_timezone", settings.BUSINESS_TIMEZONE
            ),
            week_start_day=stored.get("week_start_day", settings.WEEK_START_DAY),
        )

    def update_setting(self, key: str, value: Any, updated_by: int) -> SettingsRead:
        if key not in KNOWN_KEYS:
            raise ValidationError(
                f"Unknown setting: {key}", details={"known_keys": sorted(KNOWN_KEYS)}
            )
        normalized = value.lower() if key == "week_start_day" and isinstance(value, str) else value
        _validate(key, normalized)

        row = self.settings.get(key)
        if row is None:
            row = AppSetting(key=key)
            self.settings.save(row)
        row.value = normalized
        row.updated_by = updated_by
        self.db.commit()
        return self.get_settings()
