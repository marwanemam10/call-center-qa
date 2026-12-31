from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.analysis_run import AnalysisRun
    from app.models.call import Call
    from app.models.shift import Shift
    from app.models.user import User


class SelectionRun(Base):
    __tablename__ = "selection_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'completed', 'failed')",
            name="status_allowed",
        ),
        # One active run per shift per business date; failed runs can be retried.
        Index(
            "uq_selection_runs_active_shift_date",
            "business_date",
            "shift_id",
            unique=True,
            postgresql_where=text("status IN ('running', 'completed')"),
            sqlite_where=text("status IN ('running', 'completed')"),
        ),
        Index("ix_selection_runs_business_date", "business_date"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    shift_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("shifts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    business_date: Mapped[date] = mapped_column(Date, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    random_seed: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)

    # Relationships
    shift: Mapped["Shift"] = relationship(back_populates="selection_runs")
    call_selections: Mapped[list["CallSelection"]] = relationship(
        back_populates="selection_run",
        cascade="all, delete-orphan",
    )


class CallSelection(Base):
    __tablename__ = "call_selections"
    __table_args__ = (
        CheckConstraint(
            "slot_type IN ('complaint', 'long', 'random', 'random_backfill', 'all_calls')",
            name="slot_type_allowed",
        ),
        UniqueConstraint(
            "shift_id",
            "agent_id",
            "call_id",
            name="shift_agent_call",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    selection_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("selection_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    call_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("calls.id", ondelete="RESTRICT"),
        nullable=False,
    )
    agent_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    shift_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("shifts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    slot_type: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_ratio: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    selected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    selection_run: Mapped["SelectionRun"] = relationship(back_populates="call_selections")
    call: Mapped["Call"] = relationship(back_populates="selections")
    agent: Mapped["User"] = relationship()
    shift: Mapped["Shift"] = relationship()
    analysis_runs: Mapped[list["AnalysisRun"]] = relationship(
        back_populates="call_selection",
        cascade="all, delete-orphan",
    )