from datetime import datetime

from pydantic import BaseModel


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