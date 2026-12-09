"""Tests for restricted venue and promoter contacts.

A site admin can restrict a venue's or promoter's contacts so that only site
admins and that venue's or promoter's own reps can see or change them (and its
reps list). See docs/pass-giveaway/specs/restricted-contacts/plan.md.
"""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.models.audit_log import AuditLog
from app.models.impersonation_session import ImpersonationSession
from app.models.promoter import Promoter
from app.models.promoter_contact import PromoterContact
from app.models.promoter_owner import PromoterOwner
from app.models.show import Show
from app.models.staff import Staff
from app.models.staff_department import StaffDepartment
from app.models.staff_status import StaffStatus
from app.models.venue import Venue
from app.models.venue_contact import VenueContact
from app.models.venue_owner import VenueOwner

REP = "rep@example.com"
OTHER = "other@example.com"
ADMIN = "admin@example.com"
PROMOTER_REP = "promoter-rep@example.com"


def _staff(
    db: Session, email: str, lifecycle="Staffer", statuses=(), department="Promotions"
) -> Staff:
    staff = Staff(
        email=email, name=email.split("@")[0], phone="5550000000", lifecycle=lifecycle
    )
    db.add(staff)
    db.flush()
    if department:
        db.add(StaffDepartment(staff_id=staff.id, department=department))
    for s in statuses:
        db.add(StaffStatus(staff_id=staff.id, status=s))
    db.flush()
    return staff


def _as(email: str) -> dict:
    return {"X-Forwarded-User": email}


@pytest.fixture
def people(db: Session) -> dict:
    return {
        "rep": _staff(db, REP),
        "other": _staff(db, OTHER),
        # Paid Staff makes a site admin; not in Promotions, but Paid Staff
        # also have the promotions role
        "admin": _staff(db, ADMIN, statuses=("Paid Staff",), department=None),
        "promoter_rep": _staff(db, PROMOTER_REP),
    }


@pytest.fixture
def promoter(db: Session, people) -> Promoter:
    promoter = Promoter(name="Big Promoter")
    db.add(promoter)
    db.flush()
    db.add(PromoterOwner(promoter_id=promoter.id, staff_id=people["promoter_rep"].id))
    db.add(PromoterContact(promoter_id=promoter.id, name="Pat Promoter", email="pat@p.com"))
    db.commit()
    return promoter


@pytest.fixture
def venue(db: Session, people, promoter) -> Venue:
    venue = Venue(name="The Hall", address="1 Main St", promoter_id=promoter.id)
    db.add(venue)
    db.flush()
    db.add(VenueOwner(venue_id=venue.id, staff_id=people["rep"].id))
    db.add(
        VenueContact(
            venue_id=venue.id, name="Vic Venue", email="vic@v.com", phone="5551112222"
        )
    )
    db.commit()
    return venue


def _restrict(db: Session, *entities) -> None:
    for e in entities:
        e.contacts_restricted = True
    db.commit()


def _show(db: Session, venue: Venue) -> Show:
    show = Show(
        event_name="Band",
        venue_id=venue.id,
        show_date=date.today() + timedelta(days=30),
        age_restriction="all_ages",
        wheelchair_accessible="yes",
        num_pass_pairs=1,
        status="closed",
    )
    db.add(show)
    db.commit()
    return show


def _venue_put(venue: Venue, **changes) -> dict:
    """The body the venue form sends: everything, unchanged unless given."""
    body = {
        "name": venue.name,
        "address": venue.address,
        "owner_emails": [REP],
        "contacts": [{"name": "Vic Venue", "email": "vic@v.com", "phone": "5551112222"}],
        "contacts_restricted": venue.contacts_restricted,
    }
    body.update(changes)
    return body


class TestUnrestricted:
    def test_everyone_sees_contacts(self, client: TestClient, venue):
        data = client.get(f"/api/venues/{venue.id}", headers=_as(OTHER)).json()
        assert data["contacts_restricted"] is False
        assert data["contacts_hidden"] is False
        assert [c["name"] for c in data["contacts"]] == ["Vic Venue"]

    def test_anyone_in_promotions_can_change_reps(self, client: TestClient, venue):
        res = client.put(
            f"/api/venues/{venue.id}",
            json=_venue_put(venue, owner_emails=[REP, OTHER]),
            headers=_as(OTHER),
        )
        assert res.status_code == 200
        assert sorted(res.json()["owner_emails"]) == [OTHER, REP]


class TestVisibility:
    @pytest.mark.parametrize("email", [REP, ADMIN])
    def test_reps_and_site_admins_see_venue_contacts(self, client, db, venue, email):
        _restrict(db, venue)
        data = client.get(f"/api/venues/{venue.id}", headers=_as(email)).json()
        assert data["contacts_restricted"] is True
        assert data["contacts_hidden"] is False
        assert [c["name"] for c in data["contacts"]] == ["Vic Venue"]

    @pytest.mark.parametrize("email", [OTHER, PROMOTER_REP])
    def test_others_dont(self, client, db, venue, email):
        """Including the reps of the venue's promoter."""
        _restrict(db, venue)
        for path in (f"/api/venues/{venue.id}", "/api/venues"):
            data = client.get(path, headers=_as(email)).json()
            data = data if isinstance(data, dict) else data[0]
            assert data["contacts"] == []
            assert data["contacts_hidden"] is True
            # The reps stay visible, so the page can say whom to ask
            assert data["owner_emails"] == [REP]

    def test_promotions_admins_dont(self, client, db, venue):
        _restrict(db, venue)
        # Promotions department members are promotions admins
        data = client.get(f"/api/venues/{venue.id}", headers=_as(OTHER)).json()
        assert data["contacts_hidden"] is True

    def test_restricted_with_no_reps(self, client, db, venue):
        _restrict(db, venue)
        db.query(VenueOwner).delete()
        db.commit()
        assert client.get(f"/api/venues/{venue.id}", headers=_as(REP)).json()[
            "contacts_hidden"
        ]
        assert not client.get(f"/api/venues/{venue.id}", headers=_as(ADMIN)).json()[
            "contacts_hidden"
        ]

    def test_promoter_contacts(self, client, db, promoter):
        _restrict(db, promoter)
        hidden = client.get(f"/api/promoters/{promoter.id}", headers=_as(REP)).json()
        assert hidden["contacts"] == [] and hidden["contacts_hidden"] is True
        shown = client.get(
            f"/api/promoters/{promoter.id}", headers=_as(PROMOTER_REP)
        ).json()
        assert [c["name"] for c in shown["contacts"]] == ["Pat Promoter"]

    def test_promoter_nested_in_venue(self, client, db, venue, promoter):
        """The venue's own contacts and its promoter's are independent."""
        _restrict(db, promoter)
        data = client.get(f"/api/venues/{venue.id}", headers=_as(REP)).json()
        assert [c["name"] for c in data["contacts"]] == ["Vic Venue"]
        assert data["promoter"]["contacts"] == []
        assert data["promoter"]["contacts_hidden"] is True

    def test_venue_restriction_doesnt_restrict_its_promoter(
        self, client, db, venue, promoter
    ):
        _restrict(db, venue)
        data = client.get(f"/api/promoters/{promoter.id}", headers=_as(OTHER)).json()
        assert [c["name"] for c in data["contacts"]] == ["Pat Promoter"]

    def test_show_responses(self, client, db, venue):
        _restrict(db, venue)
        show = _show(db, venue)
        hidden = client.get(f"/api/shows/{show.id}", headers=_as(OTHER)).json()["venue"]
        assert hidden["contacts"] == [] and hidden["contacts_hidden"] is True
        shown = client.get(f"/api/shows/{show.id}", headers=_as(REP)).json()["venue"]
        assert [c["name"] for c in shown["contacts"]] == ["Vic Venue"]

    def test_staff_who_arent_in_promotions(self, client, db, venue):
        _restrict(db, venue)
        _staff(db, "staff@example.com", department="Music")
        db.commit()
        show = _show(db, venue)
        res = client.get(f"/api/shows/{show.id}", headers=_as("staff@example.com"))
        assert res.status_code == 200
        assert res.json()["venue"]["contacts"] == []


class TestChangingTheRestriction:
    def test_site_admin_can_restrict_and_unrestrict(self, client, db, venue):
        res = client.put(
            f"/api/venues/{venue.id}",
            json=_venue_put(venue, contacts_restricted=True),
            headers=_as(ADMIN),
        )
        assert res.status_code == 200 and res.json()["contacts_restricted"] is True
        res = client.put(
            f"/api/venues/{venue.id}",
            json=_venue_put(venue, contacts_restricted=False),
            headers=_as(ADMIN),
        )
        assert res.status_code == 200 and res.json()["contacts_restricted"] is False

    @pytest.mark.parametrize("restricted_now", [False, True])
    def test_reps_cant(self, client, db, venue, restricted_now):
        if restricted_now:
            _restrict(db, venue)
        res = client.put(
            f"/api/venues/{venue.id}",
            json=_venue_put(venue, contacts_restricted=not restricted_now),
            headers=_as(REP),
        )
        assert res.status_code == 403
        assert "General Manager" in res.json()["detail"]
        db.refresh(venue)
        assert venue.contacts_restricted is restricted_now

    def test_unchanged_value_is_fine(self, client, db, venue):
        _restrict(db, venue)
        res = client.put(
            f"/api/venues/{venue.id}",
            json=_venue_put(venue, name="The Big Hall"),
            headers=_as(REP),
        )
        assert res.status_code == 200
        assert res.json()["name"] == "The Big Hall"

    def test_create(self, client, db, people):
        body = {"name": "New Place", "address": "2 Main St", "contacts_restricted": True}
        assert client.post("/api/venues", json=body, headers=_as(REP)).status_code == 403
        res = client.post("/api/venues", json=body, headers=_as(ADMIN))
        assert res.status_code == 201 and res.json()["contacts_restricted"] is True
        body["contacts_restricted"] = False
        body["name"] = "Another Place"
        assert client.post("/api/venues", json=body, headers=_as(REP)).status_code == 201

    def test_promoter(self, client, db, promoter):
        body = {"name": promoter.name, "contacts_restricted": True}
        url = f"/api/promoters/{promoter.id}"
        assert client.put(url, json=body, headers=_as(PROMOTER_REP)).status_code == 403
        assert client.put(url, json=body, headers=_as(ADMIN)).status_code == 200
        db.refresh(promoter)
        assert promoter.contacts_restricted is True
        create = {"name": "New Promoter", "contacts_restricted": True}
        assert (
            client.post("/api/promoters", json=create, headers=_as(REP)).status_code == 403
        )

    def test_audit_log(self, client, db, venue, promoter):
        client.put(
            f"/api/venues/{venue.id}",
            json=_venue_put(venue, contacts_restricted=True),
            headers=_as(ADMIN),
        )
        client.put(
            f"/api/promoters/{promoter.id}",
            json={"name": promoter.name, "contacts_restricted": True},
            headers=_as(ADMIN),
        )
        for event_type in ("venue_updated", "promoter_updated"):
            entry = db.query(AuditLog).filter(AuditLog.event_type == event_type).one()
            assert entry.details["changed_fields"]["contacts_restricted"] == {
                "before": False,
                "after": True,
            }


class TestEditingWhenRestricted:
    def test_hidden_contacts_are_kept(self, client, db, venue):
        """The form of someone who can't see them sends no contacts (or any)."""
        _restrict(db, venue)
        for contacts in ([], [{"name": "Mallory"}]):
            res = client.put(
                f"/api/venues/{venue.id}",
                json=_venue_put(venue, contacts=contacts, address="3 Main St"),
                headers=_as(OTHER),
            )
            assert res.status_code == 200
            assert res.json()["address"] == "3 Main St"
        db.refresh(venue)
        assert [c.name for c in venue.contacts] == ["Vic Venue"]

    def test_reps_can_change_contacts(self, client, db, venue):
        _restrict(db, venue)
        res = client.put(
            f"/api/venues/{venue.id}",
            json=_venue_put(venue, contacts=[{"name": "New Person"}]),
            headers=_as(REP),
        )
        assert res.status_code == 200
        assert [c["name"] for c in res.json()["contacts"]] == ["New Person"]

    def test_others_cant_add_themselves_as_reps(self, client, db, venue):
        _restrict(db, venue)
        res = client.put(
            f"/api/venues/{venue.id}",
            json=_venue_put(venue, owner_emails=[REP, OTHER]),
            headers=_as(OTHER),
        )
        assert res.status_code == 403
        db.refresh(venue)
        assert [o.promotions_staff_email for o in venue.owners] == [REP]

    @pytest.mark.parametrize("email", [REP, ADMIN])
    def test_reps_and_site_admins_can_change_reps(self, client, db, venue, email):
        _restrict(db, venue)
        res = client.put(
            f"/api/venues/{venue.id}",
            json=_venue_put(venue, owner_emails=[OTHER]),
            headers=_as(email),
        )
        assert res.status_code == 200
        assert res.json()["owner_emails"] == [OTHER]

    def test_promoter_reps(self, client, db, promoter):
        _restrict(db, promoter)
        url = f"/api/promoters/{promoter.id}"
        body = {"name": promoter.name, "owner_emails": [PROMOTER_REP, OTHER]}
        assert client.put(url, json=body, headers=_as(OTHER)).status_code == 403
        same = {"name": "Renamed", "owner_emails": [PROMOTER_REP], "contacts": []}
        res = client.put(url, json=same, headers=_as(OTHER))
        assert res.status_code == 200
        db.refresh(promoter)
        assert [c.name for c in promoter.contacts] == ["Pat Promoter"]


class TestImpersonation:
    """Every check uses the impersonated user (staging only)."""

    @pytest.fixture(autouse=True)
    def staging(self, monkeypatch):
        monkeypatch.setattr(settings, "environment", "staging")

    def _impersonate(self, db: Session, email: str) -> None:
        db.add(ImpersonationSession(real_email=ADMIN, impersonated_email=email))
        db.commit()

    def test_admin_impersonating_someone_else_doesnt_see(self, client, db, venue):
        _restrict(db, venue)
        self._impersonate(db, OTHER)
        data = client.get(f"/api/venues/{venue.id}", headers=_as(ADMIN)).json()
        assert data["contacts_hidden"] is True

    def test_admin_impersonating_a_rep_sees(self, client, db, venue):
        _restrict(db, venue)
        self._impersonate(db, REP)
        data = client.get(f"/api/venues/{venue.id}", headers=_as(ADMIN)).json()
        assert [c["name"] for c in data["contacts"]] == ["Vic Venue"]

    def test_admin_impersonating_cant_restrict(self, client, db, venue):
        self._impersonate(db, REP)
        res = client.put(
            f"/api/venues/{venue.id}",
            json=_venue_put(venue, contacts_restricted=True),
            headers=_as(ADMIN),
        )
        assert res.status_code == 403

    def test_me_says_who_is_seen_as_site_admin(self, client, db, people):
        me = client.get("/api/users/me", headers=_as(ADMIN)).json()
        assert me["sees_as_site_admin"] is True
        self._impersonate(db, REP)
        me = client.get("/api/users/me", headers=_as(ADMIN)).json()
        assert me["is_site_admin"] is True
        assert me["sees_as_site_admin"] is False


class TestGuests:
    def test_guests_still_get_no_contacts(self, client, db, venue):
        show = _show(db, venue)
        _restrict(db, venue)
        res = client.get(
            f"/api/shows/{show.id}",
            headers={"X-DJ-Network": "1", "X-Forwarded-For": "192.168.1.100"},
        )
        assert res.status_code == 200
        assert res.json()["venue"]["contacts"] == []
