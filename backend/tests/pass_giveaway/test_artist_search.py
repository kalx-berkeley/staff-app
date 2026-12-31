"""Tests for the show form's MusicBrainz artist search and genre suggestion."""

from urllib.parse import parse_qs, urlparse

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.staff import Staff
from app.models.staff_department import StaffDepartment
from app.pass_giveaway.services import musicbrainz_fetch
from app.pass_giveaway.services.artist_search import search_artists

GET_JSON = "app.common.services.cache_service._get_json"
ARTIST = {
    "id": "abc",
    "name": "Wolf Parade",
    "type": "Group",
    "country": "CA",
    "disambiguation": "Montreal",
    "score": 100,
    "tags": [{"name": "indie rock", "count": 3}, {"name": "canadian", "count": 1}],
}


@pytest.fixture(autouse=True)
def no_spacing(monkeypatch):
    monkeypatch.setattr(musicbrainz_fetch, "REQUEST_INTERVAL_SECONDS", 0)


@pytest.fixture
def promotions_staff(db: Session) -> Staff:
    staff = Staff(email="pat@bands.test", name="Pat", phone="555-0100", lifecycle="Staffer")
    db.add(staff)
    db.flush()
    db.add(StaffDepartment(staff_id=staff.id, department="Promotions"))
    db.commit()
    return staff


@pytest.fixture
def queries(monkeypatch) -> list[str]:
    """Answer every search with ARTIST, recording the search queries."""
    seen: list[str] = []

    def get_json(url, headers):
        seen.append(parse_qs(urlparse(url).query)["query"][0])
        return {"artists": [ARTIST]}

    monkeypatch.setattr(GET_JSON, get_json)
    return seen


def test_search_returns_artists(client: TestClient, promotions_staff: Staff, queries):
    response = client.get(
        "/api/shows/musicbrainz/search",
        params={"name": "Wolf Parade"},
        headers={"X-Forwarded-User": promotions_staff.email},
    )
    assert response.json() == [{**ARTIST, "tags": ["indie rock", "canadian"]}]


def test_genre_is_the_top_tag(client: TestClient, promotions_staff: Staff, queries):
    response = client.get(
        "/api/shows/suggest-genre",
        params={"event_name": "Wolf Parade"},
        headers={"X-Forwarded-User": promotions_staff.email},
    )
    assert response.json() == {"genres": ["Indie Rock"]}


def test_query_is_escaped_and_cached(db: Session, queries):
    search_artists(db, "AC/DC AND Friends!")
    search_artists(db, "AC/DC AND Friends!")
    assert queries == [r"artist:(ac\/dc and friends\!)"]
    assert search_artists(db, "  ") == []


@pytest.mark.parametrize(
    "path, params",
    [
        ("/api/shows/musicbrainz/search", {"name": "Wolf Parade"}),
        ("/api/shows/suggest-genre", {"event_name": "Wolf Parade"}),
    ],
)
@pytest.mark.parametrize(
    "error",
    [httpx2.ConnectTimeout("MusicBrainz is down"), ValueError("not JSON")],
    ids=["timeout", "error-page"],
)
def test_failure_is_tried_once_and_answers_503(
    client: TestClient, promotions_staff: Staff, monkeypatch, path, params, error
):
    calls = []

    def fail(url, headers):
        calls.append(url)
        raise error

    monkeypatch.setattr(GET_JSON, fail)
    response = client.get(
        path, params=params, headers={"X-Forwarded-User": promotions_staff.email}
    )
    assert response.status_code == 503
    assert "MusicBrainz is busy" in response.json()["detail"]
    assert len(calls) == 1


def test_other_searches_do_not_wait_for_a_slow_one(db: Session, monkeypatch):
    lock_was_free = []

    def slow(url, headers):
        # What another search would need while this one waits for MusicBrainz
        lock_was_free.append(musicbrainz_fetch._lock.acquire(blocking=False))
        musicbrainz_fetch._lock.release()
        return {"artists": []}

    monkeypatch.setattr(GET_JSON, slow)
    search_artists(db, "Wolf Parade")
    assert lock_was_free == [True]
