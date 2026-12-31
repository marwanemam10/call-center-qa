from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.call import AgentSummary

SelectionRunStatusLiteral = Literal["running", "completed", "failed"]


class SelectionRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shift_id: int
    business_date: date
    random_seed: int
    status: SelectionRunStatusLiteral
    started_at: datetime
    finished_at: datetime | None
    selections_count: int


class CallSelectionCallRead(BaseModel):
    """Compact call details embedded in a selection (no @computed_field)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    call_code: str = Field(examples=["CALL-9064"])
    started_at: datetime
    duration_seconds: int


class SelectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    selection_run_id: int
    call_id: int
    call: CallSelectionCallRead
    agent: AgentSummary
    shift_id: int
    slot_type: str
    duration_ratio: float | None
    selected_at: datetime
