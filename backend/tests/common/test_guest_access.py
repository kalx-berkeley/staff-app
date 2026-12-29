"""
Guard the routes an unauthenticated network guest can reach.

Apache lets two kinds of client reach /api/ without a Google login: DJ
studio network computers (the Radio Pass Giveaway DJ view) and station office
network computers (winner search). DJ studio computers reach /go/ that way
too. The backend is the real access boundary, so this test calls every API and
short link route as each kind of guest, and as someone signed out elsewhere,
and fails if the set of routes that answer differs from the allowlists below,
in either direction:

- A route missing from an allowlist answers a guest: an endpoint was opened to
  unauthenticated clients, perhaps by using a network-aware auth dependency.
- An allowlisted route no longer answers: the list is stale, or the DJ view or
  winner search lost access it needs.

"Answers" means any status other than 401/403. A 404 or 422 counts, since it
means the request got past the access checks. Rows with ID 1 are seeded so
handlers that look a record up before checking access give their real answer.
Change an allowlist only after deciding the guest should have that access.

The redaction tests check what guests get back from those routes: no staff,
promotions, venue or specialty-show owner contact details, no winner emails
(except to the DJ correcting their own winner), and winner phone numbers only
in the DJ view and in winner search.
"""

import re
from datetime import date, time

import httpx2
import musicbrainzngs.musicbrainz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.models.pass_model import Pass
from app.models.promoter import Promoter
from app.models.show import Show
from app.models.specialty_show import SpecialtyShow
from app.models.staff import Staff
from app.models.specialty_show_owner import SpecialtyShowOwner
from app.models.staff_department import StaffDepartment
from app.models.venue import Venue
from app.models.venue_contact import VenueContact
from app.models.venue_owner import VenueOwner
from app.pass_giveaway.schemas.pass_schema import GiveawayData
from app.pass_giveaway.services.on_air_identity import OnAirIdentity
from app.pass_giveaway.services.pass_service import PassService

# Apache sets the network header and the real client IP; the backend checks both.
DJ_GUEST = {"X-DJ-Network": "1", "X-Forwarded-For": "192.168.1.100"}
OFFICE_GUEST = {"X-Station-Office-Network": "1", "X-Forwarded-For": "192.168.2.50"}

# Someone signed out, on no trusted network. Apache passes these on too.
OUTSIDER = {"X-Forwarded-For": "203.0.113.9"}

# Routes anyone on the internet can reach.
PUBLIC_ROUTES = {
    # For an uptime monitor: only says "ok" or "failing".
    "GET /api/health",
}

# Routes both kinds of guest can reach.
SHARED_GUEST_ROUTES = PUBLIC_ROUTES | {
    # Identity: tells the SPA the caller is a network guest.
    "GET /api/users/me",
    # The deployed version: tells an open tab when to reload.
    "GET /api/version",
    # Browsing shows, venues and specialty shows. Show passes include winner
    # and staff contact details.
    "GET /api/shows",
    "GET /api/shows/search",
    "GET /api/shows/genres",
    "GET /api/shows/suggest-genre",
    "GET /api/shows/{show_id}",
    "GET /api/shows/{show_id}/passes",
    "GET /api/shows/musicbrainz/search",
    "GET /api/shows/musicbrainz/artist/{artist_id}/info",
    "GET /api/venues",
    "GET /api/venues/{venue_id}",
    "GET /api/venues/{venue_id}/logo",
    "GET /api/specialty-shows",
    "GET /api/specialty-shows/upcoming-titles",
    "GET /api/specialty-shows/{show_id}",
    "GET /api/specialty-shows/{show_id}/dj-history",
    # Winner search.
    "GET /api/passes/search-by-phone",
    "POST /api/passes/{pass_id}/release-winner",
    # KALX Staff Analytics: counts guest sessions. Records only, returns nothing.
    "POST /api/pass-giveaway/analytics/session",
}

# The DJ view, used from the air studio.
DJ_GUEST_ROUTES = SHARED_GUEST_ROUTES | {
    "GET /api/dj/on-air",
    # Caller ID: the names of the current staff a calling number belongs to.
    "GET /api/dj/caller-lookup",
    # Prohibited callers: the list the DJ pages warn from, and the studio's
    # changes to it (credited to who is on air).
    "GET /api/dj/prohibited-callers",
    "POST /api/dj/prohibited-callers",
    "POST /api/dj/prohibited-callers/{caller_id}/notes",
    "PATCH /api/dj/prohibited-callers/notes/{note_id}",
    "DELETE /api/dj/prohibited-callers/notes/{note_id}",
    "DELETE /api/dj/prohibited-callers/{caller_id}",
    # Caller ID: whether the studio agent works (records only), and the call
    # log (records only).
    "POST /api/dj/caller-id-status",
    "POST /api/pass-giveaway/analytics/studio-calls",
    "GET /api/dj/spin-matches",
    "POST /api/dj/spin-matches/{spin_id}/dismiss",
    # Station ID notifications: see and dismiss them, and vote on whether the
    # spin is the same band (credited to who is on air).
    "GET /api/dj/station-id-matches",
    "POST /api/dj/station-id-matches/dismiss",
    "POST /api/dj/station-id-matches/vote",
    "GET /api/passes/my-giveaways",
    "POST /api/passes/{pass_id}/giveaway",
    # Correcting the winner the DJ just recorded, within 4 hours.
    "GET /api/passes/{pass_id}/winner",
    "PATCH /api/passes/{pass_id}/winner",
    "DELETE /api/passes/{pass_id}/preassign",
    "POST /api/shows/{show_id}/attempt",
    "POST /api/shows/{show_id}/clothespin",
    "GET /api/venues/{venue_id}/check-winner",
    # KALX Staff Analytics: "I'm off the mic" page visits. Record only.
    "POST /api/pass-giveaway/analytics/giveaway-visits",
    "PUT /api/pass-giveaway/analytics/giveaway-visits/{visit_id}/dj",
}

# Winner search, used from station office computers.
OFFICE_GUEST_ROUTES = SHARED_GUEST_ROUTES


@pytest.fixture
def seeded(db: Session, on_air):
    """
    One of each record a route might look up by ID, all with ID 1. Pass 1 is
    pre-assigned to the persona on air, so the DJ view can unassign it.
    """
    on_air(persona_id=1, name="DJ Guest")
    staff = Staff(email="active@example.com", name="Active Person", phone="555-0100")
    db.add(staff)
    db.flush()
    staff.lifecycle = "Staffer"
    venue = Venue(name="Venue", address="1 Main St")
    promoter = Promoter(name="Promoter")
    db.add_all([venue, promoter, SpecialtyShow(name="Specialty Show")])
    db.flush()
    show = Show(
        event_name="Show",
        genre=["Rock"],
        venue_id=venue.id,
        promoter_id=promoter.id,
        show_date=date(2099, 12, 31),
        show_time=time(20, 0),
        age_restriction="all_ages",
        wheelchair_accessible="yes",
        num_pass_pairs=1,
        status="published",
    )
    db.add(show)
    db.flush()
    db.add(
        Pass(
            show_id=show.id,
            pass_type="pair",
            status="available",
            preassigned_persona_id=1,
            preassigned_date=date(2099, 12, 30),
        )
    )
    db.commit()


@pytest.fixture
def no_outbound_requests(monkeypatch):
    """Fail any call to an outside service instead of making it."""

    def refuse(self, request, *args, **kwargs):
        raise httpx2.ConnectError("outbound requests are disabled in this test")

    async def refuse_async(self, request, *args, **kwargs):
        refuse(self, request)

    def refuse_musicbrainz(*args, **kwargs):
        raise musicbrainzngs.musicbrainz.NetworkError("disabled in this test")

    # Patch the network transports, not Client.send: TestClient is an
    # httpx2.Client too, but uses its own in-process transport.
    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", refuse)
    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", refuse_async)
    monkeypatch.setattr(musicbrainzngs.musicbrainz, "_mb_request", refuse_musicbrainz)


def _guest_responses(client: TestClient, headers: dict[str, str]) -> dict:
    """Call every API and /go/ route as a guest; map "METHOD /path" to its response."""
    # A route that crashes still got past the access checks, so count a 500 as
    # an answer rather than letting the exception fail the test.
    client = TestClient(client.app, raise_server_exceptions=False)
    responses = {}
    for path, operations in app.openapi()["paths"].items():
        if not path.startswith(("/api/", "/go/")):
            continue
        concrete = re.sub(r"\{[^}]+\}", "1", path)
        for method in operations:
            route = f"{method.upper()} {path}"
            responses[route] = client.request(
                method.upper(), concrete, headers=headers, json={}
            )
    return responses


def _routes_answering(client: TestClient, headers: dict[str, str]) -> set[str]:
    return {
        route
        for route, response in _guest_responses(client, headers).items()
        if response.status_code not in (401, 403)
    }


@pytest.mark.parametrize(
    "headers, allowed",
    [
        (DJ_GUEST, DJ_GUEST_ROUTES),
        (OFFICE_GUEST, OFFICE_GUEST_ROUTES),
        (OUTSIDER, PUBLIC_ROUTES),
    ],
    ids=["dj-network", "station-office-network", "outside"],
)
def test_guests_reach_only_allowlisted_routes(
    client: TestClient, seeded, no_outbound_requests, headers, allowed
):
    answering = _routes_answering(client, headers)

    assert sorted(answering - allowed) == [], "routes newly open to guests"
    assert sorted(allowed - answering) == [], "allowlisted routes guests can't reach"


def test_directory_is_never_allowlisted_for_guests():
    # test_guests_reach_only_allowlisted_routes fails if a guest reaches any
    # route that isn't allowlisted, so keeping the directory out of the
    # allowlists keeps it closed to guests.
    allowlisted = DJ_GUEST_ROUTES | OFFICE_GUEST_ROUTES

    assert not {r for r in allowlisted if " /api/directory" in r}


# Staff instructions seeded by the contact_details fixture: written for staff
# only, so no guest may receive them.
SHOW_STAFF_INSTRUCTIONS = "Show staff instructions for staff only"
VENUE_STAFF_INSTRUCTIONS = "Venue default staff instructions for staff only"

# Contact details seeded by the contact_details fixture.
STAFF_CONTACTS = [
    "claimer@example.com",
    "5105550111",
    "owner@example.com",
    "5105550133",
    "venue.contact@example.com",
    "5105550144",
    SHOW_STAFF_INSTRUCTIONS,
    VENUE_STAFF_INSTRUCTIONS,
]
WINNER_EMAIL = "winner@example.com"
WINNER_PHONE = "5105550122"
WINNER_SEARCH_ROUTES = {
    "GET /api/passes/search-by-phone",
    "POST /api/passes/{pass_id}/release-winner",
}


@pytest.fixture
def contact_details(db: Session, seeded):
    """Contact details guests must not see, attached to the seeded show and venue."""
    owner = Staff(
        email="owner@example.com",
        name="Venue Owner",
        phone="510-555-0133",
        lifecycle="Staffer",
    )
    claimer = Staff(
        email="claimer@example.com",
        name="Claimer",
        phone="510-555-0111",
        lifecycle="Staffer",
    )
    db.add_all([owner, claimer])
    db.flush()
    db.add_all([
        StaffDepartment(staff_id=owner.id, department="Promotions"),
        VenueOwner(venue_id=1, staff_id=owner.id),
        SpecialtyShowOwner(specialty_show_id=1, staff_id=owner.id),
        VenueContact(
            venue_id=1,
            name="Box Office",
            email="venue.contact@example.com",
            phone="510-555-0144",
        ),
        Pass(show_id=1, pass_type="staff", status="claimed", staff_id=claimer.id),
    ])
    db.get(Show, 1).staff_instructions = SHOW_STAFF_INSTRUCTIONS
    db.get(Venue, 1).default_staff_instructions = VENUE_STAFF_INSTRUCTIONS
    db.commit()
    PassService.give_away_pass_pair(
        db,
        1,
        GiveawayData(
            recipient_name="Winner",
            recipient_phone="510-555-0122",
            recipient_email=WINNER_EMAIL,
        ),
        OnAirIdentity(
            kind="persona", name="DJ Guest", persona_id=1, persona_name="DJ Guest"
        ),
    )


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _shows_contact(response, contact: str) -> bool:
    return contact in response.text or (
        contact.isdigit() and contact in _digits(response.text)
    )


# Where each kind of guest may see winner phone numbers: anywhere in the DJ
# view, and only in winner search from station office computers.
@pytest.mark.parametrize(
    "headers, winner_phone_routes",
    [(DJ_GUEST, None), (OFFICE_GUEST, WINNER_SEARCH_ROUTES)],
    ids=["dj", "office"],
)
def test_guests_never_see_hidden_contact_details(
    client: TestClient, contact_details, no_outbound_requests, headers, winner_phone_routes
):
    leaks = []
    for route, response in _guest_responses(client, headers).items():
        hidden = list(STAFF_CONTACTS)
        # The DJ on air correcting their own winner sees the winner's email
        if not (headers is DJ_GUEST and route == "GET /api/passes/{pass_id}/winner"):
            hidden.append(WINNER_EMAIL)
        if winner_phone_routes is not None and route not in winner_phone_routes:
            hidden.append(WINNER_PHONE)
        leaks += [
            f"{route}: {contact}" for contact in hidden if _shows_contact(response, contact)
        ]

    assert leaks == []


def test_office_guests_see_winner_phones_in_winner_search(
    client: TestClient, contact_details, no_outbound_requests
):
    found = client.get(
        "/api/passes/search-by-phone",
        params={"phone": "510-555-0122"},
        headers=OFFICE_GUEST,
    )

    assert found.json()[0]["recipient_phone"] is not None


def test_dj_guests_see_winner_phones_for_the_dj_view(
    client: TestClient, contact_details, no_outbound_requests
):
    passes = client.get("/api/shows/1/passes", headers=DJ_GUEST).json()

    winner = next(p for p in passes if p["recipient_name"] == "Winner")
    assert _digits(winner["recipient_phone"]) == WINNER_PHONE


def test_signed_in_users_still_see_contact_details(
    client: TestClient, contact_details, no_outbound_requests
):
    response = client.get(
        "/api/shows/1/passes", headers={"X-Forwarded-User": "owner@example.com"}
    )

    assert "claimer@example.com" in response.text
    assert WINNER_EMAIL in response.text


def test_signed_in_users_still_see_staff_instructions(
    client: TestClient, contact_details, no_outbound_requests
):
    show = client.get(
        "/api/shows/1", headers={"X-Forwarded-User": "claimer@example.com"}
    ).json()

    venue = client.get(
        "/api/venues/1", headers={"X-Forwarded-User": "owner@example.com"}
    ).json()

    assert show["staff_instructions"] == SHOW_STAFF_INSTRUCTIONS
    assert venue["default_staff_instructions"] == VENUE_STAFF_INSTRUCTIONS


def test_dj_guests_see_the_winner_email_only_when_correcting_their_winner(
    client: TestClient, contact_details, no_outbound_requests
):
    editing = client.get("/api/passes/1/winner", headers=DJ_GUEST)
    passes = client.get("/api/shows/1/passes", headers=DJ_GUEST).json()

    assert editing.json()["recipient_email"] == WINNER_EMAIL
    winner = next(p for p in passes if p["recipient_name"] == "Winner")
    assert winner["recipient_email"] is None


def test_office_guests_cannot_get_a_winner_to_correct(
    client: TestClient, contact_details, no_outbound_requests
):
    response = client.get("/api/passes/1/winner", headers=OFFICE_GUEST)

    assert response.status_code == 401
