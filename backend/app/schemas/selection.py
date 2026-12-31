from datetime import date, datetime

from pydantic import BaseModel, Field

from app.schemas.call import AgentSummary


class SelectionRunCreate(BaseModel):
    """Manually trigger selection for a closed shift (dev/demo; Beat runs it automatically)."""

    shift_id: int
    business_date: date | None = Field(
        None,
        description="Business date of the shift to select. Defaults to the latest closed instance.",
    )
    seed: int | None = Field(
        None, ge=0, description="Random seed. Leave empty to generate one (it is stored)."
    )


class SelectionRunRead(BaseModel):
    id: int
    shift_id: int
    business_date: date
    random_seed: int
    status: str
    started_at: datetime
    finished_at: datetime | None
    selections_count: int


class SelectionRead(BaseModel):
    id: int
    selection_run_id: int
    call_id: int
    agent: AgentSummary
    shift_id: int
    slot_type: str
    duration_ratio: float | None