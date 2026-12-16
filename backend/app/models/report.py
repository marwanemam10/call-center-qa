from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class WeeklyReport(Base):
    __tablename__ = "weekly_reports"
    __table_args__ = (
        CheckConstraint(
            "trend IN ('improving', 'stable', 'declining')",
            name="trend_allowed",
        ),
        CheckConstraint(
            "status IN ('generated', 'sent', 'failed')",
            name="status_allowed",
        ),
        UniqueConstraint(
            "agent_id",
            "week_start",
            name="agent_week_start",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    agent_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    week_end: Mapped[date] = mapped_column(Date, nullable=False)
    calls_evaluated: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    previous_avg_score: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2),
        nullable=True,
    )
    trend: Mapped[str] = mapped_column(String(32), nullable=False)
    narrative: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    agent: Mapped["User"] = relationship(back_populates="weekly_reports")


class MonthlyReport(Base):
    __tablename__ = "monthly_reports"
    __table_args__ = (
        CheckConstraint(
            "status IN ('generated', 'sent', 'failed')",
            name="status_allowed",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    month: Mapped[date] = mapped_column(Date, unique=True, nullable=False)
    total_analyzed_calls: Mapped[int] = mapped_column(Integer, nullable=False)
    employees_evaluated: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    previous_avg_score: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 2),
        nullable=True,
    )
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    narrative: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )