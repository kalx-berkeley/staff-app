"""Tests for prohibited callers (docs/pass-giveaway/specs/caller-id/plan.md, slice 2)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.specialty_show import SpecialtyShow
from app.models.staff import Staff
from app.models.staff_department import StaffDepartment
from app.models.staff_status import StaffStatus

DJ = "/api/dj/prohibited-callers"
ADMIN = "/api/pass-giveaway/admin/prohibited-callers"
DJ_STUDIO = {"X-Forwarded-For": "192.168.1.100"}  # in the default dj_studio_network


def _staff(db: Session, email: str, name: str, department: str | None = None) -> dict:
    staff = Staff(email=email, name=name, phone="5105550000")
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    if department:
        db.add(StaffDepartment(staff_id=staff.id, department=department))
    db.commit()
    return {"X-Forwarded-User": email}


@pytest.fixture
def promo(db: Session) -> dict:
    return _staff(db, "promo@test.com", "Pat Promo", "Promotions")


@pytest.fixture
def staff(db: Session) -> dict:
    return _staff(db, "staff@test.com", "Sam Staff", "Music")


def _add(client: TestClient, number="(415) 555-5555", note="Threatened the DJ"):
    response = client.post(DJ, json={"number": number, "note": note}, headers=DJ_STUDIO)
    assert response.status_code == 201, response.text
    return response.json()


def _events(db: Session) -> list[str]:
    return [
        e.event_type
        for e in db.query(AuditLog).filter(AuditLog.entity_type == "prohibited_caller")
    ]


def test_dj_adds_a_number_credited_to_who_is_on_air(
    client: TestClient, db: Session, on_air
):
    on_air(persona_id=7, name="DJ Foo")
    entry = _add(client, number="1-415-555-5555")
    assert entry["number"] == "4155555555"
    [note] = entry["notes"]
    assert note["text"] == "Threatened the DJ"
    assert note["author"] == "DJ Foo"
    assert note["can_edit"] is True

    listed = client.get(DJ, headers=DJ_STUDIO).json()
    assert [c["number"] for c in listed] == ["4155555555"]

    event = (
        db.query(AuditLog).filter(AuditLog.event_type == "prohibited_caller_added").one()
    )
    assert event.actor_role == "dj"
    assert event.details["by"] == "DJ Foo"
    assert event.details["number"] == "4155555555"


def test_adding_a_listed_number_adds_a_note(client: TestClient, db: Session, on_air):
    on_air(persona_id=7, name="DJ Foo")
    _add(client)
    entry = _add(client, number="4155555555", note="Called back three times")
    assert [n["text"] for n in entry["notes"]] == [
        "Called back three times",
        "Threatened the DJ",
    ]
    assert len(client.get(DJ, headers=DJ_STUDIO).json()) == 1


def test_numbers_and_notes_are_checked(client: TestClient, on_air):
    on_air(None)
    for body in ({"number": "555", "note": "x"}, {"number": "4155555555", "note": "  "}):
        assert client.post(DJ, json=body, headers=DJ_STUDIO).status_code == 400


def test_djs_edit_only_their_own_notes(client: TestClient, db: Session, on_air):
    on_air(persona_id=7, name="DJ Foo")
    entry = _add(client)
    note_id = entry["notes"][0]["id"]

    on_air(persona_id=8, name="DJ Bar")
    listed = client.get(DJ, headers=DJ_STUDIO).json()
    assert listed[0]["notes"][0]["can_edit"] is False
    response = client.patch(
        f"{DJ}/notes/{note_id}", json={"text": "changed"}, headers=DJ_STUDIO
    )
    assert response.status_code == 403
    assert client.delete(f"{DJ}/notes/{note_id}", headers=DJ_STUDIO).status_code == 403

    on_air(persona_id=7, name="DJ Foo")
    response = client.patch(
        f"{DJ}/notes/{note_id}", json={"text": "Threatened the DJ twice"}, headers=DJ_STUDIO
    )
    assert response.status_code == 200
    assert response.json()["notes"][0]["text"] == "Threatened the DJ twice"


def test_any_dj_of_a_show_edits_its_notes(client: TestClient, db: Session, on_air):
    show = SpecialtyShow(name="Lost Frequencies")
    db.add(show)
    db.commit()
    on_air(kind="music", name="Lost Frequencies", specialty_show_id=show.id, persona_id=7)
    entry = _add(client)
    assert entry["notes"][0]["author"].startswith("Lost Frequencies")

    # The same show, with another of its DJs
    on_air(kind="music", name="Lost Frequencies", specialty_show_id=show.id, persona_id=9)
    assert client.get(DJ, headers=DJ_STUDIO).json()[0]["notes"][0]["can_edit"] is True
    # That DJ on their own shift isn't the show
    on_air(persona_id=7, name="DJ Foo")
    assert client.get(DJ, headers=DJ_STUDIO).json()[0]["notes"][0]["can_edit"] is False


def test_notes_with_nobody_on_air(client: TestClient, on_air):
    on_air(None)
    entry = _add(client)
    assert entry["notes"][0]["author"] == "DJ studio"
    assert entry["notes"][0]["can_edit"] is False


def test_deleting_the_last_note_removes_the_number(client: TestClient, db: Session, on_air):
    on_air(persona_id=7, name="DJ Foo")
    entry = _add(client)
    entry = _add(client, number=entry["number"], note="Second")
    first, second = entry["notes"]
    remaining = client.delete(f"{DJ}/notes/{first['id']}", headers=DJ_STUDIO).json()
    assert [n["text"] for n in remaining["notes"]] == ["Threatened the DJ"]

    removed = client.delete(f"{DJ}/notes/{second['id']}", headers=DJ_STUDIO).json()
    assert removed["removed_at"] is not None
    assert removed["removed_by"] == "DJ Foo"
    assert client.get(DJ, headers=DJ_STUDIO).json() == []
    assert "prohibited_caller_removed" in _events(db)


def test_removed_numbers_can_be_restored_by_admins(
    client: TestClient, db: Session, on_air, promo, staff
):
    on_air(persona_id=7, name="DJ Foo")
    entry = _add(client)
    assert client.delete(f"{DJ}/{entry['id']}", headers=DJ_STUDIO).status_code == 200
    assert client.get(DJ, headers=DJ_STUDIO).json() == []

    # Only site and promotions admins
    assert client.get(ADMIN, headers=staff).status_code == 403
    assert client.get(ADMIN, headers=DJ_STUDIO).status_code == 401
    assert client.get(ADMIN, headers=promo).json() == []
    [removed] = client.get(ADMIN, params={"include_removed": True}, headers=promo).json()
    assert removed["removed_by"] == "DJ Foo"

    restored = client.post(f"{ADMIN}/{entry['id']}/restore", headers=promo).json()
    assert restored["removed_at"] is None
    assert [n["text"] for n in restored["notes"]] == ["Threatened the DJ"]
    assert len(client.get(DJ, headers=DJ_STUDIO).json()) == 1


def test_a_dj_adding_a_removed_number_restores_it(client: TestClient, on_air):
    on_air(persona_id=7, name="DJ Foo")
    entry = _add(client)
    client.delete(f"{DJ}/{entry['id']}", headers=DJ_STUDIO)
    again = _add(client, note="Back again")
    assert again["id"] == entry["id"]
    assert again["removed_at"] is None
    assert len(again["notes"]) == 2


def test_admins_change_numbers_and_any_note(client: TestClient, db: Session, on_air, promo):
    on_air(persona_id=7, name="DJ Foo")
    entry = _add(client)
    other = _add(client, number="5105551234")

    listed = client.get(ADMIN, headers=promo).json()
    assert all(n["can_edit"] for c in listed for n in c["notes"])

    changed = client.patch(
        f"{ADMIN}/{entry['id']}", json={"number": "4155550000"}, headers=promo
    )
    assert changed.json()["number"] == "4155550000"
    clash = client.patch(
        f"{ADMIN}/{entry['id']}", json={"number": other["number"]}, headers=promo
    )
    assert clash.status_code == 409

    note_id = entry["notes"][0]["id"]
    edited = client.patch(
        f"{ADMIN}/notes/{note_id}", json={"text": "Edited"}, headers=promo
    )
    assert edited.json()["notes"][0]["text"] == "Edited"
    added = client.post(
        f"{ADMIN}/{entry['id']}/notes", json={"text": "From the GM"}, headers=promo
    )
    assert added.json()["notes"][0]["author"] == "Pat Promo"
    assert "prohibited_caller_number_changed" in _events(db)

    # DJs can't change a number: there's no route for it
    assert (
        client.patch(
            f"{DJ}/{entry['id']}", json={"number": "1"}, headers=DJ_STUDIO
        ).status_code
        == 405
    )


def test_admin_notes_are_not_editable_by_djs(client: TestClient, on_air, promo):
    created = client.post(
        ADMIN, json={"number": "4155555555", "note": "From the GM"}, headers=promo
    ).json()
    on_air(persona_id=7, name="DJ Foo")
    [entry] = client.get(DJ, headers=DJ_STUDIO).json()
    assert entry["id"] == created["id"]
    assert entry["notes"][0]["can_edit"] is False
    assert entry["notes"][0]["author"] == "Pat Promo"
