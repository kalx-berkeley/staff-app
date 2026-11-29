"""add expects_band_tags to venues and promoters

Promotions reps are reminded to tag the bands in the event name when they
publish a show, unless its promoter or venue turns the reminder off.

Revision ID: b6e2d9a4f1c7
Revises: a3d7f1c9e5b8
Create Date: 2026-11-29 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "b6e2d9a4f1c7"
down_revision: Union[str, None] = "a3d7f1c9e5b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("venues", "promoters"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.add_column(
                sa.Column(
                    "expects_band_tags",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.true(),
                )
            )


def downgrade() -> None:
    for table in ("promoters", "venues"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column("expects_band_tags")
