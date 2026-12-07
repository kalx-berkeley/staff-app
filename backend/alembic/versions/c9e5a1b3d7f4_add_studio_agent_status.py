"""add studio agent status

Whether caller ID works in the DJ studio, as the DJ pages report it, and
what the webmaster was last told (docs/pass-giveaway/specs/caller-id/plan.md,
decision 14).

Revision ID: c9e5a1b3d7f4
Revises: b8d4f0a2c6e3
Create Date: 2026-12-07 16:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "c9e5a1b3d7f4"
down_revision: Union[str, None] = "b8d4f0a2c6e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "studio_agent_status",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reported_state", sa.String(), nullable=False, server_default="ok"),
        sa.Column("reported_since", sa.DateTime(), nullable=True),
        sa.Column("detail", sa.String(), nullable=True),
        sa.Column("notified_state", sa.String(), nullable=False, server_default="ok"),
        sa.Column("agent_version", sa.String(), nullable=True),
        sa.Column("last_report_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("studio_agent_status")
