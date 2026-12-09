"""
Station ID notifications on the DJ pages
(docs/pass-giveaway/specs/station-id-spins/plan.md, "Matching spins").

A spin matches a station ID artist, or a band member alias, whose `name_key`
is the spin's artist's (exact names only, decision 24; a "Last, First" spin
artist is flipped too; never split, decision 26). Each match is then
checked against the notification rule:

1. Not an artist, or the lookup unsure it's an artist and nobody corrected
   it: no notification.
2. The identity is settled (a correction or votes), there's nothing to tell
   apart, or the lookup is sure: a plain notification.
3. Otherwise the spin's own MusicBrainz artist is worked out (its ISRC, then
   its release and artist) and compared: the best candidate gives a plain
   notification, a candidate voted out gives none, and anything else asks
   the DJ whether it's the same band.

Like the pass-pair spin matches, every current match is returned on every
poll until someone dismisses it.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote

from sqlalchemy.orm import Session, selectinload

from app.models.staff import Staff
from app.models.station_id import (
    LOOKUP_DONE,
    STUDIO_VOTER,
    VOTE_DIFFERENT,
    VOTE_NOT_ARTIST,
    VOTE_SAME,
    DismissedStationIdMatch,
    StationIdArtist,
    StationIdVote,
)
from app.pass_giveaway.services import station_id_lookup as lookup
from app.pass_giveaway.services import station_ids
from app.pass_giveaway.services.station_id_titles import flip_last_first, name_key

logger = logging.getLogger(__name__)

# Set from the Phase 1 run (see "Thresholds" in the spec).
ARTIST_THRESHOLD = 0.5
IDENTITY_THRESHOLD = 0.9

# Only needs to outlast how far back the spins go (15 minutes).
DISMISSED_RETENTION = timedelta(hours=1)

# How long before the nightly job tries again to work out a vote's spin.
RESOLUTION_RETRY = timedelta(hours=20)

VOTE_KINDS = (VOTE_SAME, VOTE_DIFFERENT, VOTE_NOT_ARTIST)


@dataclass
class Recording:
    title: str
    length_seconds: float
    is_legal: bool


@dataclass
class StationIdMatch:
    """One station ID notification: a spin and an artist it matched."""

    spin_id: int
    spin_artist: str
    spin_song: str
    artist_id: int
    # The station ID artist (a band), and the member it matched through, if any
    artist_name: str
    member_name: Optional[str]
    recordings: list[Recording]
    # Whether to ask the DJ if it's the same band
    ambiguous: bool = False
    candidate_name: Optional[str] = None
    candidate_disambiguation: Optional[str] = None
    # The DJ's earlier vote on this spin and artist, if any
    vote: Optional[str] = None


def spin_keys(artist: str) -> set[str]:
    """The `name_key`s a spin's artist matches on: as written, and flipped."""
    keys = {name_key(artist)}
    flipped = flip_last_first(artist)
    if flipped:
        keys.add(name_key(flipped))
    return {k for k in keys if k}


def _artist_credits(data: Optional[dict], container: str) -> list[dict]:
    """Every artist credited on the recordings or releases in *data*."""
    credits = []
    for item in (data or {}).get(container, []):
        for credit in item.get("artist-credit") or []:
            if isinstance(credit, dict) and credit.get("artist"):
                credits.append(credit["artist"])
    return credits


def _the_artist(credits: list[dict], keys: set[str]) -> Optional[str]:
    """The one credited artist named as the spin's artist, if exactly one."""
    ids = {a["id"] for a in credits if name_key(a.get("name", "")) in keys and a.get("id")}
    return ids.pop() if len(ids) == 1 else None


def resolve_spin(fetch: lookup.Fetch, spin: dict) -> Optional[str]:
    """The spin's MusicBrainz artist: from its ISRC, then its release and artist.

    :param spin: A cached spin, with "artist" and maybe "isrc" and "release".
    :returns: The artist's MusicBrainz ID, or None if it can't be told.
    :raises httpx.HTTPError: When MusicBrainz fails.
    """
    keys = spin_keys(spin.get("artist") or "")
    if not keys:
        return None
    isrc = (spin.get("isrc") or "").strip().upper()
    if isrc:
        data = fetch(
            f"{lookup.MUSICBRAINZ_API}/isrc/{quote(isrc)}?inc=artist-credits&fmt=json"
        )
        found = _the_artist(_artist_credits(data, "recordings"), keys)
        if found:
            return found
    release = lookup.search_query(spin.get("release") or "")
    artist = lookup.search_query(spin.get("artist") or "")
    if release and artist:
        query = f"release:{release} AND artist:{artist}"
        data = fetch(
            f"{lookup.MUSICBRAINZ_API}/release/?query={quote(query)}&limit=10&fmt=json"
        )
        return _the_artist(_artist_credits(data, "releases"), keys)
    return None


def _safe_resolve(fetch: lookup.Fetch, spin: dict) -> Optional[str]:
    try:
        return resolve_spin(fetch, spin)
    except Exception:
        logger.warning("Couldn't work out spin %s's MusicBrainz artist", spin.get("id"))
        return None


def _recordings(band: StationIdArtist) -> list[Recording]:
    """The band's recordings, legal first, as the DJ sees them (decision 12)."""
    return [
        Recording(r.title, r.length_seconds, r.is_legal)
        for r in sorted(band.recordings, key=lambda r: (not r.is_legal, r.title.lower()))
    ]


def _decide(
    fetch: lookup.Fetch,
    spin: dict,
    artist: StationIdArtist,
    votes: list[StationIdVote],
    resolved: dict[int, Optional[str]],
) -> Optional[tuple[bool, Optional[dict]]]:
    """Apply the notification rule to one match.

    :param resolved: Spins already worked out in this poll, by ID.
    :returns: None for no notification, else (ambiguous, the best candidate).
    """
    result = station_ids.effective(artist, votes)
    if result.is_artist is not True:
        return None
    corrected = artist.override_is_artist is True or result.source == "votes"
    if (
        not corrected
        and artist.artist_confidence is not None
        and artist.artist_confidence < ARTIST_THRESHOLD
    ):
        return None
    if result.settled or not result.musicbrainz_id:
        return False, None
    candidates = artist.candidates or []
    best = next((c for c in candidates if c["id"] == result.musicbrainz_id), None)
    if len(candidates) <= 1 or (artist.identity_confidence or 0) >= IDENTITY_THRESHOLD:
        return False, best
    if spin["id"] not in resolved:
        resolved[spin["id"]] = _safe_resolve(fetch, spin)
    spin_artist = resolved[spin["id"]]
    if spin_artist == result.musicbrainz_id:
        return False, best
    if spin_artist and spin_artist in station_ids.tally(votes).voted_out():
        return None
    return True, best


def current_matches(
    db: Session, fetch: lookup.Fetch, spins: list[dict], voter_key: str
) -> list[StationIdMatch]:
    """Every station ID notification for *spins* that hasn't been dismissed.

    :param voter_key: Who's asking (the on-air persona, or "studio"), to show
        their earlier vote.
    """
    by_key: dict[str, list[dict]] = {}
    for spin in spins:
        for key in spin_keys(spin.get("artist") or ""):
            by_key.setdefault(key, []).append(spin)
    if not by_key:
        return []
    artists = (
        db.query(StationIdArtist)
        .filter(
            StationIdArtist.name_key.in_(list(by_key)),
            StationIdArtist.active.is_(True),
            StationIdArtist.lookup_status == LOOKUP_DONE,
        )
        .options(
            selectinload(StationIdArtist.band).selectinload(StationIdArtist.recordings),
            selectinload(StationIdArtist.recordings),
        )
        .all()
    )
    if not artists:
        return []
    spin_ids = [s["id"] for s in spins]
    dismissed = {
        (d.spin_id, d.artist_id)
        for d in db.query(DismissedStationIdMatch).filter(
            DismissedStationIdMatch.spin_id.in_(spin_ids)
        )
    }
    band_ids = {a.alias_of_id or a.id for a in artists}
    votes = station_ids.votes_by_artist(db, {a.id for a in artists} | band_ids)
    mine = {
        (v.spin_id, v.artist_id): v.kind
        for vs in votes.values()
        for v in vs
        if v.voter_key == voter_key and v.spin_id in spin_ids
    }

    matches: list[StationIdMatch] = []
    resolved: dict[int, Optional[str]] = {}
    for artist in sorted(artists, key=lambda a: a.id):
        band = artist.band or artist
        if not band.active or not band.recordings:
            continue
        # "Not an artist" votes are about the recordings, so they're the band's.
        artist_votes = votes.get(artist.id, [])
        if artist.alias_of_id:
            band_result = station_ids.effective(band, votes.get(band.id, []))
            if band_result.is_artist is False:
                continue
        seen_spins = set()
        for spin in by_key.get(artist.name_key, []):
            if spin["id"] in seen_spins or (spin["id"], artist.id) in dismissed:
                continue
            seen_spins.add(spin["id"])
            decision = _decide(fetch, spin, artist, artist_votes, resolved)
            if decision is None:
                continue
            ambiguous, best = decision
            matches.append(
                StationIdMatch(
                    spin_id=spin["id"],
                    spin_artist=spin.get("artist") or "",
                    spin_song=spin.get("song") or "",
                    artist_id=artist.id,
                    artist_name=band.name,
                    member_name=artist.name if artist.alias_of_id else None,
                    recordings=_recordings(band),
                    ambiguous=ambiguous,
                    candidate_name=(best or {}).get("name") if ambiguous else None,
                    candidate_disambiguation=(
                        (best or {}).get("disambiguation") or None if ambiguous else None
                    ),
                    vote=mine.get((spin["id"], artist.id))
                    or mine.get((spin["id"], band.id)),
                )
            )
    prune_dismissed(db)
    return matches


def dismiss(db: Session, spin_id: int, artist_id: int) -> None:
    """Stop showing a notification in every DJ tab. Idempotent. Doesn't commit."""
    if db.get(DismissedStationIdMatch, (spin_id, artist_id)) is None:
        db.add(
            DismissedStationIdMatch(
                spin_id=spin_id,
                artist_id=artist_id,
                dismissed_at=datetime.now(timezone.utc),
            )
        )


def prune_dismissed(db: Session) -> None:
    cutoff = datetime.now(timezone.utc) - DISMISSED_RETENTION
    db.query(DismissedStationIdMatch).filter(
        DismissedStationIdMatch.dismissed_at < cutoff
    ).delete()


def voter_key(persona_id: Optional[int]) -> str:
    """Votes count once per persona, and once for everyone with none on air."""
    return str(persona_id) if persona_id is not None else STUDIO_VOTER


def staff_by_email(db: Session, email: Optional[str]) -> Optional[Staff]:
    if not email:
        return None
    return db.query(Staff).filter(Staff.email == email).first()


def vote(
    db: Session,
    fetch: lookup.Fetch,
    spin: dict,
    artist: StationIdArtist,
    kind: str,
    persona_id: Optional[int],
    staff: Optional[Staff],
) -> StationIdVote:
    """Record (or change) a vote on a notification. Doesn't commit.

    "Same band" and "different band" are votes on the artist the spin
    matched (a member alias has its own identity); "not an artist" is on
    the band, since it's about the recordings.

    :raises ValueError: For an unknown kind.
    """
    if kind not in VOTE_KINDS:
        raise ValueError(f"Unknown vote {kind!r}")
    target = (artist.band or artist) if kind == VOTE_NOT_ARTIST else artist
    # One vote per spin and notification: a changed mind replaces the old one.
    for other in {artist.id, (artist.band or artist).id} - {target.id}:
        db.query(StationIdVote).filter(
            StationIdVote.spin_id == spin["id"], StationIdVote.artist_id == other
        ).delete()
    row = (
        db.query(StationIdVote)
        .filter(StationIdVote.spin_id == spin["id"], StationIdVote.artist_id == target.id)
        .first()
    )
    if row is None:
        row = StationIdVote(spin_id=spin["id"], artist_id=target.id)
        db.add(row)
    row.kind = kind
    row.spin_artist = spin.get("artist") or ""
    row.spin_song = spin.get("song")
    row.spin_release = spin.get("release")
    row.spin_label = spin.get("label")
    row.spin_isrc = spin.get("isrc")
    row.persona_id = persona_id
    row.staff_id = staff.id if staff else row.staff_id
    row.voter_key = voter_key(persona_id)
    if kind != VOTE_NOT_ARTIST and not row.spin_musicbrainz_id:
        row.spin_musicbrainz_id = _safe_resolve(fetch, spin)
        row.resolution_attempted_at = datetime.now(timezone.utc)
    db.flush()
    return row


def unresolved_votes(db: Session) -> list[StationIdVote]:
    """Votes whose spin couldn't be worked out, due another try."""
    cutoff = datetime.now(timezone.utc) - RESOLUTION_RETRY
    return (
        db.query(StationIdVote)
        .filter(
            StationIdVote.kind.in_([VOTE_SAME, VOTE_DIFFERENT]),
            StationIdVote.spin_musicbrainz_id.is_(None),
            (StationIdVote.resolution_attempted_at.is_(None))
            | (StationIdVote.resolution_attempted_at < cutoff),
        )
        .order_by(StationIdVote.id)
        .all()
    )


def resolve_votes(db: Session, fetch: lookup.Fetch, keep_going) -> int:
    """Try again to work out the spins of votes that couldn't be (nightly).

    :raises httpx.HTTPError: When MusicBrainz fails (stop for tonight).
    :returns: How many votes were tried.
    """
    tried = 0
    for row in unresolved_votes(db):
        if not keep_going():
            break
        spin = {
            "id": row.spin_id,
            "artist": row.spin_artist,
            "release": row.spin_release,
            "isrc": row.spin_isrc,
        }
        row.spin_musicbrainz_id = resolve_spin(fetch, spin)
        row.resolution_attempted_at = datetime.now(timezone.utc)
        db.commit()
        tried += 1
    return tried
