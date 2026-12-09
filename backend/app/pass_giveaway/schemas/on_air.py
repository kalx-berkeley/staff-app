"""Pydantic schemas for the on-air DJ schedule API."""

from datetime import date

from typing import Literal

from pydantic import BaseModel

from app.common.schemas.types import UtcDatetime


class OnAirIdentity(BaseModel):
    """
    Who is on air: a persona, or a show (with a music show slot's DJ persona).
    """

    # "persona", or the show's category
    kind: Literal["persona", "music", "talk"]
    # The show's name, or the persona's
    name: str
    persona_id: int | None = None
    persona_name: str | None = None
    specialty_show_id: int | None = None


class OnAirResponse(BaseModel):
    """Who is on air now and next, from the Spinitron schedule and recent spins."""

    # Who giveaways are credited to now; None for no one (a placeholder
    # persona such as KALX Overnights, a gap, or Spinitron unavailable)
    current: OnAirIdentity | None = None
    # Spinitron's title for the current slot, so the page can name a slot
    # that is no one
    current_title: str | None = None
    # When the current slot ends, so the page can look again then
    current_ends_at: UtcDatetime | None = None
    # The next slot, when its start is known
    next: OnAirIdentity | None = None
    next_starts_at: UtcDatetime | None = None
    # Whether the page may offer "I'm <next> — switch now" (the next slot is
    # someone else and starts within 10 minutes)
    can_switch_early: bool = False


class SpinMatchShow(BaseModel):
    """The show a played spin matched, lean enough for a DJ-view popup."""

    id: int
    event_name: str
    venue_name: str
    show_date: date


class SpinMatch(BaseModel):
    """A recently played spin matching a show with passes still to give away."""

    spin_id: int
    artist: str
    song: str
    image: str | None = None
    show: SpinMatchShow


class StationIdRecording(BaseModel):
    """A station ID recording, as the DJ sees it (station ID spec, decision 12)."""

    title: str
    length_seconds: float
    is_legal: bool


class StationIdMatch(BaseModel):
    """A recently played spin's artist that we have station IDs from."""

    spin_id: int
    spin_artist: str
    spin_song: str
    artist_id: int
    # The band the station IDs are from, and the member the spin matched
    # through ("Andy Bell of Ride"), if any
    artist_name: str
    member_name: str | None = None
    # Legal first
    recordings: list[StationIdRecording]
    # Whether to ask if it's the same band as the candidate below
    ambiguous: bool
    candidate_name: str | None = None
    candidate_disambiguation: str | None = None
    # This studio's earlier vote on the notification, if any
    vote: Literal["same", "different", "not_artist"] | None = None


class StationIdMatchRef(BaseModel):
    spin_id: int
    artist_id: int


class StationIdVote(StationIdMatchRef):
    kind: Literal["same", "different", "not_artist"]


class StaffCaller(BaseModel):
    """
    A current staff member calling the studio: only their names, never
    their phone number or email (caller ID decision 17).
    """

    name: str
    dj_names: list[str]


class CallerLookup(BaseModel):
    """Who a calling number belongs to."""

    # Current staff with this number; usually none or one
    staff: list[StaffCaller]
