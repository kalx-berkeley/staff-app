"""add staff.lifecycle, replacing the "Active" and "🆕" statuses

Airtable's single-select "Lifecycle" field replaces two values of its "Status"
field: "Active" is now the lifecycle "Staffer", and "🆕" is "Recruit". This fills
the new column from the stored statuses, so everyone keeps their access until the
next Airtable sync, then deletes those two statuses. Someone with both is a
Staffer.

Revision ID: f6c1a8d4e2b7
Revises: e5b9d3f7a1c2
Create Date: 2026-12-09 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "f6c1a8d4e2b7"
down_revision: Union[str, None] = "e5b9d3f7a1c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Old status, new lifecycle; in this order, so "Active" wins over "🆕"
LIFECYCLES = [("🆕", "Recruit"), ("Active", "Staffer")]


def upgrade() -> None:
    """Add staff.lifecycle, filled from the statuses it replaces."""
    op.add_column("staff", sa.Column("lifecycle", sa.String(), nullable=True))
    op.create_index(op.f("ix_staff_lifecycle"), "staff", ["lifecycle"])
    conn = op.get_bind()
    for status, lifecycle in LIFECYCLES:
        conn.execute(
            sa.text(
                "UPDATE staff SET lifecycle = :lifecycle WHERE id IN"
                " (SELECT staff_id FROM staff_statuses WHERE status = :status)"
            ),
            {"lifecycle": lifecycle, "status": status},
        )
    for status, _ in LIFECYCLES:
        conn.execute(
            sa.text("DELETE FROM staff_statuses WHERE status = :status"),
            {"status": status},
        )


def downgrade() -> None:
    """Turn lifecycles back into statuses, and drop staff.lifecycle."""
    conn = op.get_bind()
    for status, lifecycle in LIFECYCLES:
        conn.execute(
            sa.text(
                "INSERT INTO staff_statuses (staff_id, status)"
                " SELECT id, :status FROM staff WHERE lifecycle = :lifecycle"
                " AND id NOT IN"
                " (SELECT staff_id FROM staff_statuses WHERE status = :status)"
            ),
            {"lifecycle": lifecycle, "status": status},
        )
    op.drop_index(op.f("ix_staff_lifecycle"), table_name="staff")
    op.drop_column("staff", "lifecycle")
