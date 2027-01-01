from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.analysis import CallCodeRef
from app.schemas.common import AgentInfo


class PipelineStageRead(BaseModel):
    stage_key: str
    name: str
    group: str
    description: str
    order: int


class MonitoringSummaryRead(BaseModel):
    total_in_queue: int = Field(ge=0)
    pending: int = Field(ge=0)
    processing: int = Field(ge=0)
    completed: int = Field(ge=0)
    failed: int = Field(ge=0)
    avg_processing_seconds: float | None
    avg_wait_seconds: float | None


class ActiveRunRead(BaseModel):
    id: int
    call: CallCodeRef
    agent: AgentInfo
    category: str
    slot_type: str
    current_stage_key: str | None
    elapsed_seconds: int = Field(ge=0)
    progress_percent: float = Field(ge=0, le=100)


class QueueItemRead(BaseModel):
    position: int = Field(ge=1)
    call: CallCodeRef
    agent: AgentInfo
    category: str
    waiting_seconds: int = Field(ge=0)
    status: str


class ActivityLogRead(BaseModel):
    analysis_run_id: int
    call: CallCodeRef
    stage_key: str
    status: str
    message: str | None
    created_at: datetime
