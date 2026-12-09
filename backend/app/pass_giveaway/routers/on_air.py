"""On-air DJ schedule API endpoints."""

from dataclasses import asdict
from datetime import datetime, timezone
from typing import Literal, Optional

import asyncio

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import check_dj_access
from app.database import get_db
from app.pass_giveaway.schemas.on_air import (
    CallerLookup,
    OnAirIdentity as OnAirIdentitySchema,
    OnAirResponse,
    SpinMatch as SpinMatchSchema,
    SpinMatchShow,
    StaffCaller as StaffCallerSchema,
    StationIdMatch as StationIdMatchSchema,
    StationIdMatchRef,
    StationIdRecording as StationIdRecordingSchema,
    StationIdVote as StationIdVoteData,
)
from app.pass_giveaway.services.caller_lookup import staff_callers
from app.models.station_id import StationIdArtist
from app.pass_giveaway.services import station_id_matches
from app.pass_giveaway.services.musicbrainz_fetch import ServerFetch
from app.pass_giveaway.services.on_air_identity import (
    OnAirIdentity,
    credit,
    dj_identity,
    on_air,
)
from app.pass_giveaway.services.spin_match_service import SpinMatchService
from app.pass_giveaway.services.tracking import (
    DjTracking,
    dj_tracking,
    record_spin_action,
    record_spin_suggestions,
    record_station_id_notices,
)
from app.pass_giveaway.guest_redaction import GuestRedactingRoute

router = APIRouter(prefix="/api/dj", tags=["dj"], route_class=GuestRedactingRoute)


def _identity(identity) -> Optional[OnAirIdentitySchema]:
    return OnAirIdentitySchema(**asdict(identity)) if identity is not None else None


@router.get("/on-air", response_model=OnAirResponse)
async def get_on_air(
    dj_access: bool = Depends(check_dj_access),
    db: Session = Depends(get_db),
):
    """
    Who is on air now and next, from the cached Spinitron schedule and recent
    spins (see `on_air_identity`).
    """
    now = datetime.now(timezone.utc)
    state = await on_air(db, now)
    current, upcoming = state.current, state.next
    return OnAirResponse(
        current=_identity(state.identity),
        current_title=current.title if current else None,
        current_ends_at=current.end if current else None,
        next=_identity(upcoming.identity if upcoming else None),
        next_starts_at=upcoming.start if upcoming else None,
        can_switch_early=state.can_switch_early(now),
    )


@router.get("/caller-lookup", response_model=CallerLookup)
def caller_lookup(
    phone: str,
    dj_access: bool = Depends(check_dj_access),
    db: Session = Depends(get_db),
):
    """
    Who a number calling the studio belongs to, for the DJ pages' caller ID
    notices: the names of current staff with that number. Open to the DJ
    studio without a login, so it never returns a phone number or email.
    """
    return CallerLookup(
        staff=[StaffCallerSchema(**asdict(s)) for s in staff_callers(db, phone)]
    )


@router.get("/spin-matches", response_model=list[SpinMatchSchema])
async def get_spin_matches(
    dj_access: bool = Depends(check_dj_access),
    dj: Optional[DjTracking] = Depends(dj_tracking),
    identity: Optional[OnAirIdentity] = Depends(dj_identity),
    db: Session = Depends(get_db),
):
    """Return current spins that match a show the on-air DJ can give passes away for.

    Meant to be polled roughly once a minute from the DJ view. Every current
    match is returned on every call — including to every other open DJ tab —
    until the caller dismisses it (or clicks through) via
    POST /spin-matches/{spin_id}/dismiss, so the DJ view is responsible for
    not re-displaying a match it's already shown.
    """
    matches = await SpinMatchService.get_current_matches(db, identity)
    # KALX Staff Analytics counts each match once, the first time it's offered
    record_spin_suggestions(db, dj, [(m.spin_id, m.show.id) for m in matches])
    return [
        SpinMatchSchema(
            spin_id=m.spin_id,
            artist=m.artist,
            song=m.song,
            image=m.image,
            show=SpinMatchShow(
                id=m.show.id,
                event_name=m.show.event_name,
                venue_name=m.show.venue.name,
                show_date=m.show.show_date,
            ),
        )
        for m in matches
    ]


@router.post("/spin-matches/{spin_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_spin_match(
    spin_id: int,
    show_id: int,
    action: Optional[Literal["dismissed", "clicked"]] = None,
    dj_access: bool = Depends(check_dj_access),
    db: Session = Depends(get_db),
):
    """Mark one spin/show match as dismissed so it stops being returned.

    Called when a DJ dismisses a spin-match toast or clicks through to the
    show. Takes effect for every open DJ tab, not just the caller's, as soon
    as each tab's next GET /spin-matches poll runs. A spin_id that matched
    multiple shows needs one call per show_id — dismissing one leaves the
    others showing.

    *action* says whether the DJ dismissed the popup or clicked through, for
    KALX Staff Analytics.
    """
    SpinMatchService.dismiss(db, spin_id=spin_id, show_id=show_id)
    if action:
        record_spin_action(db, spin_id, show_id, action)


async def _recent_spins(db: Session) -> list[dict]:
    if not SpinMatchService.is_configured():
        return []
    try:
        return await SpinMatchService.recent_spins(db)
    except Exception:
        return []


@router.get("/station-id-matches", response_model=list[StationIdMatchSchema])
async def get_station_id_matches(
    dj_access: bool = Depends(check_dj_access),
    dj: Optional[DjTracking] = Depends(dj_tracking),
    identity: Optional[OnAirIdentity] = Depends(dj_identity),
    db: Session = Depends(get_db),
):
    """
    Recently played artists we have station IDs from (station ID spec), polled
    by the DJ pages with the pass-pair spin matches. Every current match is
    returned on every call until someone dismisses it.
    """
    spins = await _recent_spins(db)
    if not spins:
        return []
    persona_id, _ = credit(identity)
    matches = await asyncio.to_thread(
        station_id_matches.current_matches,
        db,
        ServerFetch(db),
        spins,
        station_id_matches.voter_key(persona_id),
    )
    # KALX Staff Analytics counts each notification once, the first time it's sent
    record_station_id_notices(db, dj, [(m.spin_id, m.artist_id) for m in matches])
    db.commit()
    return [
        StationIdMatchSchema(
            spin_id=m.spin_id,
            spin_artist=m.spin_artist,
            spin_song=m.spin_song,
            artist_id=m.artist_id,
            artist_name=m.artist_name,
            member_name=m.member_name,
            recordings=[StationIdRecordingSchema(**asdict(r)) for r in m.recordings],
            ambiguous=m.ambiguous,
            candidate_name=m.candidate_name,
            candidate_disambiguation=m.candidate_disambiguation,
            vote=m.vote,
        )
        for m in matches
    ]


@router.post("/station-id-matches/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_station_id_match(
    data: StationIdMatchRef,
    dj_access: bool = Depends(check_dj_access),
    db: Session = Depends(get_db),
):
    """Stop showing a station ID notification, in every open DJ tab."""
    station_id_matches.dismiss(db, data.spin_id, data.artist_id)
    db.commit()


@router.post("/station-id-matches/vote", status_code=status.HTTP_204_NO_CONTENT)
async def vote_on_station_id_match(
    data: StationIdVoteData,
    dj_access: bool = Depends(check_dj_access),
    identity: Optional[OnAirIdentity] = Depends(dj_identity),
    x_forwarded_user: Optional[str] = Header(None, alias="X-Forwarded-User"),
    db: Session = Depends(get_db),
):
    """
    Vote that a notification's spin is the same band as the station ID's, a
    different one, or that the station ID isn't from an artist. Credited to
    who is on air, and to the signed-in staff member if there is one.
    """
    spin = next((s for s in await _recent_spins(db) if s["id"] == data.spin_id), None)
    artist = db.get(StationIdArtist, data.artist_id)
    if spin is None or artist is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="That notification is no longer current",
        )
    persona_id, _ = credit(identity)
    staff = station_id_matches.staff_by_email(db, x_forwarded_user)
    await asyncio.to_thread(
        station_id_matches.vote,
        db,
        ServerFetch(db),
        spin,
        artist,
        data.kind,
        persona_id,
        staff,
    )
    db.commit()
