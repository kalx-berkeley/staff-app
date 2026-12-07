"""Tests for studio caller ID (docs/pass-giveaway/specs/caller-id/plan.md)."""

from datetime import date, time

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.on_air_winner import OnAirWinner
from app.models.pass_model import Pass
from app.models.show import Show
from app.models.spinitron_persona import SpinitronPersona
from app.models.staff import Staff
from app.models.staff_status import StaffStatus
from app.models.venue import Venue

LOOKUP = "/api/dj/caller-lookup"
DJ_STUDIO = {"X-Forwarded-For": "192.168.1.100"}  # in the default dj_studio_network
ELSEWHERE = {"X-Forwarded-For": "203.0.113.5"}


def _staff(db: Session, name: str, phone: str, status: str = "Active", personas=None):
    staff = Staff(
        email=f"{name.split()[0].lower()}@test.com",
        name=name,
        phone=phone,
        spinitron_ids=personas,
    )
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status=status))
    db.commit()
    return staff


def _lookup(client: TestClient, phone: str, headers=DJ_STUDIO):
    return client.get(LOOKUP, params={"phone": phone}, headers=headers)


# ---------------------------------------------------------------------------
# Staff callers (decision 17)


def test_staff_caller_by_any_format(client: TestClient, db: Session):
    db.add_all(
        [SpinitronPersona(id=11, name="DJ Alexa"), SpinitronPersona(id=12, name="Lexi")]
    )
    _staff(db, "Alex Kim", "(415) 555-5555", personas=[12, 11])

    # The modem may send a leading 1
    for number in ("4155555555", "14155555555"):
        response = _lookup(client, number)
        assert response.status_code == 200
        assert response.json() == {
            "staff": [{"name": "Alex Kim", "dj_names": ["Lexi", "DJ Alexa"]}]
        }


def test_new_students_count_former_staff_dont(client: TestClient, db: Session):
    _staff(db, "New Student", "415-555-0001", status="🆕")
    _staff(db, "Former Staff", "415-555-0002", status="Inactive")
    assert _lookup(client, "4155550001").json()["staff"][0]["name"] == "New Student"
    assert _lookup(client, "4155550002").json() == {"staff": []}


def test_shared_numbers_and_partial_numbers(client: TestClient, db: Session):
    _staff(db, "Bea Two", "510 555 1234")
    _staff(db, "Ann One", "5105551234")
    assert [s["name"] for s in _lookup(client, "5105551234").json()["staff"]] == [
        "Ann One",
        "Bea Two",
    ]
    # Never a partial match
    assert _lookup(client, "5551234").json() == {"staff": []}
    assert _lookup(client, "").json() == {"staff": []}


def test_lookup_never_returns_contact_details(client: TestClient, db: Session):
    _staff(db, "Alex Kim", "4155555555")
    body = _lookup(client, "4155555555").text
    assert "alex@test.com" not in body
    assert "555" not in body


def test_lookup_needs_the_dj_studio(client: TestClient, db: Session):
    _staff(db, "Alex Kim", "4155555555")
    assert _lookup(client, "4155555555", headers=ELSEWHERE).status_code == 401


# ---------------------------------------------------------------------------
# Frequent callers (decision 16)


def _show(db: Session, venue: Venue, show_date: date, name: str) -> Show:
    show = Show(
        event_name=name,
        venue_id=venue.id,
        show_date=show_date,
        show_time=time(20, 0),
        age_restriction="all_ages",
        wheelchair_accessible="yes",
        num_pass_pairs=1,
        status="published",
    )
    db.add(show)
    db.commit()
    return show


def _recent_winner(db: Session):
    venue = Venue(name="The Venue", address="1 Main St", win_frequency_days=30)
    db.add(venue)
    db.commit()
    won = _show(db, venue, date(2026, 11, 30), "Band X")
    p = Pass(show_id=won.id, pass_type="pair", status="given_away")
    db.add(p)
    db.flush()
    db.add(
        OnAirWinner(
            pass_id=p.id,
            venue_id=venue.id,
            show_id=won.id,
            recipient_name="Jane Doe",
            recipient_phone="4155555555",
        )
    )
    db.commit()
    return venue, _show(db, venue, date(2026, 12, 10), "Band Y")


def _warnings(db: Session) -> int:
    return (
        db.query(AuditLog).filter(AuditLog.event_type == "winner_frequency_warning").count()
    )


def test_caller_id_check_names_the_winner_without_logging(client: TestClient, db: Session):
    venue, show = _recent_winner(db)
    response = client.get(
        f"/api/venues/{venue.id}/check-winner",
        params={"phone": "4155555555", "show_id": show.id, "source": "caller_id"},
        headers=DJ_STUDIO,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["eligible"] is False
    assert body["last_winner_name"] == "Jane Doe"
    assert body["last_win_show"] == "Band X"
    assert body["last_win_date"] == "2026-11-30"
    assert body["required_days"] == 30
    # A ringing phone isn't a winner the form warned about
    assert _warnings(db) == 0


def test_form_check_still_logs(client: TestClient, db: Session):
    venue, show = _recent_winner(db)
    response = client.get(
        f"/api/venues/{venue.id}/check-winner",
        params={"phone": "4155555555", "show_id": show.id},
        headers=DJ_STUDIO,
    )
    assert response.json()["last_winner_name"] == "Jane Doe"
    assert _warnings(db) == 1
