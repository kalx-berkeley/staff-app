"""add caller ID to on-air winners

The number a winner called the studio from, its line, and whether the DJ
filled the winner's phone in from it (docs/pass-giveaway/specs/caller-id/plan.md,
decision 18).

Revision ID: b8d4f0a2c6e3
Revises: a7c3e9f1b5d2
Create Date: 2026-12-07 14:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "b8d4f0a2c6e3"
down_revision: Union[str, None] = "a7c3e9f1b5d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("on_air_winners") as batch_op:
        batch_op.add_column(sa.Column("called_from", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("called_on_line", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("filled_from_caller_id", sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("on_air_winners") as batch_op:
        batch_op.drop_column("filled_from_caller_id")
        batch_op.drop_column("called_on_line")
        batch_op.drop_column("called_from")
