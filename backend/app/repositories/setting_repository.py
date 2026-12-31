from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.system import AppSetting


class SettingRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list(self) -> list[AppSetting]:
        return list(self.db.scalars(select(AppSetting)).all())

    def get(self, key: str) -> AppSetting | None:
        return self.db.get(AppSetting, key)

    def get_business_timezone(self) -> str:
        """Effective runtime timezone from `app_settings`, falling back to env config."""
        row = self.get("business_timezone")
        return (
            row.value
            if row is not None and isinstance(row.value, str)
            else settings.BUSINESS_TIMEZONE
        )

    def save(self, setting: AppSetting) -> AppSetting:
        self.db.add(setting)
        return setting
