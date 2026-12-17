from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class TicketSubcategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    avg_duration_min: Decimal
    target_duration_min: Decimal


class TicketCategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    subcategories: list[TicketSubcategoryRead]


class ShiftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    start_at: datetime
    end_at: datetime


class KpiRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    weight: float
    is_active: bool