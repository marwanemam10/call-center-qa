from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Identity, String, func
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.call import Call
    from app.models.selection import SelectionRun


class Shift(Base):
    __tablename__ = "shifts"
    __table_args__ = (
        CheckConstraint("end_at > start_at", name="end_after_start"),
        ExcludeConstraint(
            (func.tstzrange(mapped_column("start_at"), mapped_column("end_at")), "&&"),
            name="excl_shifts_no_overlap",
            using="gist",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships
    calls: Mapped[list["Call"]] = relationship(back_populates="shift")
    selection_runs: Mapped[list["SelectionRun"]] = relationship(back_populates="shift")