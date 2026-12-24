from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.evaluation import (
        ComplianceResult,
        EvaluationScore,
        KPIScore,
        QCReview,
        SentimentResult,
        SupervisorResult,
        TicketValidationResult,
    )
    from app.models.selection import CallSelection


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="status_allowed",
        ),
        UniqueConstraint(
            "call_selection_id",
            "attempt",
            name="selection_attempt",
        ),
        Index(
            "uq_analysis_runs_active_per_selection",
            "call_selection_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'processing')"),
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    call_selection_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("call_selections.id", ondelete="CASCADE"),
        nullable=False,
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    current_stage_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    error_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    call_selection: Mapped["CallSelection"] = relationship(back_populates="analysis_runs")
    stage_events: Mapped[list["PipelineStageEvent"]] = relationship(
        back_populates="analysis_run",
        cascade="all, delete-orphan",
    )
    compliance_result: Mapped["ComplianceResult | None"] = relationship(
        back_populates="analysis_run",
        uselist=False,
    )
    ticket_validation_result: Mapped["TicketValidationResult | None"] = relationship(
        back_populates="analysis_run",
        uselist=False,
    )
    sentiment_result: Mapped["SentimentResult | None"] = relationship(
        back_populates="analysis_run",
        uselist=False,
    )
    supervisor_result: Mapped["SupervisorResult | None"] = relationship(
        back_populates="analysis_run",
        uselist=False,
    )
    evaluation_score: Mapped["EvaluationScore | None"] = relationship(
        back_populates="analysis_run",
        uselist=False,
    )
    kpi_scores: Mapped[list["KPIScore"]] = relationship(
        back_populates="analysis_run",
        cascade="all, delete-orphan",
    )
    qc_review: Mapped["QCReview | None"] = relationship(
        back_populates="analysis_run",
        uselist=False,
    )


class PipelineStageEvent(Base):
    __tablename__ = "pipeline_stage_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'completed', 'failed')",
            name="status_allowed",
        ),
        Index("ix_pipeline_stage_events_run_created", "analysis_run_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    analysis_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    stage_key: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    error_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="stage_events")