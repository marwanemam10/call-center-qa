from typing import Any

from pydantic import BaseModel, Field


class SettingsRead(BaseModel):
    qc_score_threshold: float
    business_timezone: str
    week_start_day: str


class SettingUpdate(BaseModel):
    value: Any = Field(description="New value for the setting")
