from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from sqlalchemy.dialects.postgresql import JSONB

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.analysis_run import AnalysisRun
    from app.models.user import User


class ComplianceResult(Base):
    __tablename__ = "compliance_results"

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    analysis_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    is_compliant: Mapped[bool] = mapped_column(Boolean, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="compliance_result")



class TicketValidationResult(Base):
    __tablename__ = "ticket_validation_results"
    __table_args__ = (
        CheckConstraint(
            "status IN ('consistent', 'inconsistent', 'needs_review')",
            name="ticket_validation_status_allowed",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    analysis_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    analysis_run: Mapped["AnalysisRun"] = relationship(
        back_populates="ticket_validation_result"
    )


class SentimentResult(Base):
    __tablename__ = "sentiment_results"
    __table_args__ = (
        CheckConstraint(
            "sentiment IN ('positive', 'neutral', 'negative')",
            name="sentiment_allowed",
        ),
        CheckConstraint(
            "(NOT complaint_detected) OR (complaint_summary IS NOT NULL AND btrim(complaint_summary) <> '')",
            name="complaint_summary_required_when_detected",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    analysis_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    sentiment: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_satisfied: Mapped[bool] = mapped_column(Boolean, nullable=False)
    complaint_detected: Mapped[bool] = mapped_column(Boolean, nullable=False)
    complaint_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="sentiment_result")


class SupervisorResult(Base):
    __tablename__ = "supervisor_results"

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    analysis_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    final_explanation: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="supervisor_result")


class KPI(Base):
    __tablename__ = "kpis"

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    weight: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        server_default="true",
        default=True,
        nullable=False,
    )

    # Relationships
    kpi_scores: Mapped[list["KPIScore"]] = relationship(back_populates="kpi")


class EvaluationScore(Base):
    __tablename__ = "evaluation_scores"
    __table_args__ = (
        CheckConstraint(
            "total_score BETWEEN 0 AND 100",
            name="total_score_range",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    analysis_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    total_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    scored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="evaluation_score")


class KPIScore(Base):
    __tablename__ = "kpi_scores"
    __table_args__ = (
        UniqueConstraint(
            "analysis_run_id",
            "kpi_id",
            name="run_kpi",
        ),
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
    kpi_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("kpis.id", ondelete="RESTRICT"),
        nullable=False,
    )
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    weight_used: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)

    # Relationships
    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="kpi_scores")
    kpi: Mapped["KPI"] = relationship(back_populates="kpi_scores")


class QCReview(Base):
    __tablename__ = "qc_reviews"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending_review', 'under_review', 'reviewed')",
            name="status_allowed",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    analysis_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewer_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="qc_review")
    reviewer: Mapped["User | None"] = relationship(back_populates="qc_reviews")