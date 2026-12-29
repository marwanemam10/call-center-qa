from datetime import datetime

from pydantic import BaseModel, Field


class TicketCreate(BaseModel):
    """Register a ticket (service key). A call needs its ticket first."""

    subcategory_id: int
    is_complaint: bool = False
    description: str = ""
    resolution_status: str = Field(
        default="open", description="open, resolved or escalated"
    )


class TicketRead(BaseModel):
    id: int
    category_id: int
    category: str
    subcategory_id: int
    subcategory: str
    is_complaint: bool
    description: str | None
    resolution_status: str
    created_at: datetime
    updated_at: datetime