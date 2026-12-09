"""Tests for station ID notifications and votes
(docs/pass-giveaway/specs/station-id-spins/plan.md, Phase 2 part 2)."""

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.models.analytics_event import AnalyticsEvent
from app.models.staff import Staff
from app.models.station_id import (
    LOOKUP_DONE,
    LOOKUP_PENDING,
    StationIdArtist,
    StationIdRecording,
    StationIdRecordingArtist,
    StationIdVote,
)
from app.models.spinitron_spin_cache import SpinitronSpinCache
from app.pass_giveaway.routers import on_air as on_air_router
from app.pass_giveaway.services import station_id_matches, station_id_nightly, station_ids

API = "/api/dj/station-id-matches"
DJ_STUDIO = {"X-Forwarded-For": "192.168.1.100"}  # in the default dj_studio_network
NEMESIS_1 = "11111111-1111-4111-8111-111111111111"
NEMESIS_2 = "22222222-2222-4222-8222-222222222222"
NEMESIS_3 = "33333333-3333-4333-8333-333333333333"


class FakeFetch:
    """Answers MusicBrainz URLs by a substring of each, and counts them."""

    def __init__(self, answers: dict | None = None) -> None:
        self.answers = answers or {}
        self.urls: list[str] = []

    def __call__(self, url: str) -> dict | None:
        self.urls.append(url)
        for part, data in self.answers.items():
            if part in url:
                return data
        return {}


def _credit(artist_id: str, name: str) -> dict:
    return {"artist-credit": [{"artist": {"id": artist_id, "name": name}}]}


def _band(
    db: Session,
    name: str,
    *,
    recordings: tuple = (("{name} (Joe)", 7.0, True),),
    candidates: tuple = (),
    musicbrainz_id: str | None = None,
    identity_confidence: float = 0.9,
    artist_confidence: float = 0.9,
    is_artist: bool = True,
    status: str = LOOKUP_DONE,
) -> StationIdArtist:
    from app.pass_giveaway.services.station_id_titles import name_key

    band = StationIdArtist(
        name=name,
        name_key=name_key(name),
        readings=[name],
        member_readings=[],
        lookup_status=status,
        lookup_is_artist=is_artist,
        artist_confidence=artist_confidence,
        lookup_musicbrainz_id=musicbrainz_id,
        identity_confidence=identity_confidence,
        candidates=[
            {"id": c, "name": name, "disambiguation": f"band {i}"}
            for i, c in enumerate(candidates)
        ],
        active=True,
    )
    db.add(band)
    db.flush()
    for title, length, legal in recordings:
        recording = StationIdRecording(
            title=title.format(name=name), length_seconds=length, is_legal=legal
        )
        db.add(recording)
        db.flush()
        db.add(StationIdRecordingArtist(recording_id=recording.id, artist_id=band.id))
    db.commit()
    return band


def _nemesis(db: Session, **fields) -> StationIdArtist:
    """Two bands called Nemesis, the lookup unsure which (the spec's example)."""
    return _band(
        db,
        "Nemesis",
        candidates=(NEMESIS_1, NEMESIS_2),
        musicbrainz_id=NEMESIS_1,
        identity_confidence=0.5,
        **fields,
    )


def _spin(spin_id: int = 1, artist: str = "Nemesis", **fields) -> dict:
    return {
        "id": spin_id,
        "start": datetime.now(timezone.utc).isoformat(),
        "artist": artist,
        "song": "Birdforest",
        "image": None,
        "playlist_id": None,
        "release": None,
        "label": None,
        "isrc": None,
        **fields,
    }


def _matches(db: Session, spins: list[dict], fetch=None, voter="studio"):
    return station_id_matches.current_matches(db, fetch or FakeFetch(), spins, voter)


def _vote(db: Session, artist: StationIdArtist, kind: str, voter: str, mbid=None, spin=1):
    db.add(
        StationIdVote(
            artist_id=artist.id,
            kind=kind,
            spin_id=spin,
            spin_artist=artist.name,
            spin_musicbrainz_id=mbid,
            voter_key=voter,
        )
    )
    db.commit()


# Matching


def test_a_spin_matches_by_exact_name(db: Session):
    _band(
        db,
        "The Dead Milkmen",
        recordings=(("Dead Milkmen 2", 30.0, False), ("Dead Milkmen", 5.0, True)),
    )
    [match] = _matches(db, [_spin(artist="Dead Milkmen")])
    assert match.artist_name == "The Dead Milkmen"
    assert not match.ambiguous
    # Legal recordings first (decision 12)
    assert [r.title for r in match.recordings] == ["Dead Milkmen", "Dead Milkmen 2"]


def test_a_near_name_never_matches(db: Session):
    _band(db, "Eargasm")
    assert _matches(db, [_spin(artist="Feargasm")]) == []


def test_a_last_first_spin_artist_is_flipped(db: Session):
    _band(db, "Mike Watt")
    assert len(_matches(db, [_spin(artist="Watt, Mike")])) == 1


@pytest.mark.parametrize(
    "fields",
    [
        {"is_artist": False},
        {"status": LOOKUP_PENDING},
        {"artist_confidence": 0.4},
    ],
)
def test_no_notification_when_not_an_artist(db: Session, fields: dict):
    _band(db, "Riot", **fields)
    assert _matches(db, [_spin(artist="Riot")]) == []


def test_a_correction_overrides_a_low_artist_confidence(db: Session):
    band = _band(db, "Riot", artist_confidence=0.4)
    band.override_is_artist = True
    db.commit()
    assert len(_matches(db, [_spin(artist="Riot")])) == 1


def test_a_member_alias_matches_with_its_band(db: Session):
    ride = _band(db, "Ride")
    db.add(
        StationIdArtist(
            name="Andy Bell",
            name_key="andybell",
            alias_of_id=ride.id,
            readings=["Andy Bell"],
            member_readings=[],
            lookup_status=LOOKUP_DONE,
            lookup_is_artist=True,
            candidates=[],
            active=True,
        )
    )
    db.commit()
    [match] = _matches(db, [_spin(artist="Andy Bell")])
    assert (match.member_name, match.artist_name) == ("Andy Bell", "Ride")
    assert [r.title for r in match.recordings] == ["Ride (Joe)"]

    ride.override_is_artist = False
    db.commit()
    assert _matches(db, [_spin(artist="Andy Bell")]) == []


def test_dismissed_notifications_stay_dismissed(db: Session):
    band = _band(db, "Ride")
    station_id_matches.dismiss(db, 1, band.id)
    db.commit()
    assert _matches(db, [_spin(1, "Ride")]) == []
    assert len(_matches(db, [_spin(2, "Ride")])) == 1


# The notification rule's step 3


def test_an_unsure_identity_asks_when_the_spin_cant_be_told(db: Session):
    _nemesis(db)
    [match] = _matches(db, [_spin()])
    assert match.ambiguous
    assert (match.candidate_name, match.candidate_disambiguation) == ("Nemesis", "band 0")


def test_a_spin_of_the_best_candidate_is_plain(db: Session):
    _nemesis(db)
    fetch = FakeFetch(
        {"/isrc/USABC1234567": {"recordings": [_credit(NEMESIS_1, "Nemesis")]}}
    )
    [match] = _matches(db, [_spin(isrc="usabc1234567")], fetch)
    assert not match.ambiguous


def test_a_spin_of_a_voted_out_candidate_gives_none(db: Session):
    # Three bands with the name: voting one out leaves two, still unsure
    band = _band(
        db,
        "Nemesis",
        candidates=(NEMESIS_1, NEMESIS_2, NEMESIS_3),
        musicbrainz_id=NEMESIS_1,
        identity_confidence=0.4,
    )
    _vote(db, band, "different", "1", NEMESIS_2)
    _vote(db, band, "different", "2", NEMESIS_2, spin=9)
    fetch = FakeFetch({"/release/": {"releases": [_credit(NEMESIS_2, "Nemesis")]}})
    assert _matches(db, [_spin(release="Birdforest EP")], fetch) == []


def test_a_sure_identity_never_asks_musicbrainz(db: Session):
    _band(db, "Deerhoof", candidates=(NEMESIS_1,), musicbrainz_id=NEMESIS_1)
    fetch = FakeFetch()
    [match] = _matches(db, [_spin(artist="Deerhoof", isrc="X")], fetch)
    assert not match.ambiguous
    assert fetch.urls == []


def test_resolving_a_spin(db: Session):
    spin = _spin(isrc="USX", release="Birdforest")
    both = {"recordings": [_credit(NEMESIS_1, "Nemesis"), _credit(NEMESIS_2, "Nemesis")]}
    other = {"recordings": [_credit(NEMESIS_1, "Someone Else")]}
    by_release = {"releases": [_credit(NEMESIS_2, "Nemesis"), _credit("x", "Guest")]}
    assert station_id_matches.resolve_spin(FakeFetch({"/isrc/": both}), spin) is None
    assert station_id_matches.resolve_spin(FakeFetch({"/isrc/": other}), spin) is None
    fetch = FakeFetch({"/isrc/": other, "/release/": by_release})
    assert station_id_matches.resolve_spin(fetch, spin) == NEMESIS_2
    assert "release%3A%22Birdforest%22%20AND%20artist%3A%22Nemesis%22" in fetch.urls[-1]


# Votes settle the identity


def test_votes_say_not_an_artist(db: Session):
    band = _band(db, "Riot")
    _vote(db, band, "not_artist", "studio")
    _vote(db, band, "not_artist", "studio", spin=2)
    # Studio votes count as one voter (decision 20)
    assert station_ids.effective(band, band_votes(db, band)).is_artist is True
    _vote(db, band, "not_artist", "7", spin=3)
    result = station_ids.effective(band, band_votes(db, band))
    assert (result.is_artist, result.source) == (False, "votes")
    # ...unless as many said it's the same band
    _vote(db, band, "same", "8", spin=4)
    _vote(db, band, "same", "9", spin=5)
    assert station_ids.effective(band, band_votes(db, band)).is_artist is True


def band_votes(db: Session, band: StationIdArtist) -> list:
    return station_ids.votes_by_artist(db, [band.id]).get(band.id, [])


def test_votes_settle_a_candidate(db: Session):
    band = _nemesis(db)
    _vote(db, band, "same", "1", NEMESIS_2)
    assert not station_ids.effective(band, band_votes(db, band)).settled
    _vote(db, band, "same", "2", NEMESIS_2, spin=2)
    result = station_ids.effective(band, band_votes(db, band))
    assert (result.musicbrainz_id, result.source, result.settled) == (
        NEMESIS_2,
        "votes",
        True,
    )
    # A "different" vote for it unsettles it
    _vote(db, band, "different", "3", NEMESIS_2, spin=3)
    assert station_ids.effective(band, band_votes(db, band)).musicbrainz_id == NEMESIS_1


def test_voting_out_every_other_candidate_settles_the_last(db: Session):
    band = _nemesis(db)
    _vote(db, band, "different", "1", NEMESIS_1)
    _vote(db, band, "different", "2", NEMESIS_1, spin=2)
    result = station_ids.effective(band, band_votes(db, band))
    assert (result.musicbrainz_id, result.settled) == (NEMESIS_2, True)
    # Settled, so a spin it can't tell is a plain notification
    [match] = _matches(db, [_spin(3)])
    assert not match.ambiguous


def test_unresolved_votes_only_count_toward_not_an_artist(db: Session):
    band = _nemesis(db)
    _vote(db, band, "same", "1", None)
    _vote(db, band, "same", "2", None, spin=2)
    assert not station_ids.effective(band, band_votes(db, band)).settled


# The endpoints


@pytest.fixture
def spins(db: Session, monkeypatch: pytest.MonkeyPatch):
    """Put spins in the cache, as if just fetched from Spinitron."""
    monkeypatch.setattr(settings, "spinitron_api_key", "fake-key")
    fetch = FakeFetch()
    monkeypatch.setattr(on_air_router, "ServerFetch", lambda _db: fetch)

    def put(*items: dict) -> FakeFetch:
        db.merge(
            SpinitronSpinCache(
                id=1, fetched_at=datetime.now(timezone.utc), spins=list(items)
            )
        )
        db.commit()
        return fetch

    return put


def test_the_dj_pages_get_notifications(client: TestClient, db: Session, spins, on_air):
    on_air(None)
    band = _nemesis(db)
    spins(_spin(5))
    response = client.get(API, headers=DJ_STUDIO)
    assert response.status_code == 200, response.text
    [match] = response.json()
    assert match["artist_id"] == band.id
    assert match["ambiguous"] is True
    assert match["recordings"] == [
        {"title": "Nemesis (Joe)", "length_seconds": 7.0, "is_legal": True}
    ]
    # Counted for KALX Staff Analytics once, however many polls
    client.get(API, headers=DJ_STUDIO)
    events = db.query(AnalyticsEvent).filter_by(event_type="station_id_notice").all()
    assert [(e.ref, e.entity_id) for e in events] == [("5", band.id)]

    dismissed = client.post(
        f"{API}/dismiss", json={"spin_id": 5, "artist_id": band.id}, headers=DJ_STUDIO
    )
    assert dismissed.status_code == 204
    assert client.get(API, headers=DJ_STUDIO).json() == []


def test_voting(client: TestClient, db: Session, spins, on_air):
    on_air(persona_id=7, name="DJ Foo")
    band = _nemesis(db)
    fetch = spins(_spin(5, release="Birdforest"))
    fetch.answers = {"/release/": {"releases": [_credit(NEMESIS_2, "Nemesis")]}}
    body = {"spin_id": 5, "artist_id": band.id, "kind": "different"}
    response = client.post(f"{API}/vote", json=body, headers=DJ_STUDIO)
    assert response.status_code == 204, response.text
    [vote] = db.query(StationIdVote).all()
    assert (vote.voter_key, vote.persona_id, vote.spin_musicbrainz_id) == (
        "7",
        7,
        NEMESIS_2,
    )
    assert vote.spin_release == "Birdforest"

    # Voting again changes the vote; "not an artist" is about the band
    body["kind"] = "not_artist"
    client.post(f"{API}/vote", json=body, headers=DJ_STUDIO)
    db.expire_all()
    [vote] = db.query(StationIdVote).all()
    assert vote.kind == "not_artist"
    [match] = client.get(API, headers=DJ_STUDIO).json()
    assert match["vote"] == "not_artist"


def test_a_signed_in_voter_is_recorded(client: TestClient, db: Session, spins, on_air):
    on_air(None)
    staff = Staff(email="sam@test.com", name="Sam", phone="5105550000")
    db.add(staff)
    db.commit()
    band = _band(db, "Ride")
    spins(_spin(5, "Ride"))
    body = {"spin_id": 5, "artist_id": band.id, "kind": "same"}
    client.post(
        f"{API}/vote", json=body, headers={**DJ_STUDIO, "X-Forwarded-User": "sam@test.com"}
    )
    vote = db.query(StationIdVote).one()
    assert (vote.voter_key, vote.staff_id) == ("studio", staff.id)


def test_voting_on_an_old_spin(client: TestClient, db: Session, spins, on_air):
    on_air(None)
    band = _band(db, "Ride")
    spins(_spin(5, "Ride"))
    body = {"spin_id": 99, "artist_id": band.id, "kind": "same"}
    assert client.post(f"{API}/vote", json=body, headers=DJ_STUDIO).status_code == 404


def test_the_admin_list_shows_votes(client: TestClient, db: Session):
    from tests.pass_giveaway.test_station_ids import _staff

    admin = _staff(db, "promo@test.com", "Promotions")
    band = _band(db, "Riot")
    _vote(db, band, "not_artist", "1")
    _vote(db, band, "not_artist", "2", spin=2)
    [artist] = client.get("/api/pass-giveaway/admin/station-ids", headers=admin).json()[
        "artists"
    ]
    assert artist["votes"] == {"same": 0, "different": 0, "not_artist": 2}
    assert (artist["is_artist"], artist["source"]) == (False, "votes")


# The nightly job tries unresolved votes again


def test_nightly_job_resolves_votes(db: Session, monkeypatch: pytest.MonkeyPatch):
    band = _nemesis(db)
    db.add(
        StationIdVote(
            artist_id=band.id,
            kind="same",
            spin_id=1,
            spin_artist="Nemesis",
            spin_isrc="USX",
            voter_key="1",
            resolution_attempted_at=datetime.now(timezone.utc) - timedelta(days=2),
        )
    )
    db.commit()
    fetch = FakeFetch({"/isrc/USX": {"recordings": [_credit(NEMESIS_2, "Nemesis")]}})

    async def overnights(_db):
        return SimpleNamespace(current=SimpleNamespace(title="OVERNIGHTS"))

    monkeypatch.setattr(station_id_nightly, "on_air", overnights)
    monkeypatch.setattr(station_id_nightly, "ServerFetch", lambda _db: fetch)
    monkeypatch.setattr(
        station_id_nightly, "_new_session", lambda: Session(bind=db.get_bind())
    )
    result = asyncio.run(station_id_nightly.run(db, trigger="scheduled"))
    assert result.success, result.message
    db.expire_all()
    assert db.query(StationIdVote).one().spin_musicbrainz_id == NEMESIS_2
