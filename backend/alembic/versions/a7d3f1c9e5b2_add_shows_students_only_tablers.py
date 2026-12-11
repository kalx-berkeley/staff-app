"""add shows.students_only_tablers

Whether a co-announce show's tabler passes are only for students: staff whose
Airtable "Status" includes "Student". Off for every existing show.

Revision ID: a7d3f1c9e5b2
Revises: f6c1a8d4e2b7
Create Date: 2026-12-11 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "a7d3f1c9e5b2"
down_revision: Union[str, None] = "f6c1a8d4e2b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("shows") as batch_op:
        batch_op.add_column(
            sa.Column(
                "students_only_tablers",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("shows") as batch_op:
        batch_op.drop_column("students_only_tablers")
