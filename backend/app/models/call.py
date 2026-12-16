from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.selection import CallSelection
    from app.models.shift import Shift
    from app.models.ticket import Ticket
    from app.models.transcript import Transcript
    from app.models.user import User


class Call(TimestampMixin, Base):
    __tablename__ = "calls"
    __table_args__ = (
        Index("ix_calls_agent_shift", "agent_id", "shift_id"),
        Index("ix_calls_ticket_id", "ticket_id"),
        Index("ix_calls_business_date", "business_date"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    agent_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ticket_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tickets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    shift_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("shifts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    storage_uri: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    audio_format: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    business_date: Mapped[date] = mapped_column(Date, nullable=False)

    # Relationships
    agent: Mapped["User"] = relationship(back_populates="calls")
    ticket: Mapped["Ticket"] = relationship(back_populates="calls")
    shift: Mapped["Shift"] = relationship(back_populates="calls")
    transcript: Mapped["Transcript | None"] = relationship(
        back_populates="call",
        uselist=False,
    )
    selections: Mapped[list["CallSelection"]] = relationship(back_populates="call")