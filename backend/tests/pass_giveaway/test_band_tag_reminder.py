"""Tests for the expects_band_tags setting behind the band tag reminder.

The reminder itself is client-side; the backend stores the venue and promoter
setting and resolves it onto the show from show.promoted_by.
"""

from datetime import date, time, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.promoter import Promoter
from app.models.show import Show
from app.models.staff import Staff
from app.models.staff_department import StaffDepartment
from app.models.staff_status import StaffStatus
from app.models.venue import Venue


@pytest.fixture
def promo(db: Session) -> Staff:
    staff = Staff(email="pat@bands.test", name="Pat", phone="555-0100")
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    db.add(StaffDepartment(staff_id=staff.id, department="Promotions"))
    db.commit()
    return staff


def _h(staff: Staff) -> dict:
    return {"X-Forwarded-User": staff.email}


def _show(db: Session, venue: Venue, **kwargs) -> Show:
    s = Show(
        event_name="Band Show",
        venue_id=venue.id,
        show_date=date.today() + timedelta(days=30),
        show_time=time(20, 0),
        age_restriction="all_ages",
        wheelchair_accessible="yes",
        num_pass_pairs=1,
        status="draft",
        **kwargs,
    )
    db.add(s)
    db.commit()
    return s


def _expects(client, promo: Staff, show: Show) -> bool:
    response = client.get(f"/api/shows/{show.id}", headers=_h(promo))
    assert response.status_code == 200, response.text
    return response.json()["expects_band_tags"]


class TestSetting:
    def test_defaults_to_on(self, client, promo):
        venue = client.post(
            "/api/venues", headers=_h(promo), json={"name": "V", "address": "A"}
        )
        promoter = client.post("/api/promoters", headers=_h(promo), json={"name": "P"})

        assert venue.json()["expects_band_tags"] is True
        assert promoter.json()["expects_band_tags"] is True

    @pytest.mark.parametrize(
        "path,payload",
        [("/api/venues", {"name": "V", "address": "A"}), ("/api/promoters", {"name": "P"})],
    )
    def test_round_trips(self, client, promo, path, payload):
        created = client.post(
            path, headers=_h(promo), json={**payload, "expects_band_tags": False}
        )
        assert created.status_code in (200, 201), created.text
        assert created.json()["expects_band_tags"] is False

        updated = client.put(
            f"{path}/{created.json()['id']}",
            headers=_h(promo),
            json={"expects_band_tags": True},
        )
        assert updated.json()["expects_band_tags"] is True

    def test_update_without_the_field_keeps_it(self, client, promo):
        created = client.post(
            "/api/venues",
            headers=_h(promo),
            json={"name": "V", "address": "A", "expects_band_tags": False},
        )

        updated = client.put(
            f"/api/venues/{created.json()['id']}",
            headers=_h(promo),
            json={"address": "B"},
        )

        assert updated.json()["expects_band_tags"] is False


class TestPromotedBy:
    def test_show_uses_the_venue_without_a_promoter(self, client, db, promo):
        venue = Venue(name="Quiet Venue", address="1 St", expects_band_tags=False)
        db.add(venue)
        db.commit()

        show = _show(db, venue)

        assert _expects(client, promo, show) is False
        body = client.get(f"/api/shows/{show.id}", headers=_h(promo)).json()
        assert body["promoter_name"] is None

    def test_show_promoter_wins_over_the_venue(self, client, db, promo):
        venue = Venue(name="Quiet Venue", address="1 St", expects_band_tags=False)
        promoter = Promoter(name="Band Promoter", expects_band_tags=True)
        db.add_all([venue, promoter])
        db.commit()

        show = _show(db, venue, promoter_id=promoter.id)

        assert _expects(client, promo, show) is True
        body = client.get(f"/api/shows/{show.id}", headers=_h(promo)).json()
        assert body["promoter_name"] == "Band Promoter"

    def test_venue_default_promoter_plays_no_part(self, client, db, promo):
        promoter = Promoter(name="Quiet Promoter", expects_band_tags=False)
        db.add(promoter)
        db.flush()
        venue = Venue(name="Band Venue", address="1 St", promoter_id=promoter.id)
        db.add(venue)
        db.commit()

        assert _expects(client, promo, _show(db, venue)) is True

    def test_child_venue_does_not_inherit(self, client, db, promo):
        parent = Venue(name="Parent", address="1 St", expects_band_tags=False)
        db.add(parent)
        db.flush()
        child = Venue(name="Child", address="2 St", parent_venue_id=parent.id)
        db.add(child)
        db.commit()

        assert _expects(client, promo, _show(db, child)) is True
