"""add contacts_restricted to venues and promoters

A site admin can restrict a venue's or promoter's contacts so that only site
admins and that venue's or promoter's own promotions reps can see them.

Revision ID: d9e3b7a1f4c2
Revises: c4f8a2d6e9b1
Create Date: 2026-12-05 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "d9e3b7a1f4c2"
down_revision: Union[str, None] = "c4f8a2d6e9b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("venues", "promoters"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.add_column(
                sa.Column(
                    "contacts_restricted",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                )
            )


def downgrade() -> None:
    for table in ("promoters", "venues"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column("contacts_restricted")
