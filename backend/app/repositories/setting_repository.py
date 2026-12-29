from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.system import AppSetting


class SettingRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list(self) -> list[AppSetting]:
        return list(self.db.scalars(select(AppSetting)).all())

    def get(self, key: str) -> AppSetting | None:
        return self.db.get(AppSetting, key)

    def save(self, setting: AppSetting) -> AppSetting:
        self.db.add(setting)
        return setting
