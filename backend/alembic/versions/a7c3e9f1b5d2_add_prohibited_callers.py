"""add prohibited callers

Phone numbers of abusive callers, with dated notes, that the DJ studio is
warned about when they ring (docs/pass-giveaway/specs/caller-id/plan.md).

Revision ID: a7c3e9f1b5d2
Revises: d9e3b7a1f4c2
Create Date: 2026-12-07 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "a7c3e9f1b5d2"
down_revision: Union[str, None] = "d9e3b7a1f4c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "prohibited_callers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("number", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("removed_at", sa.DateTime(), nullable=True),
        sa.Column("removed_by", sa.String(), nullable=True),
    )
    op.create_index("ix_prohibited_callers_id", "prohibited_callers", ["id"])
    op.create_index(
        "ix_prohibited_callers_number", "prohibited_callers", ["number"], unique=True
    )
    op.create_table(
        "prohibited_caller_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "caller_id",
            sa.Integer(),
            sa.ForeignKey("prohibited_callers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("persona_id", sa.Integer(), nullable=True),
        sa.Column(
            "specialty_show_id",
            sa.Integer(),
            sa.ForeignKey("specialty_shows.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("author_email", sa.String(), nullable=True),
    )
    op.create_index("ix_prohibited_caller_notes_id", "prohibited_caller_notes", ["id"])
    op.create_index(
        "ix_prohibited_caller_notes_caller_id", "prohibited_caller_notes", ["caller_id"]
    )


def downgrade() -> None:
    op.drop_table("prohibited_caller_notes")
    op.drop_table("prohibited_callers")
