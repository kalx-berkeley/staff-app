"""add new show defaults and a win frequency limit to promoters

Each default, when set, replaces the venue's default when a new show is
created with the promoter. The win frequency limit replaces the venue's for
the promoter's shows.

Revision ID: c4f8a2d6e9b1
Revises: b6e2d9a4f1c7
Create Date: 2026-12-04 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "c4f8a2d6e9b1"
down_revision: Union[str, None] = "b6e2d9a4f1c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = [
    ("win_frequency_days", sa.Integer),
    ("default_num_pass_pairs", sa.Integer),
    ("default_staff_pass_adjustment", sa.Integer),
    ("default_on_air_description", sa.Text),
    ("default_caller_special_instructions", sa.Text),
    ("default_staff_instructions", sa.Text),
    ("default_lottery_enabled", sa.Boolean),
    ("default_lottery_window_hours", sa.Integer),
    ("default_dj_preassign_prohibition_days", sa.Integer),
    ("default_close_hours_before_show", sa.Integer),
]


def upgrade() -> None:
    with op.batch_alter_table("promoters") as batch_op:
        for name, type_ in _COLUMNS:
            batch_op.add_column(sa.Column(name, type_(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("promoters") as batch_op:
        for name, _ in reversed(_COLUMNS):
            batch_op.drop_column(name)
