"""Tests for station ID uploads, corrections and the nightly lookup
(docs/pass-giveaway/specs/station-id-spins/plan.md, Phase 2 part 1)."""

import asyncio
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.job_log import JobLog
from app.models.staff import Staff
from app.models.staff_department import StaffDepartment
from app.models.staff_status import StaffStatus
from app.models.station_id import (
    LOOKUP_DONE,
    LOOKUP_PENDING,
    StationIdArtist,
    StationIdTitleCorrection,
)
from app.pass_giveaway.services import station_id_nightly, station_ids

API = "/api/pass-giveaway/admin/station-ids"
HEADER = "TITLE,LENGTH,Legal ID\n"
ENRICHED_HEADER = (
    "TITLE,LENGTH,Legal ID,artist_name,is_artist,artist_confidence,musicbrainz_id,"
    "identity_confidence,candidates,aliases,reasons,possible_misspelling,"
    "override_artist_name,override_is_artist,override_musicbrainz_id\n"
)
MBID = "5b11f4ce-a62d-471e-81fc-a69a8278c7da"
OTHER_MBID = "8d60189e-c8a0-4f27-ac80-ef6ce3d73ce0"


def _staff(db: Session, email: str, department: str) -> dict:
    staff = Staff(email=email, name=email.split("@")[0], phone="5105550000")
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    db.add(StaffDepartment(staff_id=staff.id, department=department))
    db.commit()
    return {"X-Forwarded-User": email, "X-Forwarded-For": "10.0.0.1"}


@pytest.fixture
def admin(db: Session) -> dict:
    return _staff(db, "promo@test.com", "Promotions")


def _csv(*rows: str, header: str = HEADER) -> bytes:
    return (header + "\n".join(rows) + "\n").encode()


def _upload(client: TestClient, headers: dict, content: bytes, step: str = "apply"):
    response = client.post(
        f"{API}/{step}",
        files={"file": ("export.csv", content, "text/csv")},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


def _band(db: Session, name: str) -> StationIdArtist:
    db.expire_all()
    return (
        db.query(StationIdArtist)
        .filter(StationIdArtist.name == name, StationIdArtist.alias_of_id.is_(None))
        .one()
    )


def _artists_of(db: Session, title: str) -> list[str]:
    db.expire_all()
    from app.models.station_id import StationIdRecording

    recording = db.query(StationIdRecording).filter_by(title=title).first()
    return sorted(a.name for a in recording.artists)


def _artist(mbid: str, name: str, type_: str = "Group", **extra) -> dict:
    return {"id": mbid, "name": name, "sort-name": name, "type": type_, **extra}


class FakeMusicBrainz:
    """Answers MusicBrainz URLs from canned searches (phrase queries)."""

    def __init__(self, searches: dict, members: dict | None = None) -> None:
        self.searches = searches
        self.members = members or {}
        self.urls: list[str] = []

    def __call__(self, url: str) -> dict | None:
        self.urls.append(url)
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        if parsed.path.endswith("/artist/"):
            return {"artists": self.searches.get(query["query"][0], [])}
        if parsed.path.endswith("/release-group"):
            return {"release-group-count": 0}
        mbid = parsed.path.rsplit("/", 1)[-1]
        return {
            "relations": [
                {"type": "member of band", "artist": {"id": member_id, "name": name}}
                for name, member_id in self.members.get(mbid, [])
            ]
        }


# Uploads


def test_upload_adds_recordings_and_queues_new_names(
    client: TestClient, db: Session, admin: dict
):
    content = _csv(
        "Rancid (Tim),00:00:04.7,True",
        "Rancid (Tune),00:01:02.5,False",
        "Relax It's KALX,00:00:10.0,True",
    )
    preview = _upload(client, admin, content, "preview")
    assert preview["recordings"] == 3
    assert sorted(preview["new_names"]) == ["Rancid", "Relax It's KALX"]
    assert db.query(StationIdArtist).count() == 0

    summary = _upload(client, admin, content)
    assert summary == preview
    rancid = _band(db, "Rancid")
    assert rancid.lookup_status == LOOKUP_PENDING
    assert rancid.member_readings == [["Tim"]]
    assert [r.length_seconds for r in rancid.recordings] == [4.7, 62.5]
    [event] = db.query(AuditLog).filter_by(event_type="station_ids_uploaded").all()
    assert event.details["recordings"] == 3


def test_reupload_keeps_artists_by_name(client: TestClient, db: Session, admin: dict):
    _upload(client, admin, _csv("King Brit,00:00:04.0,True", "Deerhoof,00:00:05.0,True"))
    deerhoof = _band(db, "Deerhoof")
    deerhoof.override_musicbrainz_id = MBID
    db.commit()

    summary = _upload(
        client,
        admin,
        _csv("King Britt,00:00:04.0,True", "Deerhoof (Satomi),00:00:05.0,True"),
    )
    assert summary["added_titles"] == ["Deerhoof (Satomi)", "King Britt"]
    assert summary["removed_titles"] == ["Deerhoof", "King Brit"]
    assert summary["new_names"] == ["King Britt"]
    assert summary["inactive_names"] == ["King Brit"]
    assert _band(db, "Deerhoof").override_musicbrainz_id == MBID
    assert _band(db, "King Brit").active is False


def test_upload_reports_bad_rows_and_rejects_bad_files(client: TestClient, admin: dict):
    summary = _upload(
        client,
        admin,
        _csv("Deerhoof,00:00:05.0,True", "Wilco,soon,True", "Yo La Tengo,00:00:04,maybe"),
    )
    assert summary["recordings"] == 1
    assert len(summary["errors"]) == 2

    response = client.post(
        f"{API}/apply",
        files={"file": ("x.csv", b"NAME,SECONDS\nWilco,4\n", "text/csv")},
        headers=admin,
    )
    assert response.status_code == 400
    assert "TITLE" in response.json()["detail"]


def test_only_admins_can_use_station_ids(client: TestClient, db: Session):
    staff = _staff(db, "music@test.com", "Music")
    assert client.get(API, headers=staff).status_code == 403


def test_first_upload_imports_the_enriched_csv(
    client: TestClient, db: Session, admin: dict
):
    rows = [
        (
            f"Rancid (Tim),00:00:04.7,True,Rancid,True,0.95,{MBID},0.97,{MBID}|Rancid|,"
            f"Tim Armstrong|{OTHER_MBID}|0.950|,exact,,,,"
        ),
        "Five - 6 - 7 - 8s,00:00:04.0,True,Five,True,0.4,,0.3,,,,,The 5.6.7.8's,,",
        "Alphabet Song,00:00:04.0,True,alphabet,True,0.73,,0.1,,,,,,False,",
        "Carr Ian & Tweed Karen,00:00:04.0,True,Ian Carr & Karen Tweed,False,0.2,,0,,,,,,,",
    ]
    summary = _upload(client, admin, _csv(*rows, header=ENRICHED_HEADER))
    assert summary["imported_enriched"] is True
    assert summary["errors"] == []

    rancid = _band(db, "Rancid")
    assert rancid.lookup_status == LOOKUP_DONE
    assert station_ids.effective(rancid).musicbrainz_id == MBID
    [alias] = rancid.aliases
    assert (alias.name, alias.lookup_musicbrainz_id) == ("Tim Armstrong", OTHER_MBID)
    assert station_ids.effective(_band(db, "alphabet")).is_artist is False
    assert _artists_of(db, "Five - 6 - 7 - 8s") == ["The 5.6.7.8's"]
    assert _band(db, "The 5.6.7.8's").lookup_status == LOOKUP_PENDING
    # A joined name waits for the lookup to decide whether to split it
    assert _band(db, "Ian Carr & Karen Tweed").lookup_status == LOOKUP_PENDING


def test_enriched_import_flags_conflicting_overrides(client: TestClient, admin: dict):
    rows = [
        "Riot,00:00:04.0,True,Riot,True,0.7,,0.1,,,,,,False,",
        "Riot (2),00:00:04.0,True,Riot,True,0.7,,0.1,,,,,,True,",
    ]
    summary = _upload(client, admin, _csv(*rows, header=ENRICHED_HEADER))
    assert any("differ" in e for e in summary["errors"])


def test_later_enriched_uploads_only_read_the_export_columns(
    client: TestClient, db: Session, admin: dict
):
    _upload(client, admin, _csv("Deerhoof,00:00:05.0,True"))
    rows = ["Deerhoof,00:00:05.0,True,Deerhoof,False,0.1,,0,,,,,,False,"]
    summary = _upload(client, admin, _csv(*rows, header=ENRICHED_HEADER))
    assert summary["imported_enriched"] is False
    assert _band(db, "Deerhoof").override_is_artist is None


# Corrections


def test_artist_corrections(client: TestClient, db: Session, admin: dict):
    _upload(client, admin, _csv("Deerhoof,00:00:05.0,True"))
    band = _band(db, "Deerhoof")
    url = f"{API}/{band.id}/override"

    bad = client.put(url, json={"override_musicbrainz_id": "aa47be-cbc5"}, headers=admin)
    assert bad.status_code == 400

    response = client.put(url, json={"override_musicbrainz_id": MBID}, headers=admin)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["musicbrainz_id"], body["source"], body["is_artist"]) == (
        MBID,
        "correction",
        True,
    )
    response = client.put(url, json={"override_is_artist": False}, headers=admin)
    assert response.json()["is_artist"] is False
    assert (
        db.query(AuditLog).filter_by(event_type="station_id_artist_corrected").count() == 2
    )


def test_title_corrections(client: TestClient, db: Session, admin: dict):
    _upload(
        client,
        admin,
        _csv(
            '"Wareham, Dean (Galaxy 500, Luna)",00:00:05.0,True',
            "Five - 6 - 7 - 8s,00:00:04.0,True",
        ),
    )
    assert _artists_of(db, "Wareham, Dean (Galaxy 500, Luna)") == ["Dean Wareham"]

    response = client.post(
        f"{API}/title-corrections",
        json={
            "title": "Wareham, Dean (Galaxy 500, Luna)",
            "artist_names": ["Dean Wareham", " Galaxie 500 ", "Luna", "luna", ""],
        },
        headers=admin,
    )
    assert response.status_code == 201, response.text
    correction = response.json()
    assert correction["artist_names"] == ["Dean Wareham", "Galaxie 500", "Luna"]
    assert correction["orphaned"] is False
    assert _artists_of(db, "Wareham, Dean (Galaxy 500, Luna)") == [
        "Dean Wareham",
        "Galaxie 500",
        "Luna",
    ]
    assert _band(db, "Luna").lookup_status == LOOKUP_PENDING

    # No artists: a produced ID
    [read] = _artists_of(db, "Five - 6 - 7 - 8s")
    response = client.post(
        f"{API}/title-corrections",
        json={"title": "Five - 6 - 7 - 8s", "artist_names": []},
        headers=admin,
    )
    assert _artists_of(db, "Five - 6 - 7 - 8s") == []
    assert _band(db, read).active is False

    # Deleting it goes back to the parser's reading
    client.delete(f"{API}/title-corrections/{response.json()['id']}", headers=admin)
    assert _artists_of(db, "Five - 6 - 7 - 8s") == [read]


def test_renamed_title_orphans_its_correction_until_moved(
    client: TestClient, db: Session, admin: dict
):
    _upload(client, admin, _csv("Five - 6 - 7 - 8s,00:00:04.0,True"))
    created = client.post(
        f"{API}/title-corrections",
        json={"title": "Five - 6 - 7 - 8s", "artist_names": ["The 5.6.7.8's"]},
        headers=admin,
    ).json()

    summary = _upload(client, admin, _csv("5.6.7.8s,00:00:04.0,True"))
    assert summary["orphaned_corrections"] == ["Five - 6 - 7 - 8s"]
    [listed] = client.get(f"{API}/title-corrections", headers=admin).json()
    assert listed["orphaned"] is True

    moved = client.put(
        f"{API}/title-corrections/{created['id']}",
        json={"title": "5.6.7.8s", "artist_names": ["The 5.6.7.8's"]},
        headers=admin,
    ).json()
    assert moved["orphaned"] is False
    assert _artists_of(db, "5.6.7.8s") == ["The 5.6.7.8's"]


def test_a_title_has_one_correction(client: TestClient, admin: dict):
    body = {"title": "Riot", "artist_names": ["Riot"]}
    assert (
        client.post(f"{API}/title-corrections", json=body, headers=admin).status_code == 201
    )
    assert (
        client.post(f"{API}/title-corrections", json=body, headers=admin).status_code == 400
    )


def test_list_searches_and_filters(client: TestClient, db: Session, admin: dict):
    _upload(client, admin, _csv("Rancid (Tim),00:00:04.7,True", "Deerhoof,00:00:05.0,True"))
    _band(db, "Deerhoof").possible_misspelling = {"id": MBID, "name": "Deerhof"}
    db.commit()

    body = client.get(API, params={"q": "tim"}, headers=admin).json()
    assert [a["name"] for a in body["artists"]] == ["Rancid"]
    assert body["waiting"] == 2
    assert body["recordings"] == 2
    body = client.get(API, params={"filter": "misspellings"}, headers=admin).json()
    assert [a["name"] for a in body["artists"]] == ["Deerhoof"]
    assert body["artists"][0]["possible_misspelling"]["name"] == "Deerhof"


def test_report_download(client: TestClient, admin: dict):
    _upload(client, admin, _csv("Rancid (Tim),00:00:04.7,True"))
    response = client.get(f"{API}/export.csv", headers=admin)
    assert response.status_code == 200
    lines = response.text.splitlines()
    assert lines[0].startswith("TITLE,LENGTH,Legal ID,artist")
    assert lines[1].startswith("Rancid (Tim),00:00:04.7,True,Rancid,,,pending,pending")


# The lookup


def _pending(client: TestClient, admin: dict, *titles: str) -> None:
    _upload(client, admin, _csv(*(f'"{t}",00:00:04.0,True' for t in titles)))


def test_lookup_identifies_a_name_and_its_members(
    client: TestClient, db: Session, admin: dict
):
    _pending(client, admin, "Ride (Andy Bell)")
    fetch = FakeMusicBrainz(
        {'"Ride"': [_artist("r1", "Ride")]}, members={"r1": [("Andy Bell", "ab1")]}
    )
    assert station_ids.look_up_pending(db, fetch, lambda: True) == 1
    ride = _band(db, "Ride")
    assert ride.lookup_status == LOOKUP_DONE
    assert ride.lookup_musicbrainz_id == "r1"
    assert station_ids.effective(ride).is_artist is True
    assert [(a.name, a.lookup_musicbrainz_id) for a in ride.aliases] == [
        ("Andy Bell", "ab1")
    ]


def test_a_title_reading_links_to_the_existing_artist(
    client: TestClient, db: Session, admin: dict
):
    _pending(client, admin, "Dead Milkmen")
    fetch = FakeMusicBrainz({'"Dead Milkmen"': [_artist("d1", "The Dead Milkmen")]})
    station_ids.look_up_pending(db, fetch, lambda: True)
    assert _band(db, "The Dead Milkmen").lookup_status == LOOKUP_DONE

    # "Dead Milkmen 2" reads as "Dead Milkmen" too, which is already known
    summary = _upload(client, admin, _csv("Dead Milkmen 2,00:00:04.0,True"))
    assert summary["new_names"] == []
    assert _artists_of(db, "Dead Milkmen 2") == ["The Dead Milkmen"]


def test_lookup_merges_a_name_into_the_existing_artist(
    client: TestClient, db: Session, admin: dict
):
    fetch = FakeMusicBrainz({
        '"Charlotte Adigéry"': [_artist("c1", "Charlotte Adigéry", "Person")],
        "Charlotte AND Adig*": [_artist("c1", "Charlotte Adigéry", "Person")],
    })
    _pending(client, admin, "Charlotte Adigéry")
    station_ids.look_up_pending(db, fetch, lambda: True)
    _band(db, "Charlotte Adigéry").override_is_artist = True
    db.commit()

    # A title that lost a character is only known to be her once looked up
    _pending(client, admin, "Charlotte Adigéry", "Adig\ufffdry, Charlotte")
    assert _band(db, "Charlotte Adig\ufffdry").lookup_status == LOOKUP_PENDING
    station_ids.look_up_pending(db, fetch, lambda: True)
    db.expire_all()
    names = [a.name for a in db.query(StationIdArtist)]
    assert names == ["Charlotte Adigéry"]
    assert _artists_of(db, "Adig\ufffdry, Charlotte") == ["Charlotte Adigéry"]
    assert _band(db, "Charlotte Adigéry").override_is_artist is True


def test_lookup_splits_several_artists(client: TestClient, db: Session, admin: dict):
    _pending(client, admin, "Carr, Ian & Tweed, Karen")
    # The joined name and then both parts, in one run
    fetch = FakeMusicBrainz({
        '"Ian Carr"': [_artist("i1", "Ian Carr", "Person")],
        '"Karen Tweed"': [_artist("k1", "Karen Tweed", "Person")],
    })
    assert station_ids.look_up_pending(db, fetch, lambda: True) == 3
    joined = _band(db, "Ian Carr & Karen Tweed")
    assert joined.split_into == ["Ian Carr", "Karen Tweed"]
    assert joined.active is False
    assert _artists_of(db, "Carr, Ian & Tweed, Karen") == ["Ian Carr", "Karen Tweed"]
    # The parts are looked up like any name, and later uploads link to them
    assert _band(db, "Ian Carr").lookup_musicbrainz_id == "i1"
    assert _band(db, "Karen Tweed").lookup_status == LOOKUP_DONE
    _pending(client, admin, "Carr, Ian & Tweed, Karen")
    assert _artists_of(db, "Carr, Ian & Tweed, Karen") == ["Ian Carr", "Karen Tweed"]


@pytest.mark.parametrize(
    "searches",
    [
        # The whole name is one act
        {
            '"Tegan Sara"': [_artist("t1", "Tegan and Sara")],
            '"Tegan"': [_artist("t2", "Tegan")],
            '"Sara"': [_artist("s1", "Sara")],
        },
        # A part isn't an artist
        {'"Tegan"': [_artist("t2", "Tegan")]},
        # A part is a one-word name several artists share
        {
            '"Tegan"': [_artist("t2", "Tegan")],
            '"Sara"': [_artist(f"s{i}", "Sara") for i in range(3)],
        },
    ],
)
def test_lookup_keeps_a_name_whole_unless_it_can_tell(
    client: TestClient, db: Session, admin: dict, searches: dict
):
    _pending(client, admin, "Tegan & Sara")
    station_ids.look_up_pending(db, FakeMusicBrainz(searches), lambda: True)
    db.expire_all()
    [band] = db.query(StationIdArtist).filter(StationIdArtist.alias_of_id.is_(None)).all()
    assert band.split_into is None
    assert band.lookup_status == LOOKUP_DONE
    assert _artists_of(db, "Tegan & Sara") == [band.name]


def test_lookup_reports_a_possible_misspelling(
    client: TestClient, db: Session, admin: dict
):
    _pending(client, admin, "Eargasm")
    station_ids.look_up_pending(
        db, FakeMusicBrainz({'"Eargasm"': [_artist("f1", "Feargasm")]}), lambda: True
    )
    band = _band(db, "Eargasm")
    assert band.lookup_musicbrainz_id is None
    assert band.possible_misspelling["name"] == "Feargasm"


def test_new_members_queue_a_band_again(client: TestClient, db: Session, admin: dict):
    _pending(client, admin, "Ride")
    fetch = FakeMusicBrainz({'"Ride"': [_artist("r1", "Ride")]})
    station_ids.look_up_pending(db, fetch, lambda: True)
    _pending(client, admin, "Ride")
    assert _band(db, "Ride").lookup_status == LOOKUP_DONE
    _pending(client, admin, "Ride", "Ride (Andy Bell)")
    assert _band(db, "Ride").lookup_status == LOOKUP_PENDING


def test_queue_lookup_again(client: TestClient, db: Session, admin: dict):
    _pending(client, admin, "Ride")
    station_ids.look_up_pending(db, FakeMusicBrainz({}), lambda: True)
    band = _band(db, "Ride")
    response = client.post(f"{API}/{band.id}/lookup", headers=admin)
    assert response.json()["lookup_status"] == LOOKUP_PENDING


# The nightly job


@pytest.fixture
def nightly(db: Session, monkeypatch: pytest.MonkeyPatch):
    """Run the nightly job against the test database, with a given slot on air."""
    fetch = FakeMusicBrainz({'"Ride"': [_artist("r1", "Ride")]})

    def run(title: str | None):
        async def fake_on_air(_db):
            slot = SimpleNamespace(title=title) if title is not None else None
            return SimpleNamespace(current=slot)

        monkeypatch.setattr(station_id_nightly, "on_air", fake_on_air)
        monkeypatch.setattr(station_id_nightly, "ServerFetch", lambda _db: fetch)
        monkeypatch.setattr(
            station_id_nightly, "_new_session", lambda: Session(bind=db.get_bind())
        )
        return asyncio.run(station_id_nightly.run(db, trigger="scheduled"))

    return run


def test_nightly_lookup_waits_for_overnights(
    client: TestClient, db: Session, admin: dict, nightly
):
    _pending(client, admin, "Ride")
    result = nightly("The Morning Show")
    assert "only looked up while KALX Overnights" in result.message
    assert _band(db, "Ride").lookup_status == LOOKUP_PENDING
    assert db.query(JobLog).count() == 0

    result = nightly("Overnights")
    assert result.success, result.message
    assert _band(db, "Ride").lookup_status == LOOKUP_DONE
    assert db.query(JobLog).filter_by(job_id="station_id_lookups").count() == 1


def test_nightly_lookup_with_nothing_waiting(db: Session, nightly):
    assert nightly("OVERNIGHTS").message == "No station ID names are waiting"
    assert db.query(JobLog).count() == 0


def test_title_corrections_survive_in_the_database(db: Session):
    """A correction is stored by exact title, so a re-export keeps it."""
    db.add(StationIdTitleCorrection(title="Riot", artist_names=["Riot"]))
    db.commit()
    assert db.query(StationIdTitleCorrection).one().artist_names == ["Riot"]
