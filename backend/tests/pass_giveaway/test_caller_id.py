"""Tests for studio caller ID (docs/pass-giveaway/specs/caller-id/plan.md)."""

from datetime import date, datetime, time, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.on_air_winner import OnAirWinner
from app.models.pass_model import Pass
from app.models.show import Show
from app.models.spinitron_persona import SpinitronPersona
from app.models.staff import Staff
from app.models.staff_department import StaffDepartment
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


# ---------------------------------------------------------------------------
# Winners' caller ID (decision 18)


def _open_show(db: Session) -> Pass:
    venue = Venue(name="The Hall", address="2 Main St")
    db.add(venue)
    db.commit()
    show = _show(db, venue, date.today() + timedelta(days=5), "Band Z")
    p = Pass(show_id=show.id, pass_type="pair", status="available")
    db.add(p)
    db.commit()
    return p


def _give_away(client: TestClient, pass_id: int, **caller_id):
    return client.post(
        f"/api/passes/{pass_id}/giveaway",
        json={
            "recipient_name": "Dakota Reyes",
            "recipient_phone": "510-555-0177",
            **caller_id,
        },
        headers=DJ_STUDIO,
    )


def test_giveaway_records_the_number_called_from(client: TestClient, db: Session, on_air):
    on_air(persona_id=7, name="DJ Foo")
    p = _open_show(db)
    response = _give_away(
        client,
        p.id,
        called_from="1-415-555-1234",
        called_on_line=2,
        filled_from_caller_id=True,
    )
    assert response.status_code == 200, response.text
    winner = db.query(OnAirWinner).filter(OnAirWinner.pass_id == p.id).one()
    assert winner.recipient_phone == "5105550177"
    assert winner.called_from == "14155551234"
    assert winner.called_on_line == 2
    assert winner.filled_from_caller_id is True


def test_giveaway_without_caller_id(client: TestClient, db: Session, on_air):
    on_air(persona_id=7, name="DJ Foo")
    p = _open_show(db)
    assert _give_away(client, p.id, called_on_line=1).status_code == 200
    winner = db.query(OnAirWinner).filter(OnAirWinner.pass_id == p.id).one()
    assert (winner.called_from, winner.called_on_line, winner.filled_from_caller_id) == (
        None,
        None,
        None,
    )


# ---------------------------------------------------------------------------
# "Same caller ID" linked-caller suggestions (decision 19)

SUGGESTIONS = "/api/pass-giveaway/admin/callers/suggestions"


def _promo(db: Session) -> dict:
    staff = Staff(email="promo@test.com", name="Pat Promo", phone="5105550000")
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    db.add(StaffDepartment(staff_id=staff.id, department="Promotions"))
    db.commit()
    return {"X-Forwarded-User": staff.email}


_won = 0


def _winner(db: Session, name: str, phone: str, called_from: str | None = None):
    global _won
    _won += 1
    venue = db.query(Venue).filter(Venue.name == "The Arena").first()
    if venue is None:
        venue = Venue(name="The Arena", address="3 Main St", win_frequency_days=30)
        db.add(venue)
        db.commit()
    show = _show(db, venue, date(2026, 6, 1) + timedelta(days=40 * _won), f"Show {_won}")
    p = Pass(show_id=show.id, pass_type="pair", status="given_away")
    db.add(p)
    db.flush()
    db.add(
        OnAirWinner(
            pass_id=p.id,
            venue_id=venue.id,
            show_id=show.id,
            recipient_name=name,
            recipient_phone=phone,
            called_from=called_from,
            created_at=datetime.now(timezone.utc) - timedelta(days=100 - _won),
        )
    )
    db.commit()


def test_different_names_calling_from_one_number(client: TestClient, db: Session):
    promo = _promo(db)
    _winner(db, "Jane Doe", "4155550001", called_from="4155559999")
    _winner(db, "Mary Smith", "4155550002", called_from="4155559999")
    _winner(db, "Someone Else", "4155550003")
    [group] = client.get(SUGGESTIONS, headers=promo).json()
    assert group["reasons"] == ["same_caller_id"]
    assert group["called_from"] == ["4155559999"]
    assert [p["phone"] for p in group["phones"]] == ["4155550001", "4155550002"]
    assert group["status"] == "unreviewed"
    assert {w["called_from"] for w in group["wins"]} == {"4155559999"}


def test_calling_from_another_winners_number(client: TestClient, db: Session):
    promo = _promo(db)
    _winner(db, "Jane Doe", "4155550001")
    # Gave another number, but called from Jane's (with a leading 1)
    _winner(db, "J Doe", "4155550002", called_from="14155550001")
    [group] = client.get(SUGGESTIONS, headers=promo).json()
    assert [p["phone"] for p in group["phones"]] == ["4155550001", "4155550002"]
    assert "same_caller_id" in group["reasons"]


def test_one_suggestion_when_names_and_caller_id_agree(client: TestClient, db: Session):
    promo = _promo(db)
    _winner(db, "Jamie Torres", "4155550001", called_from="4155559999")
    _winner(db, "Jamie Tores", "4155550002", called_from="4155559999")
    [group] = client.get(SUGGESTIONS, headers=promo).json()
    assert group["reasons"] == ["similar_name", "same_caller_id"]


def test_calling_from_their_own_number_suggests_nothing(client: TestClient, db: Session):
    promo = _promo(db)
    _winner(db, "Jane Doe", "4155550001", called_from="4155550001")
    _winner(db, "Mary Smith", "4155550002", called_from="4155550002")
    assert client.get(SUGGESTIONS, headers=promo).json() == []


def test_dismissing_a_caller_id_suggestion(client: TestClient, db: Session):
    promo = _promo(db)
    _winner(db, "Jane Doe", "4155550001", called_from="4155559999")
    _winner(db, "Mary Smith", "4155550002", called_from="4155559999")
    response = client.post(
        "/api/pass-giveaway/admin/callers/dismissals",
        json={"phones": ["4155550001", "4155550002"]},
        headers=promo,
    )
    assert response.status_code == 200, response.text
    assert client.get(SUGGESTIONS, headers=promo).json() == []
    [resolved] = client.get(SUGGESTIONS, params={"resolved": True}, headers=promo).json()
    assert resolved["status"] == "dismissed"


def test_a_common_name_hides_only_name_suggestions(client: TestClient, db: Session):
    promo = _promo(db)
    _winner(db, "John Smith", "4155550001")
    _winner(db, "John Smith", "4155550002")
    _winner(db, "Jon Smith", "4155550003", called_from="4155559999")
    _winner(db, "Jane Doe", "4155550004", called_from="4155559999")
    response = client.post(
        "/api/pass-giveaway/admin/callers/common-names",
        json={"name": "John Smith"},
        headers=promo,
    )
    assert response.status_code == 200, response.text
    groups = client.get(SUGGESTIONS, headers=promo).json()
    assert [g["reasons"] for g in groups] == [["same_caller_id"]]
    assert [p["phone"] for p in groups[0]["phones"]] == ["4155550003", "4155550004"]


# ---------------------------------------------------------------------------
# Trying caller ID on staging: a site admin impersonating the DJ studio
# network can use its routes (with the studio agent's simulated lines), but
# what they do there is never logged as studio calls or status.


def _impersonating_studio(db: Session, monkeypatch, environment="staging") -> dict:
    from app import config
    from app.models.impersonation_session import ImpersonationSession

    monkeypatch.setattr(config.settings, "environment", environment)
    staff = Staff(email="head@test.com", name="Dee Head", phone="5105550000")
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    db.add(ImpersonationSession(real_email=staff.email, impersonate_dj_network=True))
    db.commit()
    return {"X-Forwarded-User": staff.email, "X-Forwarded-For": "203.0.113.5"}


def test_impersonating_the_studio_on_staging_uses_caller_id_routes(
    client: TestClient, db: Session, monkeypatch, on_air
):
    on_air(persona_id=7, name="DJ Foo")
    headers = _impersonating_studio(db, monkeypatch)
    _staff(db, "Alex Kim", "4155555555")
    assert client.get(LOOKUP, params={"phone": "4155555555"}, headers=headers).json() == {
        "staff": [{"name": "Alex Kim", "dj_names": []}]
    }
    added = client.post(
        "/api/dj/prohibited-callers",
        json={"number": "5105551234", "note": "Testing"},
        headers=headers,
    )
    assert added.status_code == 201
    assert client.get("/api/dj/prohibited-callers", headers=headers).status_code == 200

    # Never counted as the studio's calls or status
    client.post(
        "/api/pass-giveaway/analytics/studio-calls",
        json={
            "call_id": "call-9001",
            "started_at": "2026-12-07T20:15:00Z",
            "number_status": "none",
        },
        headers=headers,
    )
    client.post("/api/dj/caller-id-status", json={"state": "ok"}, headers=headers)
    from app.models.analytics_event import AnalyticsEvent
    from app.models.studio_agent_status import StudioAgentStatus

    assert db.query(AnalyticsEvent).filter(AnalyticsEvent.ref == "call-9001").count() == 0
    assert db.get(StudioAgentStatus, 1) is None


def test_impersonating_the_studio_counts_only_on_staging(
    client: TestClient, db: Session, monkeypatch
):
    headers = _impersonating_studio(db, monkeypatch, environment="production")
    assert (
        client.get(LOOKUP, params={"phone": "4155555555"}, headers=headers).status_code
        == 401
    )
