"""update ticket validation result structure

Revision ID: 40933f92a2e3
Revises: 9c2f4a7b1d03
Create Date: 2026-12-31 23:41:35.479567

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '40933f92a2e3'
down_revision: Union[str, Sequence[str], None] = '9c2f4a7b1d03'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add new columns temporarily nullable.
    op.add_column(
        "ticket_validation_results",
        sa.Column("status", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "ticket_validation_results",
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )

    # 2. Preserve old boolean results.
    op.execute(
        """
        UPDATE ticket_validation_results
        SET
            status = CASE
                WHEN is_ticket_consistent IS TRUE THEN 'consistent'
                ELSE 'inconsistent'
            END,
            details = '{}'::jsonb
        """
    )

    # 3. Enforce NOT NULL after backfilling.
    op.alter_column(
        "ticket_validation_results",
        "status",
        existing_type=sa.String(length=32),
        nullable=False,
    )
    op.alter_column(
        "ticket_validation_results",
        "details",
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        nullable=False,
    )

    # 4. Restrict allowed statuses.
    op.create_check_constraint(
        "ticket_validation_status_allowed",
        "ticket_validation_results",
        "status IN ('consistent', 'inconsistent', 'needs_review')",
    )

    # 5. Remove old column.
    op.drop_column(
        "ticket_validation_results",
        "is_ticket_consistent",
    )


def downgrade() -> None:
    # Restore the old boolean column.
    op.add_column(
        "ticket_validation_results",
        sa.Column("is_ticket_consistent", sa.Boolean(), nullable=True),
    )

    op.execute(
        """
        UPDATE ticket_validation_results
        SET is_ticket_consistent = (status = 'consistent')
        """
    )

    op.alter_column(
        "ticket_validation_results",
        "is_ticket_consistent",
        existing_type=sa.Boolean(),
        nullable=False,
    )

    op.drop_constraint(
        "ticket_validation_status_allowed",
        "ticket_validation_results",
        type_="check",
    )

    op.drop_column("ticket_validation_results", "details")
    op.drop_column("ticket_validation_results", "status")
