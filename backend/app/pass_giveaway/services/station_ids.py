"""
Station ID recordings and artists: uploads, corrections and the lookup
(docs/pass-giveaway/specs/station-id-spins/plan.md, Phase 2).

An upload is DAD's export, unedited (decision 3). It
replaces the recordings, and each recording is linked to the artists its
title reads as: its title correction's names, or the parser's reading,
matched to existing artists by `name_key` so their lookups and corrections
carry over (decisions 5 and 9). New names wait, `pending`, for the nightly
lookup (decision 7), which also splits joined names that are several artists
(decision 25) and finds the band members a spin could match on (decision 21).

The very first upload may be the enrichment script's CSV, which also imports
its lookups and overrides.
"""

import csv
import io
import logging
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.common.areas import PASS_GIVEAWAY_AREA
from app.common.services import audit_service
from app.models.station_id import (
    LOOKUP_DONE,
    LOOKUP_PENDING,
    StationIdArtist,
    StationIdRecording,
    StationIdRecordingArtist,
    StationIdTitleCorrection,
    StationIdVote,
    VOTE_DIFFERENT,
    VOTE_NOT_ARTIST,
    VOTE_SAME,
)
from app.pass_giveaway.services import station_id_lookup as lookup
from app.pass_giveaway.services.station_id_titles import (
    ParsedTitle,
    name_key,
    name_parts,
    parse_title,
)

logger = logging.getLogger(__name__)

EXPORT_COLUMNS = ["TITLE", "LENGTH", "Legal ID"]
# The enrichment script's columns, read only by the first upload
ENRICHED_COLUMNS = [
    "artist_name",
    "is_artist",
    "artist_confidence",
    "musicbrainz_id",
    "identity_confidence",
    "candidates",
]

MUSICBRAINZ_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class UploadError(ValueError):
    """An upload that can't be read at all (wrong columns, not CSV)."""


@dataclass
class UploadRow:
    """One recording from an upload."""

    line: int
    title: str
    length_seconds: float
    is_legal: bool
    # The enrichment script's columns, when the upload is its CSV
    enriched: dict = field(default_factory=dict)


@dataclass
class ParsedUpload:
    """An upload's recordings, and the rows that couldn't be read."""

    rows: list[UploadRow]
    errors: list[str]
    enriched: bool


@dataclass
class UploadSummary:
    """What an upload changes (or changed)."""

    recordings: int = 0
    added_titles: list[str] = field(default_factory=list)
    removed_titles: list[str] = field(default_factory=list)
    new_names: list[str] = field(default_factory=list)
    inactive_names: list[str] = field(default_factory=list)
    orphaned_corrections: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    imported_enriched: bool = False


@dataclass
class Effective:
    """An artist's result, from the first rule that applies (Effective identity)."""

    # None while the name waits for its lookup
    is_artist: Optional[bool]
    musicbrainz_id: Optional[str]
    # "correction", "votes", "lookup" or "pending"
    source: str
    settled: bool = False


@dataclass
class Tally:
    """An artist's votes, as the distinct voters behind each (decision 20)."""

    # Spin MusicBrainz ID (None while unresolved) to the voters who said the
    # spin's artist is the same band, or a different one
    same: dict[Optional[str], set[str]] = field(default_factory=dict)
    different: dict[Optional[str], set[str]] = field(default_factory=dict)
    not_artist: set[str] = field(default_factory=set)

    @property
    def same_voters(self) -> set[str]:
        return set().union(*self.same.values()) if self.same else set()

    @property
    def different_voters(self) -> set[str]:
        return set().union(*self.different.values()) if self.different else set()

    def voted_out(self) -> set[str]:
        """Candidates at least two voters said are a different band."""
        return {
            mbid for mbid, voters in self.different.items() if mbid and len(voters) >= 2
        }


def tally(votes: Iterable[StationIdVote]) -> Tally:
    result = Tally()
    for vote in votes:
        if vote.kind == VOTE_NOT_ARTIST:
            result.not_artist.add(vote.voter_key)
        elif vote.kind in (VOTE_SAME, VOTE_DIFFERENT):
            by_spin = result.same if vote.kind == VOTE_SAME else result.different
            by_spin.setdefault(vote.spin_musicbrainz_id, set()).add(vote.voter_key)
    return result


def votes_by_artist(
    db: Session, artist_ids: Iterable[int]
) -> dict[int, list[StationIdVote]]:
    """Each artist's votes."""
    ids = list(set(artist_ids))
    result: dict[int, list[StationIdVote]] = {}
    if not ids:
        return result
    for vote in db.query(StationIdVote).filter(StationIdVote.artist_id.in_(ids)):
        result.setdefault(vote.artist_id, []).append(vote)
    return result


def _now() -> datetime:
    return datetime.now(timezone.utc)


def parse_length(text: str) -> float:
    """Read the export's ``HH:MM:SS.s`` length (or ``MM:SS.s``, or seconds)."""
    parts = text.strip().split(":")
    if not parts or len(parts) > 3 or not parts[-1]:
        raise ValueError(text)
    seconds = 0.0
    for part in parts:
        seconds = seconds * 60 + float(part)
    if seconds < 0:
        raise ValueError(text)
    return round(seconds, 1)


def parse_upload(content: bytes) -> ParsedUpload:
    """Read an upload: the export's three columns, plus the script's if present.

    :raises UploadError: If it isn't CSV text with the export's columns.
    """
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UploadError("The file isn't UTF-8 text. Save it as CSV UTF-8.")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    columns = reader.fieldnames or []
    missing = [c for c in EXPORT_COLUMNS if c not in columns]
    if missing:
        raise UploadError(f"The file has no {', '.join(missing)} column.")
    enriched = all(c in columns for c in ENRICHED_COLUMNS)
    rows, errors = [], []
    for line, record in enumerate(reader, start=2):
        title = (record.get("TITLE") or "").strip()
        if not title:
            errors.append(f"Line {line}: no title")
            continue
        try:
            length = parse_length(record.get("LENGTH") or "")
        except ValueError:
            errors.append(f"Line {line} ({title}): length {record.get('LENGTH')!r}")
            continue
        legal = (record.get("Legal ID") or "").strip().lower()
        if legal not in ("true", "false"):
            errors.append(f"Line {line} ({title}): Legal ID {record.get('Legal ID')!r}")
            continue
        rows.append(
            UploadRow(
                line=line,
                title=title,
                length_seconds=length,
                is_legal=legal == "true",
                enriched=dict(record) if enriched else {},
            )
        )
    return ParsedUpload(rows=rows, errors=errors, enriched=enriched)


def effective(artist: StationIdArtist, votes: Iterable[StationIdVote] = ()) -> Effective:
    """Work out an artist's result from the first rule that applies.

    1. Corrected to not an artist. 2. Corrected to a MusicBrainz artist.
    3. Votes say not an artist: two or more voters, outnumbering those who
    said it's the same band. 4. Votes settle a candidate: two or more voters
    said the same band on spins of it, and nobody said different; or every
    other candidate has two or more "different" voters. 5. The lookup.

    :param votes: The artist's votes; leave out to ignore votes.
    """
    if artist.override_is_artist is False:
        return Effective(False, None, "correction", settled=True)
    if artist.override_musicbrainz_id:
        return Effective(True, artist.override_musicbrainz_id, "correction", settled=True)
    counts = tally(votes)
    if len(counts.not_artist) >= 2 and len(counts.not_artist) > len(counts.same_voters):
        return Effective(False, None, "votes", settled=True)
    candidates = [c["id"] for c in artist.candidates or []]
    for candidate in candidates:
        if len(counts.same.get(candidate, ())) >= 2 and not counts.different.get(candidate):
            return Effective(True, candidate, "votes", settled=True)
    if len(candidates) > 1:
        left = [c for c in candidates if c not in counts.voted_out()]
        if len(left) == 1:
            return Effective(True, left[0], "votes", settled=True)
    if artist.lookup_status != LOOKUP_DONE:
        is_artist = True if artist.override_is_artist else None
        return Effective(is_artist, None, "pending")
    if artist.override_is_artist:
        return Effective(True, artist.lookup_musicbrainz_id, "correction")
    return Effective(bool(artist.lookup_is_artist), artist.lookup_musicbrainz_id, "lookup")


# Linking recordings to artists


def _band(db: Session, key: str) -> Optional[StationIdArtist]:
    return (
        db.query(StationIdArtist)
        .filter(StationIdArtist.name_key == key, StationIdArtist.alias_of_id.is_(None))
        .first()
    )


def _find_or_create(
    db: Session, readings: list[str], new_names: Optional[list[str]] = None
) -> StationIdArtist:
    """The band one of *readings* names (earliest first), or a new pending one."""
    for reading in readings:
        key = name_key(reading)
        band = _band(db, key) if key else None
        if band is not None:
            return band
    band = StationIdArtist(
        name=readings[0],
        name_key=name_key(readings[0]),
        readings=list(readings),
        member_readings=[],
        lookup_status=LOOKUP_PENDING,
        candidates=[],
        active=True,
    )
    db.add(band)
    db.flush()
    if new_names is not None:
        new_names.append(band.name)
    return band


def _artists_for(
    db: Session,
    title: str,
    correction: Optional[StationIdTitleCorrection],
    new_names: Optional[list[str]] = None,
) -> tuple[list[StationIdArtist], list[list[str]]]:
    """The bands a title is from, and the members it names."""
    if correction is not None:
        bands = [_find_or_create(db, [n], new_names) for n in correction.artist_names]
        members = parse_title(title).members if len(bands) == 1 else []
        return bands, members
    parsed = parse_title(title)
    readings = [r for r in parsed.names if name_key(r)]
    if not readings:
        return [], []
    band = _find_or_create(db, readings, new_names)
    if band.split_into:
        parts = [_find_or_create(db, [p], new_names) for p in band.split_into]
        return parts, []
    return [band], parsed.members


def _link(
    db: Session,
    recordings: list[StationIdRecording],
    new_names: Optional[list[str]] = None,
) -> dict[int, list[list[str]]]:
    """Link *recordings* to their artists. Returns each band's member readings."""
    corrections = {c.title: c for c in db.query(StationIdTitleCorrection).all()}
    members: dict[int, list[list[str]]] = {}
    for recording in recordings:
        bands, named = _artists_for(
            db, recording.title, corrections.get(recording.title), new_names
        )
        db.query(StationIdRecordingArtist).filter(
            StationIdRecordingArtist.recording_id == recording.id
        ).delete()
        for band in {b.id: b for b in bands}.values():
            db.add(StationIdRecordingArtist(recording_id=recording.id, artist_id=band.id))
            for member in named:
                if member not in members.setdefault(band.id, []):
                    members[band.id].append(member)
    db.flush()
    # The links changed underneath any loaded `recordings`/`artists` lists.
    db.expire_all()
    return members


def _refresh_bands(
    db: Session, members: Optional[dict[int, list[list[str]]]] = None
) -> list[str]:
    """Mark bands active by whether they have recordings, and queue changed members.

    :param members: Each band's member readings from a full relink, or None
        to leave them as they are.
    :returns: The names that became inactive.
    """
    linked = {
        artist_id
        for (artist_id,) in db.query(StationIdRecordingArtist.artist_id).distinct()
    }
    inactive = []
    bands = db.query(StationIdArtist).filter(StationIdArtist.alias_of_id.is_(None)).all()
    for band in bands:
        active = band.id in linked
        if band.active and not active:
            inactive.append(band.name)
        band.active = active
        for alias in band.aliases:
            alias.active = active
        if members is not None and active:
            named = sorted(members.get(band.id, []))
            if named != sorted(band.member_readings or []):
                band.member_readings = named
                if band.lookup_status == LOOKUP_DONE and named:
                    band.lookup_status = LOOKUP_PENDING
    db.flush()
    return inactive


# Uploads


def _import_enriched(db: Session, rows: list[UploadRow], errors: list[str]) -> None:
    """Load the enrichment script's lookups and overrides (the first upload only)."""
    overrides: dict[str, tuple[str, str]] = {}
    for row in rows:
        e = row.enriched
        name = (e.get("override_artist_name") or "").strip()
        if name:
            db.add(StationIdTitleCorrection(title=row.title, artist_names=[name]))
            db.flush()
            continue
        name = (e.get("artist_name") or "").strip()
        key = name_key(name)
        if not key:
            continue
        given = (
            (e.get("override_is_artist") or "").strip(),
            (e.get("override_musicbrainz_id") or "").strip(),
        )
        if key in overrides and given != overrides[key] and any(given):
            if any(overrides[key]):
                errors.append(
                    f"Line {row.line} ({row.title}): its overrides differ from another"
                    f" row for {name}"
                )
                continue
        if any(given) or key not in overrides:
            overrides[key] = given
        if _band(db, key) is not None:
            continue
        parsed = parse_title(row.title)
        readings = [name] + [r for r in parsed.names if r != name]
        musicbrainz_id = (e.get("musicbrainz_id") or "").strip()
        # Joined names wait for the lookup to decide whether to split them.
        joined = not musicbrainz_id and any(name_parts(r) for r in readings)
        band = StationIdArtist(
            name=name,
            name_key=key,
            readings=readings,
            member_readings=sorted(parsed.members),
            lookup_status=LOOKUP_PENDING if joined else LOOKUP_DONE,
            looked_up_at=None if joined else _now(),
            lookup_is_artist=(e.get("is_artist") or "").strip() == "True",
            artist_confidence=_float(e.get("artist_confidence")),
            lookup_musicbrainz_id=musicbrainz_id or None,
            identity_confidence=_float(e.get("identity_confidence")),
            candidates=_candidates(e.get("candidates") or ""),
            possible_misspelling=next(
                iter(_candidates(e.get("possible_misspelling") or "")), None
            ),
            reasons=e.get("reasons") or None,
            active=True,
        )
        db.add(band)
        db.flush()
        for alias_text in filter(None, (e.get("aliases") or "").split("; ")):
            alias_name, alias_id, confidence, candidate_ids = (
                alias_text.split("|") + ["", "", "", ""]
            )[:4]
            db.add(
                StationIdArtist(
                    name=alias_name,
                    name_key=name_key(alias_name),
                    alias_of_id=band.id,
                    readings=[alias_name],
                    member_readings=[],
                    lookup_status=LOOKUP_DONE,
                    looked_up_at=_now(),
                    lookup_is_artist=True,
                    lookup_musicbrainz_id=alias_id or None,
                    identity_confidence=_float(confidence),
                    candidates=[
                        {"id": c, "name": alias_name, "disambiguation": ""}
                        for c in candidate_ids.split(",")
                        if c
                    ],
                    active=True,
                )
            )
        db.flush()
    for key, (is_artist, musicbrainz_id) in overrides.items():
        band = _band(db, key)
        if band is None:
            continue
        if is_artist in ("True", "False"):
            band.override_is_artist = is_artist == "True"
        elif is_artist:
            errors.append(f"{band.name}: override_is_artist {is_artist!r}")
        if musicbrainz_id:
            if MUSICBRAINZ_ID.fullmatch(musicbrainz_id):
                band.override_musicbrainz_id = musicbrainz_id
            else:
                errors.append(f"{band.name}: override_musicbrainz_id {musicbrainz_id!r}")
    db.flush()


def _float(text: Optional[str]) -> Optional[float]:
    try:
        return float(text) if text else None
    except ValueError:
        return None


def _candidates(text: str) -> list[dict]:
    """Read the script's ``id|name|disambiguation; ...`` candidates."""
    result = []
    for item in filter(None, text.split("; ")):
        mbid, name, disambiguation = (item.split("|", 2) + ["", ""])[:3]
        result.append({"id": mbid, "name": name, "disambiguation": disambiguation})
    return result


def apply_upload(db: Session, upload: ParsedUpload) -> UploadSummary:
    """Replace the recordings with *upload*'s and relink them. Doesn't commit."""
    summary = UploadSummary(errors=list(upload.errors))
    before = sorted(t for (t,) in db.query(StationIdRecording.title))
    first = db.query(StationIdArtist.id).first() is None
    if upload.enriched and first:
        _import_enriched(db, upload.rows, summary.errors)
        summary.imported_enriched = True

    db.query(StationIdRecordingArtist).delete()
    db.query(StationIdRecording).delete()
    recordings = []
    for row in upload.rows:
        recording = StationIdRecording(
            title=row.title, length_seconds=row.length_seconds, is_legal=row.is_legal
        )
        db.add(recording)
        recordings.append(recording)
    db.flush()
    members = _link(db, recordings, summary.new_names)
    summary.inactive_names = _refresh_bands(db, members)

    after = sorted(r.title for r in recordings)
    summary.recordings = len(recordings)
    summary.added_titles = _difference(after, before)
    summary.removed_titles = _difference(before, after)
    titles = set(after)
    summary.orphaned_corrections = sorted(
        c.title for c in db.query(StationIdTitleCorrection) if c.title not in titles
    )
    if summary.imported_enriched:
        summary.new_names = []
    return summary


def _difference(a: list[str], b: list[str]) -> list[str]:
    """The titles in *a* that *b* lacks, counting duplicates."""
    remaining: dict[str, int] = {}
    for title in b:
        remaining[title] = remaining.get(title, 0) + 1
    result = []
    for title in a:
        if remaining.get(title):
            remaining[title] -= 1
        else:
            result.append(title)
    return result


def preview_upload(db: Session, upload: ParsedUpload) -> UploadSummary:
    """What *upload* would change, without changing anything.

    Applies it and rolls the session back, so the preview is exactly what
    applying would do. The session must have nothing else uncommitted.
    """
    try:
        return apply_upload(db, upload)
    finally:
        db.rollback()


def log_upload(db: Session, summary: UploadSummary, actor_email: str) -> None:
    audit_service.log_event(
        db,
        event_type="station_ids_uploaded",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="admin",
        entity_type="station_id_upload",
        details={
            "recordings": summary.recordings,
            "added": len(summary.added_titles),
            "removed": len(summary.removed_titles),
            "new_names": len(summary.new_names),
            "inactive_names": len(summary.inactive_names),
            "orphaned_corrections": len(summary.orphaned_corrections),
            "errors": len(summary.errors),
            "imported_enriched": summary.imported_enriched,
        },
    )


# Corrections


def set_overrides(
    db: Session,
    artist: StationIdArtist,
    override_is_artist: Optional[bool],
    override_musicbrainz_id: Optional[str],
    actor_email: str,
) -> None:
    """Set or clear an artist's corrections. Doesn't commit.

    :raises ValueError: If the MusicBrainz ID isn't one.
    """
    musicbrainz_id = (override_musicbrainz_id or "").strip().lower() or None
    if musicbrainz_id and not MUSICBRAINZ_ID.fullmatch(musicbrainz_id):
        raise ValueError(
            "That isn't a MusicBrainz artist ID (the last part of the artist's page"
            " address, like 5b11f4ce-a62d-471e-81fc-a69a8278c7da)."
        )
    before = (artist.override_is_artist, artist.override_musicbrainz_id)
    artist.override_is_artist = override_is_artist
    artist.override_musicbrainz_id = musicbrainz_id
    audit_service.log_event(
        db,
        event_type="station_id_artist_corrected",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="admin",
        entity_type="station_id_artist",
        entity_id=artist.id,
        details={
            "name": artist.name,
            "before": {"is_artist": before[0], "musicbrainz_id": before[1]},
            "after": {"is_artist": override_is_artist, "musicbrainz_id": musicbrainz_id},
        },
    )


def queue_lookup(db: Session, artist: StationIdArtist, actor_email: str) -> None:
    """Queue an artist to be looked up again tonight. Doesn't commit."""
    band = artist.band or artist
    band.lookup_status = LOOKUP_PENDING
    audit_service.log_event(
        db,
        event_type="station_id_lookup_queued",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="admin",
        entity_type="station_id_artist",
        entity_id=band.id,
        details={"name": band.name},
    )


def clean_artist_names(names: list[str]) -> list[str]:
    """Trim, drop blanks and duplicates (by `name_key`).

    :raises ValueError: If a name has no letters or digits.
    """
    result, keys = [], set()
    for name in names:
        name = re.sub(r"\s+", " ", name).strip()
        if not name:
            continue
        key = name_key(name)
        if not key:
            raise ValueError(f"{name!r} isn't a name")
        if key not in keys:
            keys.add(key)
            result.append(name)
    return result


def save_title_correction(
    db: Session,
    correction: Optional[StationIdTitleCorrection],
    title: str,
    artist_names: list[str],
    actor_email: str,
) -> StationIdTitleCorrection:
    """Add or change a title correction and relink its recordings. Doesn't commit.

    :raises ValueError: For a blank title, a bad name, or a title that
        already has a correction.
    """
    title = title.strip()
    if not title:
        raise ValueError("A title correction needs a title")
    names = clean_artist_names(artist_names)
    clash = (
        db.query(StationIdTitleCorrection)
        .filter(StationIdTitleCorrection.title == title)
        .first()
    )
    if clash is not None and clash is not correction:
        raise ValueError("That title already has a correction")
    old_title = correction.title if correction else None
    if correction is None:
        correction = StationIdTitleCorrection(created_by=actor_email)
        db.add(correction)
    correction.title = title
    correction.artist_names = names
    db.flush()
    _relink_titles(db, {title, old_title} - {None})
    audit_service.log_event(
        db,
        event_type="station_id_title_corrected",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="admin",
        entity_type="station_id_title_correction",
        entity_id=correction.id,
        details={"title": title, "previous_title": old_title, "artists": names},
    )
    return correction


def delete_title_correction(
    db: Session, correction: StationIdTitleCorrection, actor_email: str
) -> None:
    """Delete a title correction and relink its recordings. Doesn't commit."""
    title = correction.title
    audit_service.log_event(
        db,
        event_type="station_id_title_correction_deleted",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role="admin",
        entity_type="station_id_title_correction",
        entity_id=correction.id,
        details={"title": title, "artists": correction.artist_names},
    )
    db.delete(correction)
    db.flush()
    _relink_titles(db, {title})


def _relink_titles(db: Session, titles: set[str]) -> None:
    recordings = (
        db.query(StationIdRecording).filter(StationIdRecording.title.in_(titles)).all()
    )
    _link(db, recordings)
    _refresh_bands(db)


def is_orphaned(db: Session, correction: StationIdTitleCorrection) -> bool:
    return (
        db.query(StationIdRecording.id)
        .filter(StationIdRecording.title == correction.title)
        .first()
        is None
    )


# The nightly lookup


def pending_bands(db: Session) -> list[StationIdArtist]:
    """Active bands waiting for their lookup, oldest first."""
    return (
        db.query(StationIdArtist)
        .filter(
            StationIdArtist.alias_of_id.is_(None),
            StationIdArtist.lookup_status == LOOKUP_PENDING,
            StationIdArtist.active.is_(True),
        )
        .order_by(StationIdArtist.id)
        .all()
    )


def _parsed_for(band: StationIdArtist) -> ParsedTitle:
    """The band's readings and members, with title signals from one of its titles."""
    titles = sorted(r.title for r in band.recordings)
    parsed = parse_title(titles[0]) if titles else ParsedTitle(title=band.name)
    return replace(
        parsed,
        names=list(band.readings or [band.name]),
        members=[list(m) for m in band.member_readings or []],
    )


def _candidate_dict(candidate: lookup.Candidate) -> dict:
    return {
        "id": candidate.id,
        "name": candidate.name,
        "disambiguation": candidate.disambiguation,
    }


def look_up(db: Session, fetch: lookup.Fetch, band: StationIdArtist) -> None:
    """Look up one pending band, splitting or merging it as needed. Doesn't commit."""
    parsed = _parsed_for(band)
    identity = lookup.identify(fetch, parsed)
    if not identity.musicbrainz_id and band.override_musicbrainz_id is None:
        parts = next(
            (p for r in parsed.names if (p := lookup.split(fetch, r)) is not None), None
        )
        if parts:
            _split(db, band, parts)
            return
    artist_confidence, reasons = lookup.classify(parsed, identity)
    # Every MusicBrainz request comes before any change, since the cache
    # commits as it goes.
    aliases = (
        lookup.identify_aliases(fetch, parsed, identity) if identity.musicbrainz_id else []
    )

    key = name_key(identity.name)
    other = _band(db, key) if key != band.name_key else None
    if other is not None:
        _merge(db, band, other)
        return
    band.name = identity.name
    band.name_key = key
    band.lookup_status = LOOKUP_DONE
    band.looked_up_at = _now()
    band.lookup_is_artist = artist_confidence >= 0.5
    band.artist_confidence = artist_confidence
    band.lookup_musicbrainz_id = identity.musicbrainz_id or None
    band.identity_confidence = identity.confidence
    band.candidates = [_candidate_dict(c) for c in identity.candidates]
    band.possible_misspelling = (
        _candidate_dict(identity.misspelling) if identity.misspelling else None
    )
    band.reasons = "; ".join(identity.reasons + reasons)
    band.split_into = None
    _store_aliases(db, band, aliases)


def _store_aliases(
    db: Session, band: StationIdArtist, aliases: list[tuple[str, lookup.Identity]]
) -> None:
    existing = {a.name_key: a for a in band.aliases}
    found = set()
    for name, identity in aliases:
        key = name_key(name)
        if not key or key in found:
            continue
        found.add(key)
        alias = existing.get(key)
        if alias is None:
            alias = StationIdArtist(
                name=name,
                name_key=key,
                readings=[name],
                member_readings=[],
                candidates=[],
            )
            band.aliases.append(alias)
        alias.name = name
        alias.lookup_status = LOOKUP_DONE
        alias.looked_up_at = _now()
        alias.lookup_is_artist = True
        alias.lookup_musicbrainz_id = identity.musicbrainz_id or None
        alias.identity_confidence = identity.confidence
        alias.candidates = [_candidate_dict(c) for c in identity.candidates]
        alias.reasons = "; ".join(identity.reasons)
        alias.active = band.active
    for key, alias in existing.items():
        if key not in found:
            alias.active = False
    db.flush()


def _split(db: Session, band: StationIdArtist, parts: list[str]) -> None:
    """Make *band* a split name and link its recordings to *parts* instead."""
    recordings = list(band.recordings)
    band.split_into = parts
    band.lookup_status = LOOKUP_DONE
    band.looked_up_at = _now()
    band.lookup_is_artist = False
    band.lookup_musicbrainz_id = None
    band.reasons = "several artists: " + ", ".join(parts)
    db.flush()
    _link(db, recordings)
    _refresh_bands(db)


def _merge(db: Session, band: StationIdArtist, other: StationIdArtist) -> None:
    """Fold a newly looked-up *band* into the existing artist with its name."""
    if other.override_is_artist is None:
        other.override_is_artist = band.override_is_artist
    if other.override_musicbrainz_id is None:
        other.override_musicbrainz_id = band.override_musicbrainz_id
    for reading in band.readings or []:
        if reading not in (other.readings or []):
            other.readings = list(other.readings or []) + [reading]
    linked = {
        r
        for (r,) in db.query(StationIdRecordingArtist.recording_id).filter(
            StationIdRecordingArtist.artist_id == other.id
        )
    }
    links = db.query(StationIdRecordingArtist).filter(
        StationIdRecordingArtist.artist_id == band.id
    )
    moving = [link.recording_id for link in links]
    links.delete(synchronize_session=False)
    for recording_id in moving:
        if recording_id not in linked:
            db.add(StationIdRecordingArtist(recording_id=recording_id, artist_id=other.id))
    db.flush()
    db.expire_all()
    db.delete(band)
    db.flush()
    _refresh_bands(db)


def look_up_pending(
    db: Session, fetch: lookup.Fetch, keep_going: Callable[[], bool]
) -> int:
    """Look up pending bands one at a time while *keep_going* says so.

    Each band is committed as it's done, so stopping (or a MusicBrainz
    failure, which is raised) loses nothing.

    :returns: How many bands were looked up.
    """
    done = 0
    while keep_going():
        band = next(iter(pending_bands(db)), None)
        if band is None:
            break
        look_up(db, fetch, band)
        db.commit()
        done += 1
    return done


# The report download


def report_csv(db: Session) -> str:
    """One row per recording and artist, for reading (not for uploading back)."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([
        "TITLE",
        "LENGTH",
        "Legal ID",
        "artist",
        "is_artist",
        "musicbrainz_id",
        "source",
        "lookup",
        "artist_confidence",
        "identity_confidence",
        "possible_misspelling",
        "title_correction",
    ])
    corrected = {t for (t,) in db.query(StationIdTitleCorrection.title)}
    recordings = db.query(StationIdRecording).order_by(StationIdRecording.title).all()
    votes = votes_by_artist(
        db, [a for (a,) in db.query(StationIdVote.artist_id).distinct()]
    )
    for recording in recordings:
        base = [
            recording.title,
            _format_length(recording.length_seconds),
            "True" if recording.is_legal else "False",
        ]
        correction = "yes" if recording.title in corrected else ""
        if not recording.artists:
            writer.writerow(base + ["", "False", "", "", "", "", "", "", correction])
        for artist in recording.artists:
            result = effective(artist, votes.get(artist.id, []))
            misspelling = artist.possible_misspelling or {}
            writer.writerow(
                base
                + [
                    artist.name,
                    "" if result.is_artist is None else str(result.is_artist),
                    result.musicbrainz_id or "",
                    result.source,
                    artist.lookup_status,
                    _optional(artist.artist_confidence),
                    _optional(artist.identity_confidence),
                    misspelling.get("name", ""),
                    correction,
                ]
            )
    return out.getvalue()


def _format_length(seconds: float) -> str:
    minutes, rest = divmod(seconds, 60)
    hours, minutes = divmod(int(minutes), 60)
    return f"{hours:02d}:{minutes:02d}:{rest:04.1f}"


def _optional(value: Optional[float]) -> str:
    return "" if value is None else f"{value:.3f}"
