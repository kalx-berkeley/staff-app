"""Tests for a promoter's new show defaults and win frequency limit."""

from datetime import date, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.on_air_winner import OnAirWinner
from app.models.pass_model import Pass
from app.models.promoter import Promoter
from app.models.show import Show
from app.models.staff import Staff
from app.models.staff_department import StaffDepartment
from app.models.staff_status import StaffStatus
from app.models.venue import Venue
from app.pass_giveaway.services.linked_callers import (
    _all_wins,
    bypasses_win_limit,
    venue_win_limits,
)

DJ_STUDIO = {"X-Forwarded-For": "192.168.1.100"}  # in the default dj_studio_network

DEFAULTS = {
    "win_frequency_days": 60,
    "default_num_pass_pairs": 3,
    "default_staff_pass_adjustment": -1,
    "default_on_air_description": "On-air text",
    "default_caller_special_instructions": "Caller text",
    "default_staff_instructions": "Staff text",
    "default_lottery_enabled": True,
    "default_lottery_window_hours": 12,
    "default_dj_preassign_prohibition_days": 2,
    "default_close_hours_before_show": 48,
}


@pytest.fixture
def promo(db: Session) -> dict:
    staff = Staff(email="promo@defaults.test", name="Promo", phone="555-0100")
    db.add(staff)
    db.flush()
    db.add(StaffDepartment(staff_id=staff.id, department="Promotions"))
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    db.commit()
    return {"X-Forwarded-User": staff.email}


def _venue(db: Session, name: str, days=None, parent: Venue | None = None) -> Venue:
    venue = Venue(
        name=name,
        address=f"1 {name} St",
        win_frequency_days=days,
        parent_venue_id=parent.id if parent else None,
    )
    db.add(venue)
    db.commit()
    db.refresh(venue)
    return venue


def _promoter(db: Session, days=None) -> Promoter:
    promoter = Promoter(name="Big Promoter", win_frequency_days=days)
    db.add(promoter)
    db.commit()
    db.refresh(promoter)
    return promoter


def _show(
    db: Session, venue: Venue, show_date: date, promoter: Promoter | None = None
) -> Show:
    show = Show(
        event_name="Show",
        venue_id=venue.id,
        promoter_id=promoter.id if promoter else None,
        show_date=show_date,
        show_time=time(20, 0),
        age_restriction="all_ages",
        wheelchair_accessible="yes",
        num_pass_pairs=1,
        status="published",
    )
    db.add(show)
    db.commit()
    db.refresh(show)
    return show


def _win(db: Session, show: Show, phone: str = "5105550100") -> None:
    p = Pass(show_id=show.id, pass_type="pair", status="given_away")
    db.add(p)
    db.flush()
    db.add(
        OnAirWinner(
            pass_id=p.id,
            venue_id=show.venue_id,
            show_id=show.id,
            recipient_name="Jane Doe",
            recipient_phone=phone,
        )
    )
    db.commit()


def _check(client: TestClient, show: Show) -> dict:
    return client.get(
        f"/api/venues/{show.venue_id}/check-winner",
        params={"phone": "510-555-0100", "show_id": show.id},
        headers=DJ_STUDIO,
    ).json()


# ---------------------------------------------------------------------------
# Saving


def test_create_promoter_with_defaults(client: TestClient, promo):
    response = client.post("/api/promoters", json={"name": "P", **DEFAULTS}, headers=promo)
    assert response.status_code == 201, response.text
    data = response.json()
    assert {k: data[k] for k in DEFAULTS} == DEFAULTS


def test_new_promoter_has_no_defaults(client: TestClient, promo):
    data = client.post("/api/promoters", json={"name": "P"}, headers=promo).json()
    assert all(data[k] is None for k in DEFAULTS)


def test_update_sets_and_clears_defaults(client: TestClient, promo):
    created = client.post("/api/promoters", json={"name": "P", **DEFAULTS}, headers=promo)
    pid = created.json()["id"]

    # Leaving a field out keeps it
    kept = client.put(f"/api/promoters/{pid}", json={"name": "P2"}, headers=promo).json()
    assert {k: kept[k] for k in DEFAULTS} == DEFAULTS

    cleared = client.put(
        f"/api/promoters/{pid}", json={k: None for k in DEFAULTS}, headers=promo
    ).json()
    assert all(cleared[k] is None for k in DEFAULTS)


def test_lottery_off_is_kept_apart_from_no_default(client: TestClient, promo):
    data = client.post(
        "/api/promoters",
        json={"name": "P", "default_lottery_enabled": False},
        headers=promo,
    ).json()
    assert data["default_lottery_enabled"] is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("win_frequency_days", 0),
        ("default_num_pass_pairs", 6),
        ("default_num_pass_pairs", 0),
        ("default_staff_pass_adjustment", 11),
        ("default_staff_pass_adjustment", -6),
        ("default_lottery_window_hours", 169),
        ("default_dj_preassign_prohibition_days", 0),
        ("default_close_hours_before_show", 0),
    ],
)
def test_out_of_range_defaults_are_rejected(client: TestClient, promo, field, value):
    response = client.post(
        "/api/promoters", json={"name": "P", field: value}, headers=promo
    )
    assert response.status_code == 422


def test_venue_response_includes_its_promoters_defaults(client: TestClient, db, promo):
    promoter = _promoter(db)
    promoter.default_num_pass_pairs = 4
    venue = _venue(db, "Fox")
    venue.promoter_id = promoter.id
    db.commit()
    data = client.get(f"/api/venues/{venue.id}", headers=promo).json()
    assert data["promoter"]["default_num_pass_pairs"] == 4


# ---------------------------------------------------------------------------
# The win frequency limit


def test_promoter_limit_replaces_a_shorter_venue_limit(client: TestClient, db):
    venue = _venue(db, "Fox", days=30)
    promoter = _promoter(db, days=60)
    _win(db, _show(db, venue, date(2026, 6, 1)))
    data = _check(client, _show(db, venue, date(2026, 7, 15), promoter))
    assert data["eligible"] is False
    assert data["required_days"] == 60


def test_promoter_limit_replaces_a_longer_venue_limit(client: TestClient, db):
    venue = _venue(db, "Fox", days=60)
    promoter = _promoter(db, days=10)
    _win(db, _show(db, venue, date(2026, 6, 1)))
    assert _check(client, _show(db, venue, date(2026, 6, 20), promoter))["eligible"] is True


def test_promoter_limit_applies_at_a_venue_without_one(client: TestClient, db):
    venue = _venue(db, "Fox")
    promoter = _promoter(db, days=30)
    _win(db, _show(db, venue, date(2026, 6, 1)))
    assert (
        _check(client, _show(db, venue, date(2026, 6, 20), promoter))["eligible"] is False
    )


def test_promoter_without_limit_uses_the_venues(client: TestClient, db):
    venue = _venue(db, "Fox", days=30)
    promoter = _promoter(db)
    _win(db, _show(db, venue, date(2026, 6, 1)))
    data = _check(client, _show(db, venue, date(2026, 6, 20), promoter))
    assert data["eligible"] is False
    assert data["required_days"] == 30


def test_promoter_limit_counts_sister_venues_only(client: TestClient, db):
    elmwood = _venue(db, "Elmwood", days=30)
    cerrito = _venue(db, "Cerrito", parent=elmwood)
    other = _venue(db, "Ivy Room")
    promoter = _promoter(db, days=60)
    _win(db, _show(db, other, date(2026, 6, 1), promoter))
    assert (
        _check(client, _show(db, cerrito, date(2026, 6, 20), promoter))["eligible"] is True
    )

    _win(db, _show(db, elmwood, date(2026, 6, 2)))
    data = _check(client, _show(db, cerrito, date(2026, 7, 20), promoter))
    assert data["eligible"] is False
    assert data["required_days"] == 60


def test_show_payload_has_the_promoters_limit(client: TestClient, db):
    elmwood = _venue(db, "Elmwood", days=30)
    _venue(db, "Cerrito", parent=elmwood)
    promoter = _promoter(db, days=60)
    show = _show(db, elmwood, date(2026, 6, 10), promoter)
    venue = client.get(f"/api/shows/{show.id}", headers=DJ_STUDIO).json()["venue"]
    assert venue["win_frequency_days"] == 60
    assert venue["win_frequency_shared_with"] == ["Cerrito"]


def test_linked_callers_flag_uses_the_later_shows_promoter_limit(db):
    venue = _venue(db, "Fox", days=10)
    promoter = _promoter(db, days=60)
    _win(db, _show(db, venue, date(2026, 6, 1)), phone="5105550100")
    _win(db, _show(db, venue, date(2026, 6, 30), promoter), phone="5105550199")

    wins = _all_wins(db)
    assert bypasses_win_limit(wins, venue_win_limits(db)) is True
    promoter.win_frequency_days = None
    db.commit()
    assert bypasses_win_limit(wins, venue_win_limits(db)) is False
