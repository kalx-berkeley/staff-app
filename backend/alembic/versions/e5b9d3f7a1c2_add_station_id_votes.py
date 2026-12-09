"""add station ID votes and dismissed station ID notifications

Phase 2, part 2 of docs/pass-giveaway/specs/station-id-spins/plan.md: DJs'
votes on station ID notifications, and which notifications were dismissed.

Revision ID: e5b9d3f7a1c2
Revises: d4a8c2e6f0b1
Create Date: 2026-12-09 18:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "e5b9d3f7a1c2"
down_revision: Union[str, None] = "d4a8c2e6f0b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "station_id_votes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "artist_id",
            sa.Integer(),
            sa.ForeignKey("station_id_artists.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("spin_id", sa.BigInteger(), nullable=False),
        sa.Column("spin_artist", sa.String(), nullable=False),
        sa.Column("spin_song", sa.String(), nullable=True),
        sa.Column("spin_release", sa.String(), nullable=True),
        sa.Column("spin_label", sa.String(), nullable=True),
        sa.Column("spin_isrc", sa.String(), nullable=True),
        sa.Column("spin_musicbrainz_id", sa.String(), nullable=True),
        sa.Column("resolution_attempted_at", sa.DateTime(), nullable=True),
        sa.Column("persona_id", sa.Integer(), nullable=True),
        sa.Column(
            "staff_id",
            sa.Integer(),
            sa.ForeignKey("staff.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("voter_key", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("spin_id", "artist_id"),
    )
    op.create_index("ix_station_id_votes_id", "station_id_votes", ["id"])
    op.create_index("ix_station_id_votes_artist_id", "station_id_votes", ["artist_id"])

    op.create_table(
        "dismissed_station_id_matches",
        sa.Column("spin_id", sa.BigInteger(), primary_key=True),
        sa.Column("artist_id", sa.Integer(), primary_key=True),
        sa.Column("dismissed_at", sa.DateTime(), nullable=False),
    )
    op.create_index(
        "ix_dismissed_station_id_matches_dismissed_at",
        "dismissed_station_id_matches",
        ["dismissed_at"],
    )


def downgrade() -> None:
    op.drop_table("dismissed_station_id_matches")
    op.drop_table("station_id_votes")
