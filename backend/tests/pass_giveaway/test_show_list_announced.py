"""Tests for the show list's announced flag.

A show has been announced on air once a pass pair was given away for it or a DJ
recorded a try with no callers. The DJ shows page marks the shows that haven't.
"""

from datetime import time, timedelta

import pytest
from sqlalchemy.orm import Session

from app.common.services.leave_service import today_pt
from app.models.pass_model import Pass
from app.models.show import Show
from app.models.venue import Venue

DJ_STUDIO = {"X-Forwarded-For": "192.168.1.100"}  # within default dj_studio_network


@pytest.fixture
def shows(db: Session) -> list[Show]:
    """Two published shows, each with an available pass pair and staff pass."""
    venue = Venue(name="Test Venue", address="123 Test St")
    db.add(venue)
    db.flush()
    created = [
        Show(
            event_name=name,
            genre=["Rock"],
            venue_id=venue.id,
            show_date=today_pt() + timedelta(days=14),
            show_time=time(20, 0),
            age_restriction="all_ages",
            wheelchair_accessible="yes",
            num_pass_pairs=1,
            status="published",
            passes=[Pass(pass_type="pair"), Pass(pass_type="staff")],
        )
        for name in ("First Show", "Second Show")
    ]
    db.add_all(created)
    db.commit()
    return created


def _announced(client, path: str = "/api/shows") -> dict[str, bool]:
    response = client.get(path, headers=DJ_STUDIO)
    assert response.status_code == 200
    return {s["event_name"]: s["announced"] for s in response.json()}


def test_not_announced(client, shows):
    """Shows start out never announced."""
    assert _announced(client) == {"First Show": False, "Second Show": False}


@pytest.mark.parametrize("path", ["/api/shows", "/api/shows/search"])
def test_tried_counts_as_announced(client, shows, path):
    """Clicking Tried marks only that show as announced."""
    response = client.post(f"/api/shows/{shows[0].id}/attempt", json={}, headers=DJ_STUDIO)
    assert response.status_code == 200
    assert _announced(client, path) == {"First Show": True, "Second Show": False}


def test_given_away_pair_counts_as_announced(client, db, shows):
    """A pass pair given away marks the show as announced."""
    shows[0].passes[0].status = "given_away"
    db.commit()
    assert _announced(client) == {"First Show": True, "Second Show": False}


def test_claimed_staff_pass_does_not_count(client, db, shows):
    """Staff claiming passes says nothing about the show being on air."""
    shows[0].passes[1].status = "claimed"
    db.commit()
    assert _announced(client)["First Show"] is False
