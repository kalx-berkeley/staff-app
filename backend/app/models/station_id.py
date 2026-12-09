"""
Station ID recordings and the artists they're from
(docs/pass-giveaway/specs/station-id-spins/plan.md, Phase 2).

The recordings are DAD's latest export, replaced in full by
each upload. The artists are kept by name across uploads, with their
MusicBrainz lookup and corrections, so a re-export never loses them.
"""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


# A name's lookup state: waiting for the nightly lookup, or looked up.
LOOKUP_PENDING = "pending"
LOOKUP_DONE = "done"


class StationIdArtist(Base):
    """
    One artist name a station ID can be from, or a band member alias of one.

    A band is found by its `name_key` (one band per key). An alias belongs to
    its band (`alias_of_id`) and is unique only within it, since a member can
    also have station IDs of their own.
    """

    __tablename__ = "station_id_artists"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    name_key = Column(String, nullable=False, index=True)
    alias_of_id = Column(
        Integer,
        ForeignKey("station_id_artists.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    # How the titles spell the name, tried in order by the lookup
    # ("Dead Milkmen 2", "Dead Milkmen")
    readings = Column(JSON, nullable=False, default=list)
    # Readings of the members its titles name, as of the last lookup; an
    # upload that changes them queues the band to be looked up again
    member_readings = Column(JSON, nullable=False, default=list)
    lookup_status = Column(String, nullable=False, default=LOOKUP_PENDING, index=True)
    looked_up_at = Column(DateTime, nullable=True)
    lookup_is_artist = Column(Boolean, nullable=True)
    artist_confidence = Column(Float, nullable=True)
    lookup_musicbrainz_id = Column(String, nullable=True)
    identity_confidence = Column(Float, nullable=True)
    # [{"id", "name", "disambiguation"}], best first
    candidates = Column(JSON, nullable=False, default=list)
    # {"id", "name", "disambiguation"}: a near name, when nothing matched
    possible_misspelling = Column(JSON, nullable=True)
    reasons = Column(Text, nullable=True)
    # For a joined name the lookup split ("Ian Carr & Karen Tweed"), the
    # names of its parts. Its recordings are linked to the parts instead.
    split_into = Column(JSON, nullable=True)
    override_is_artist = Column(Boolean, nullable=True)
    override_musicbrainz_id = Column(String, nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=_now, nullable=False)
    updated_at = Column(DateTime, default=_now, onupdate=_now, nullable=False)

    band = relationship("StationIdArtist", remote_side=[id], back_populates="aliases")
    aliases = relationship(
        "StationIdArtist",
        back_populates="band",
        cascade="all, delete-orphan",
        order_by="StationIdArtist.name",
    )
    recordings = relationship(
        "StationIdRecording",
        secondary="station_id_recording_artists",
        back_populates="artists",
        order_by="StationIdRecording.title",
    )


class StationIdRecording(Base):
    """One station ID recording from the latest export. Titles aren't unique."""

    __tablename__ = "station_id_recordings"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False, index=True)
    length_seconds = Column(Float, nullable=False)
    is_legal = Column(Boolean, nullable=False)

    artists = relationship(
        "StationIdArtist",
        secondary="station_id_recording_artists",
        back_populates="recordings",
        order_by="StationIdArtist.name",
    )


class StationIdRecordingArtist(Base):
    """Which artists (bands, not aliases) a recording is from."""

    __tablename__ = "station_id_recording_artists"

    recording_id = Column(
        Integer,
        ForeignKey("station_id_recordings.id", ondelete="CASCADE"),
        primary_key=True,
    )
    artist_id = Column(
        Integer,
        ForeignKey("station_id_artists.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


class StationIdTitleCorrection(Base):
    """
    The artists one exact title is from, replacing what the parser reads; an
    empty list means no artist. Orphaned while no recording has the title.
    """

    __tablename__ = "station_id_title_corrections"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False, unique=True, index=True)
    artist_names = Column(JSON, nullable=False, default=list)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=_now, nullable=False)
    updated_at = Column(DateTime, default=_now, onupdate=_now, nullable=False)
