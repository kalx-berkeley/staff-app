"""add station ID recordings, artists and title corrections

Phase 2, part 1 of docs/pass-giveaway/specs/station-id-spins/plan.md: the
DAD's station ID recordings (replaced by each upload), the
artists they're from (kept by name, with their MusicBrainz lookup and
corrections), which artists each recording is from, and title corrections.

Revision ID: d4a8c2e6f0b1
Revises: c9e5a1b3d7f4
Create Date: 2026-12-09 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "d4a8c2e6f0b1"
down_revision: Union[str, None] = "c9e5a1b3d7f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "station_id_artists",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("name_key", sa.String(), nullable=False),
        sa.Column(
            "alias_of_id",
            sa.Integer(),
            sa.ForeignKey("station_id_artists.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("readings", sa.JSON(), nullable=False),
        sa.Column("member_readings", sa.JSON(), nullable=False),
        sa.Column("lookup_status", sa.String(), nullable=False),
        sa.Column("looked_up_at", sa.DateTime(), nullable=True),
        sa.Column("lookup_is_artist", sa.Boolean(), nullable=True),
        sa.Column("artist_confidence", sa.Float(), nullable=True),
        sa.Column("lookup_musicbrainz_id", sa.String(), nullable=True),
        sa.Column("identity_confidence", sa.Float(), nullable=True),
        sa.Column("candidates", sa.JSON(), nullable=False),
        sa.Column("possible_misspelling", sa.JSON(), nullable=True),
        sa.Column("reasons", sa.Text(), nullable=True),
        sa.Column("split_into", sa.JSON(), nullable=True),
        sa.Column("override_is_artist", sa.Boolean(), nullable=True),
        sa.Column("override_musicbrainz_id", sa.String(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_station_id_artists_id", "station_id_artists", ["id"])
    op.create_index("ix_station_id_artists_name_key", "station_id_artists", ["name_key"])
    op.create_index(
        "ix_station_id_artists_alias_of_id", "station_id_artists", ["alias_of_id"]
    )
    op.create_index(
        "ix_station_id_artists_lookup_status", "station_id_artists", ["lookup_status"]
    )

    op.create_table(
        "station_id_recordings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("length_seconds", sa.Float(), nullable=False),
        sa.Column("is_legal", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_station_id_recordings_id", "station_id_recordings", ["id"])
    op.create_index("ix_station_id_recordings_title", "station_id_recordings", ["title"])

    op.create_table(
        "station_id_recording_artists",
        sa.Column(
            "recording_id",
            sa.Integer(),
            sa.ForeignKey("station_id_recordings.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "artist_id",
            sa.Integer(),
            sa.ForeignKey("station_id_artists.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index(
        "ix_station_id_recording_artists_artist_id",
        "station_id_recording_artists",
        ["artist_id"],
    )

    op.create_table(
        "station_id_title_corrections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("artist_names", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index(
        "ix_station_id_title_corrections_id", "station_id_title_corrections", ["id"]
    )
    op.create_index(
        "ix_station_id_title_corrections_title",
        "station_id_title_corrections",
        ["title"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_table("station_id_title_corrections")
    op.drop_table("station_id_recording_artists")
    op.drop_table("station_id_recordings")
    op.drop_table("station_id_artists")
