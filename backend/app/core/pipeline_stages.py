"""Code-defined per-call analysis pipeline stages (README 4.7 and 4.8).

Single source of truth for stage keys and ordering shared by:
- GET /analysis-runs/{id}/stages (and later GET /monitoring/pipeline-stages)
- The analysis worker when writing `pipeline_stage_events.stage_key` and
  `analysis_runs.current_stage_key` (import these constants instead of literals).

Open Item 1 decision (README section 7): per-call stages only. Weekly/monthly
"Scheduled Aggregation" is excluded. The final per-call stage is `final_outputs`
(per-call finalization: run status, QC review, notifications), matching the
`current_stage_key: "final_outputs"` example in README 4.7.

Keys match the actual components in `ai/audio/pipeline.py` and `ai/rag/` plus the
result tables (`compliance_results`, `ticket_validation_results`, `sentiment_results`,
`evaluation_scores`, `supervisor_results`).
"""

from dataclasses import dataclass

STAGE_WAITING = "waiting"
STAGE_RUNNING = "running"
STAGE_COMPLETED = "completed"
STAGE_FAILED = "failed"


@dataclass(frozen=True)
class StageDefinition:
    stage_key: str
    name: str
    group: str
    description: str
    order: int


AUDIO_PREPROCESSING = "audio_preprocessing"
TRANSCRIPTION = "transcription"
DIARIZATION = "diarization"
ALIGNMENT = "alignment"
TRANSCRIPT_JUDGE = "transcript_judge"
SOP_RETRIEVAL = "sop_retrieval"
COMPLIANCE = "compliance"
TICKET_VALIDATION = "ticket_validation"
SENTIMENT = "sentiment"
SCORE_ENGINE = "score_engine"
SUPERVISOR = "supervisor"
FINAL_OUTPUTS = "final_outputs"


PIPELINE_STAGES: tuple[StageDefinition, ...] = (
    StageDefinition(
        AUDIO_PREPROCESSING,
        "Audio Preprocessing",
        "audio",
        "Validate and convert the recording to a 16kHz mono WAV suitable for ASR.",
        1,
    ),
    StageDefinition(
        TRANSCRIPTION,
        "Speech Transcription (ASR)",
        "audio",
        "Cohere ASR raw text and word-level timestamps (runs in parallel with diarization).",
        2,
    ),
    StageDefinition(
        DIARIZATION,
        "Speaker Diarization",
        "audio",
        "Speaker turn segmentation via diarization model (runs in parallel with ASR).",
        3,
    ),
    StageDefinition(
        ALIGNMENT,
        "Speaker Alignment",
        "audio",
        "Align ASR word timestamps with diarization speaker turns.",
        4,
    ),
    StageDefinition(
        TRANSCRIPT_JUDGE,
        "Transcript Judge & Role Mapping",
        "audio",
        "Multimodal judge maps speakers to agent/customer, corrects banking terms and digits, and stores the transcript.",
        5,
    ),
    StageDefinition(
        SOP_RETRIEVAL,
        "SOP Retrieval & Checklist",
        "rag",
        "Deterministic KB lookup and semantic evidence/fact retrieval (AgentInput checklist).",
        6,
    ),
    StageDefinition(
        COMPLIANCE,
        "Compliance Agent",
        "agents",
        "Evaluate SOP checklist compliance (writes compliance_results).",
        7,
    ),
    StageDefinition(
        TICKET_VALIDATION,
        "Ticket Validation Agent",
        "agents",
        "Check ticket consistency with the call (writes ticket_validation_results).",
        8,
    ),
    StageDefinition(
        SENTIMENT,
        "Sentiment Agent",
        "agents",
        "Detect customer sentiment, satisfaction and complaints (writes sentiment_results).",
        9,
    ),
    StageDefinition(
        SCORE_ENGINE,
        "Score Engine",
        "scoring",
        "Compute KPI scores and weighted total_score (writes kpi_scores and evaluation_scores).",
        10,
    ),
    StageDefinition(
        SUPERVISOR,
        "Supervisor Agent",
        "agents",
        "Produce the final supervisor explanation (writes supervisor_results).",
        11,
    ),
    StageDefinition(
        FINAL_OUTPUTS,
        "Final Outputs",
        "finalization",
        "Finalize run status and create QC review and notifications when applicable.",
        12,
    ),
)

PIPELINE_STAGE_MAP: dict[str, StageDefinition] = {
    s.stage_key: s for s in PIPELINE_STAGES
}
