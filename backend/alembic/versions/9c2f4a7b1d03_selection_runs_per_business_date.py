"""selection_runs per business date

Revision ID: 9c2f4a7b1d03
Revises: ff608ffcffa8
Create Date: 2026-12-31

Makes selection runs independent per (business_date, shift_id) while still allowing
an existing 'failed' run to be retried on the same day.
No seed/dummy data: existing rows only get business_date derived from started_at.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "9c2f4a7b1d03"
down_revision: Union[str, Sequence[str], None] = "ff608ffcffa8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("selection_runs", sa.Column("business_date", sa.Date(), nullable=True))

    # Derive from existing started_at in Africa/Cairo. If the run happened after
    # midnight for an overnight shift (e.g. 16:00 -> 00:00), its calls belong to
    # the previous business date.
    op.execute(
        """
        UPDATE selection_runs sr
        SET business_date = (
            (sr.started_at AT TIME ZONE 'Africa/Cairo')::date
            - CASE
                WHEN (sr.started_at AT TIME ZONE 'Africa/Cairo')::time < s.start_at
                THEN 1 ELSE 0
              END
        )
        FROM shifts s
        WHERE s.id = sr.shift_id
        """
    )
    op.alter_column(
        "selection_runs", "business_date", existing_type=sa.Date(), nullable=False
    )

    # Replaces "one completed run per shift ever" with "one active run per
    # (business_date, shift_id)", leaving 'failed' rows retryable.
    op.drop_index(
        "uq_selection_runs_completed_shift",
        table_name="selection_runs",
        postgresql_where=sa.text("status = 'completed'"),
    )
    op.create_index(
        "uq_selection_runs_active_shift_date",
        "selection_runs",
        ["business_date", "shift_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('running', 'completed')"),
    )
    op.create_index("ix_selection_runs_business_date", "selection_runs", ["business_date"])


def downgrade() -> None:
    op.drop_index("ix_selection_runs_business_date", table_name="selection_runs")
    op.drop_index(
        "uq_selection_runs_active_shift_date",
        table_name="selection_runs",
        postgresql_where=sa.text("status IN ('running', 'completed')"),
    )
    # Will fail if multiple completed runs exist for the same shift on different dates.
    op.create_index(
        "uq_selection_runs_completed_shift",
        "selection_runs",
        ["shift_id"],
        unique=True,
        postgresql_where=sa.text("status = 'completed'"),
    )
    op.drop_column("selection_runs", "business_date")
