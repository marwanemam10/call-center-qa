from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    title: str
    message: str
    entity_type: str
    entity_id: int
    is_read: bool
    created_at: datetime


class UnreadCountRead(BaseModel):
    unread_count: int = Field(ge=0)
