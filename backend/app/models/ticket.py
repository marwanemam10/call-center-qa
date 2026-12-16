from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.call import Call


class TicketCategory(Base):
    __tablename__ = "ticket_categories"

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)

    # Relationships
    subcategories: Mapped[list["TicketSubcategory"]] = relationship(
        back_populates="category",
        cascade="all, delete-orphan",
    )


class TicketSubcategory(Base):
    __tablename__ = "ticket_subcategories"
    __table_args__ = (
        UniqueConstraint("category_id", "name", name="category_name"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    category_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ticket_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    avg_duration_min: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    target_duration_min: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        server_default="true",
        default=True,
        nullable=False,
    )

    # Relationships
    category: Mapped["TicketCategory"] = relationship(back_populates="subcategories")
    tickets: Mapped[list["Ticket"]] = relationship(back_populates="subcategory")


class Ticket(TimestampMixin, Base):
    __tablename__ = "tickets"
    __table_args__ = (
        CheckConstraint(
            "resolution_status IN ('open', 'resolved', 'escalated')",
            name="resolution_status_allowed",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )
    subcategory_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ticket_subcategories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    is_complaint: Mapped[bool] = mapped_column(
        Boolean,
        server_default="false",
        default=False,
        nullable=False,
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_status: Mapped[str] = mapped_column(String(32), nullable=False)

    # Relationships
    subcategory: Mapped["TicketSubcategory"] = relationship(back_populates="tickets")
    calls: Mapped[list["Call"]] = relationship(back_populates="ticket")