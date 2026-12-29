from datetime import time
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, Identity, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.call import Call
    from app.models.selection import SelectionRun


class Shift(Base):
    __tablename__ = "shifts"
    __table_args__ = (
        CheckConstraint("start_at <> end_at", name="distinct_times"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    start_at: Mapped[time] = mapped_column(Time(timezone=False), nullable=False)
    end_at: Mapped[time] = mapped_column(Time(timezone=False), nullable=False)

    # Relationships
    calls: Mapped[list["Call"]] = relationship(back_populates="shift")
    selection_runs: Mapped[list["SelectionRun"]] = relationship(back_populates="shift")
