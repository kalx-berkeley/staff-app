"""
Station IDs in Promotions → Admin (docs/pass-giveaway/specs/station-id-spins/plan.md).

Site admins and Promotions admins upload DAD's export,
see the station ID artists with their lookups, correct artists and titles,
and download a report. Everything is under
`/api/pass-giveaway/admin/station-ids`.
"""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session, selectinload

from app.auth import get_site_or_promotions_admin
from app.common.schemas.types import UtcDatetime
from app.database import get_db
from app.models.staff import Staff
from app.models.station_id import (
    LOOKUP_PENDING,
    StationIdArtist,
    StationIdRecording,
    StationIdTitleCorrection,
)
from app.pass_giveaway.guest_redaction import GuestRedactingRoute
from app.pass_giveaway.services import station_ids as service

router = APIRouter(
    prefix="/api/pass-giveaway/admin/station-ids",
    tags=["pass-giveaway-admin"],
    route_class=GuestRedactingRoute,
)

# DAD's export is about 650 KB.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

ArtistFilter = Literal["all", "misspellings", "pending", "not_artist", "corrected"]


class CandidateResponse(BaseModel):
    id: str
    name: str
    disambiguation: str = ""


class RecordingResponse(BaseModel):
    id: int
    title: str
    length_seconds: float
    is_legal: bool
    # The artists it's linked to, by name
    artists: list[str]
    # Its title correction, if it has one
    correction_id: Optional[int] = None


class AliasResponse(BaseModel):
    id: int
    name: str
    musicbrainz_id: Optional[str] = None
    active: bool


class VoteCounts(BaseModel):
    same: int = 0
    different: int = 0
    not_artist: int = 0


class ArtistResponse(BaseModel):
    id: int
    name: str
    active: bool
    lookup_status: str
    looked_up_at: Optional[UtcDatetime] = None
    # The effective result: None while waiting for the lookup
    is_artist: Optional[bool] = None
    musicbrainz_id: Optional[str] = None
    # Where it came from: "lookup", "correction", "votes" or "pending"
    source: str
    # Distinct voters who said same band, different band, or not an artist
    votes: VoteCounts
    artist_confidence: Optional[float] = None
    identity_confidence: Optional[float] = None
    candidates: list[CandidateResponse]
    possible_misspelling: Optional[CandidateResponse] = None
    reasons: Optional[str] = None
    split_into: Optional[list[str]] = None
    override_is_artist: Optional[bool] = None
    override_musicbrainz_id: Optional[str] = None
    aliases: list[AliasResponse]
    recordings: list[RecordingResponse]


class ArtistListResponse(BaseModel):
    # How many artists match the search and filter, of which `artists` is a page
    total: int
    artists: list[ArtistResponse]
    # Names waiting for the nightly lookup
    waiting: int
    recordings: int


class OverrideData(BaseModel):
    override_is_artist: Optional[bool] = None
    override_musicbrainz_id: Optional[str] = None


class UploadSummaryResponse(BaseModel):
    recordings: int
    added_titles: list[str]
    removed_titles: list[str]
    new_names: list[str]
    inactive_names: list[str]
    orphaned_corrections: list[str]
    errors: list[str]
    imported_enriched: bool


class TitleCorrectionData(BaseModel):
    title: str
    artist_names: list[str]


class TitleCorrectionResponse(BaseModel):
    id: int
    title: str
    artist_names: list[str]
    orphaned: bool
    created_by: Optional[str] = None
    updated_at: UtcDatetime


def _corrections_by_title(db: Session) -> dict[str, int]:
    return {c.title: c.id for c in db.query(StationIdTitleCorrection)}


def _recording(
    recording: StationIdRecording, corrections: dict[str, int]
) -> RecordingResponse:
    return RecordingResponse(
        id=recording.id,
        title=recording.title,
        length_seconds=recording.length_seconds,
        is_legal=recording.is_legal,
        artists=[a.name for a in recording.artists],
        correction_id=corrections.get(recording.title),
    )


def _artist(
    artist: StationIdArtist, corrections: dict[str, int], votes: list
) -> ArtistResponse:
    result = service.effective(artist, votes)
    counts = service.tally(votes)
    return ArtistResponse(
        id=artist.id,
        name=artist.name,
        active=artist.active,
        lookup_status=artist.lookup_status,
        looked_up_at=artist.looked_up_at,
        is_artist=result.is_artist,
        musicbrainz_id=result.musicbrainz_id,
        source=result.source,
        votes=VoteCounts(
            same=len(counts.same_voters),
            different=len(counts.different_voters),
            not_artist=len(counts.not_artist),
        ),
        artist_confidence=artist.artist_confidence,
        identity_confidence=artist.identity_confidence,
        candidates=[CandidateResponse(**c) for c in artist.candidates or []],
        possible_misspelling=(
            CandidateResponse(**artist.possible_misspelling)
            if artist.possible_misspelling
            else None
        ),
        reasons=artist.reasons,
        split_into=artist.split_into,
        override_is_artist=artist.override_is_artist,
        override_musicbrainz_id=artist.override_musicbrainz_id,
        aliases=[
            AliasResponse(
                id=a.id,
                name=a.name,
                musicbrainz_id=a.lookup_musicbrainz_id,
                active=a.active,
            )
            for a in artist.aliases
        ],
        recordings=[_recording(r, corrections) for r in artist.recordings],
    )


def _matches(artist: StationIdArtist, q: str, kind: ArtistFilter, votes: list) -> bool:
    if q:
        needle = q.lower()
        haystack = [artist.name] + [r.title for r in artist.recordings]
        haystack += [a.name for a in artist.aliases]
        if not any(needle in text.lower() for text in haystack):
            return False
    if kind == "misspellings":
        return bool(artist.possible_misspelling)
    if kind == "pending":
        return artist.lookup_status == LOOKUP_PENDING
    if kind == "not_artist":
        return service.effective(artist, votes).is_artist is False
    if kind == "corrected":
        return (
            artist.override_is_artist is not None
            or artist.override_musicbrainz_id is not None
        )
    return True


def _get_band(db: Session, artist_id: int) -> StationIdArtist:
    artist = db.query(StationIdArtist).filter(StationIdArtist.id == artist_id).first()
    if artist is None or artist.alias_of_id is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Station ID artist not found"
        )
    return artist


@router.get("", response_model=ArtistListResponse)
def list_artists(
    q: str = "",
    filter: ArtistFilter = "all",
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    _: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> ArtistListResponse:
    """The active station ID artists, searched by name, title or member."""
    bands = (
        db.query(StationIdArtist)
        .filter(StationIdArtist.alias_of_id.is_(None), StationIdArtist.active.is_(True))
        .options(
            selectinload(StationIdArtist.recordings).selectinload(
                StationIdRecording.artists
            ),
            selectinload(StationIdArtist.aliases),
        )
        .order_by(StationIdArtist.name_key)
        .all()
    )
    votes = service.votes_by_artist(db, [b.id for b in bands])
    found = [b for b in bands if _matches(b, q.strip(), filter, votes.get(b.id, []))]
    corrections = _corrections_by_title(db)
    return ArtistListResponse(
        total=len(found),
        artists=[
            _artist(b, corrections, votes.get(b.id, []))
            for b in found[offset : offset + limit]
        ],
        waiting=len(service.pending_bands(db)),
        recordings=db.query(StationIdRecording).count(),
    )


@router.put("/{artist_id}/override", response_model=ArtistResponse)
def set_override(
    artist_id: int,
    data: OverrideData,
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> ArtistResponse:
    """Set or clear an artist's corrections (not an artist, MusicBrainz artist)."""
    artist = _get_band(db, artist_id)
    try:
        service.set_overrides(
            db,
            artist,
            data.override_is_artist,
            data.override_musicbrainz_id,
            admin.email,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    db.commit()
    return _artist(
        artist,
        _corrections_by_title(db),
        service.votes_by_artist(db, [artist.id]).get(artist.id, []),
    )


@router.post("/{artist_id}/lookup", response_model=ArtistResponse)
def queue_lookup(
    artist_id: int,
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> ArtistResponse:
    """Look the artist up again tonight, during KALX Overnights."""
    artist = _get_band(db, artist_id)
    service.queue_lookup(db, artist, admin.email)
    db.commit()
    return _artist(
        artist,
        _corrections_by_title(db),
        service.votes_by_artist(db, [artist.id]).get(artist.id, []),
    )


async def _read_upload(file: UploadFile) -> service.ParsedUpload:
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="The file is too large"
        )
    try:
        return service.parse_upload(content)
    except service.UploadError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def _summary(summary: service.UploadSummary) -> UploadSummaryResponse:
    return UploadSummaryResponse(**summary.__dict__)


@router.post("/preview", response_model=UploadSummaryResponse)
async def preview_upload(
    file: UploadFile = File(...),
    _: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> UploadSummaryResponse:
    """What uploading this export would change, without changing anything."""
    upload = await _read_upload(file)
    return _summary(service.preview_upload(db, upload))


@router.post("/apply", response_model=UploadSummaryResponse)
async def apply_upload(
    file: UploadFile = File(...),
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> UploadSummaryResponse:
    """Replace the recordings with this export's, keeping artists and corrections."""
    upload = await _read_upload(file)
    summary = service.apply_upload(db, upload)
    service.log_upload(db, summary, admin.email)
    db.commit()
    return _summary(summary)


@router.get("/recordings", response_model=list[RecordingResponse])
def search_recordings(
    q: str = "",
    limit: int = Query(50, ge=1, le=200),
    _: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> list[RecordingResponse]:
    """Recordings whose title contains *q*, to pick one to correct."""
    query = db.query(StationIdRecording).options(selectinload(StationIdRecording.artists))
    if q.strip():
        query = query.filter(StationIdRecording.title.ilike(f"%{q.strip()}%"))
    recordings = query.order_by(StationIdRecording.title).limit(limit).all()
    corrections = _corrections_by_title(db)
    return [_recording(r, corrections) for r in recordings]


def _correction(
    db: Session, correction: StationIdTitleCorrection
) -> TitleCorrectionResponse:
    return TitleCorrectionResponse(
        id=correction.id,
        title=correction.title,
        artist_names=correction.artist_names or [],
        orphaned=service.is_orphaned(db, correction),
        created_by=correction.created_by,
        updated_at=correction.updated_at,
    )


def _get_correction(db: Session, correction_id: int) -> StationIdTitleCorrection:
    correction = (
        db.query(StationIdTitleCorrection)
        .filter(StationIdTitleCorrection.id == correction_id)
        .first()
    )
    if correction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Title correction not found"
        )
    return correction


@router.get("/title-corrections", response_model=list[TitleCorrectionResponse])
def list_title_corrections(
    _: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> list[TitleCorrectionResponse]:
    """Every title correction, orphaned ones first."""
    corrections = [
        _correction(db, c)
        for c in db.query(StationIdTitleCorrection).order_by(StationIdTitleCorrection.title)
    ]
    return sorted(corrections, key=lambda c: not c.orphaned)


@router.post(
    "/title-corrections",
    response_model=TitleCorrectionResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_title_correction(
    data: TitleCorrectionData,
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> TitleCorrectionResponse:
    """Say which artists a title is from (none, for a produced ID)."""
    try:
        correction = service.save_title_correction(
            db, None, data.title, data.artist_names, admin.email
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    db.commit()
    return _correction(db, correction)


@router.put("/title-corrections/{correction_id}", response_model=TitleCorrectionResponse)
def update_title_correction(
    correction_id: int,
    data: TitleCorrectionData,
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> TitleCorrectionResponse:
    """Change a title correction's artists, or move it to a renamed title."""
    correction = _get_correction(db, correction_id)
    try:
        service.save_title_correction(
            db, correction, data.title, data.artist_names, admin.email
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    db.commit()
    return _correction(db, correction)


@router.delete("/title-corrections/{correction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_title_correction(
    correction_id: int,
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> None:
    """Delete a title correction; its recordings go back to the parser's reading."""
    service.delete_title_correction(db, _get_correction(db, correction_id), admin.email)
    db.commit()


@router.get("/export.csv")
def download_report(
    _: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> Response:
    """A CSV report for reading: one row per recording and artist."""
    return Response(
        content=service.report_csv(db),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="station-ids.csv"'},
    )
