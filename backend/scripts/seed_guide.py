"""
Seed an empty database with the KALX Staff Guide's recording data.

Everything here is invented (the staff, their emails and phone numbers, and
the bands) except the venues, which are real Bay Area venues, so pages look
familiar without showing real people or real shows.

Dates are relative to the guide's "today" (``GUIDE_NOW`` below), which
``run_guide_backend.py`` freezes the clock at, so every recording shows the
same dates. ``run_guide_backend.py`` runs this on a fresh database before it
starts the backend; guide/README.md says how the capture scripts use
it. Add data here when a new guide page needs it.
"""

import datetime
import sys
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.short_link import ShortLink  # noqa: E402
from app.models.show import Show  # noqa: E402
from app.models.staff import Staff  # noqa: E402
from app.models.staff_department import StaffDepartment  # noqa: E402
from app.models.staff_status import StaffStatus  # noqa: E402
from app.models.venue import Venue  # noqa: E402
from app.models.venue_owner import VenueOwner  # noqa: E402
from app.pass_giveaway.services.pass_service import PassService  # noqa: E402

# The guide's "today": a Thursday, at 2:30pm Pacific (22:30 UTC). Keep it in
# step with GUIDE_NOW in guide/capture/lib/config.mjs.
GUIDE_NOW = datetime.datetime(2026, 3, 12, 22, 30, tzinfo=datetime.timezone.utc)
TODAY = datetime.date(2026, 3, 12)


@dataclass
class Person:
    """
    A staff member, as the Airtable sync would store them.

    :param email: Their Google sign-in address, which capture scripts sign in as
    :param name: Their full name
    :param departments: Their KALX departments
    :param statuses: Their Airtable statuses ("Active", "🆕", "Paid Staff", ...)
    :param dj_name: Their DJ name, for DJs
    """

    email: str
    name: str
    departments: list[str] = field(default_factory=list)
    statuses: list[str] = field(default_factory=lambda: ["Active"])
    dj_name: str | None = None


# The people capture scripts sign in as. guide/capture/lib/config.mjs names
# them by role (USERS), so keep the two in step.
PEOPLE = [
    Person("robin.alvarez@example.com", "Robin Alvarez", ["Promotions"]),
    Person("dana.whitfield@example.com", "Dana Whitfield", ["Promotions"]),
    Person("sam.okafor@example.com", "Sam Okafor", ["Music"], dj_name="DJ Sammo"),
    Person("lee.nakamura@example.com", "Lee Nakamura", ["News"], ["🆕"]),
    Person("priya.raman@example.com", "Priya Raman", ["Publicity"]),
    Person(
        "jordan.ellis@example.com", "Jordan Ellis", ["Operations"], ["Active", "Paid Staff"]
    ),
]

# (name, address, the promotions reps' emails)
VENUES = [
    ("The Freight", "2020 Addison St, Berkeley", ["robin.alvarez@example.com"]),
    ("Cornerstone", "2367 Shattuck Ave, Berkeley", ["robin.alvarez@example.com"]),
    ("The UC Theatre", "2036 University Ave, Berkeley", ["dana.whitfield@example.com"]),
    ("Fox Theater", "1807 Telegraph Ave, Oakland", ["dana.whitfield@example.com"]),
    ("Ivy Room", "860 San Pablo Ave, Albany", ["robin.alvarez@example.com"]),
    ("Bottom of the Hill", "1233 17th St, San Francisco", ["dana.whitfield@example.com"]),
]


@dataclass
class GuideShow:
    """
    A published show with passes still to give away.

    :param event_name: The show's name, with invented bands
    :param venue: The venue's name, from VENUES
    :param days_away: How many days after the guide's today the show is
    :param time: Its start time, Pacific
    :param genre: Its genres
    :param pass_pairs: How many on-air pass pairs it has
    :param age: Its age restriction
    """

    event_name: str
    venue: str
    days_away: int
    time: datetime.time
    genre: list[str]
    pass_pairs: int = 2
    age: str = "all_ages"


SHOWS = [
    GuideShow(
        "Marigold Static w/ The Low Tides",
        "Cornerstone",
        3,
        datetime.time(20),
        ["indie rock"],
    ),
    GuideShow("Juniper Wade", "The Freight", 5, datetime.time(19, 30), ["folk"]),
    GuideShow(
        "Cassette Weather", "Ivy Room", 6, datetime.time(21), ["post-punk"], age="21+"
    ),
    GuideShow(
        "Hollow Pines, Sunday Static",
        "The UC Theatre",
        9,
        datetime.time(20),
        ["shoegaze"],
        3,
    ),
    GuideShow(
        "Ruby Ansel Trio",
        "Bottom of the Hill",
        11,
        datetime.time(20, 30),
        ["jazz"],
        age="21+",
    ),
    GuideShow("Velvet Orchard", "Fox Theater", 16, datetime.time(19), ["soul", "r&b"], 3),
]

SHORT_LINKS = [
    ("schedule", "https://kalx.berkeley.edu/schedule/", "The on-air schedule"),
]


def seed(db: Session) -> None:
    """
    Add the guide's people, venues, shows and short links to an empty database.

    :param db: A session on a freshly migrated database
    :type db: Session
    :returns: None
    :rtype: None
    """
    staff_by_email: dict[str, Staff] = {}
    for index, person in enumerate(PEOPLE):
        first, _, surname = person.name.partition(" ")
        staff = Staff(
            email=person.email,
            name=person.name,
            first_name=first,
            surname=surname,
            phone=f"510-555-01{index:02d}",
            dj_name=person.dj_name,
        )
        db.add(staff)
        db.flush()
        for department in person.departments:
            db.add(StaffDepartment(staff_id=staff.id, department=department))
        for status in person.statuses:
            db.add(StaffStatus(staff_id=staff.id, status=status))
        staff_by_email[person.email] = staff

    venue_by_name: dict[str, Venue] = {}
    for name, address, reps in VENUES:
        venue = Venue(name=name, address=address)
        db.add(venue)
        db.flush()
        for email in reps:
            db.add(VenueOwner(venue_id=venue.id, staff_id=staff_by_email[email].id))
        venue_by_name[name] = venue

    for guide_show in SHOWS:
        show_date = TODAY + datetime.timedelta(days=guide_show.days_away)
        close = datetime.datetime.combine(show_date, guide_show.time) - datetime.timedelta(
            days=1
        )
        show = Show(
            event_name=guide_show.event_name,
            genre=guide_show.genre,
            venue_id=venue_by_name[guide_show.venue].id,
            show_date=show_date,
            show_time=guide_show.time,
            age_restriction=guide_show.age,
            wheelchair_accessible="yes",
            num_pass_pairs=guide_show.pass_pairs,
            status="published",
            planned_close_date=close.date(),
            planned_close_time=close.time(),
        )
        db.add(show)
        db.commit()
        PassService.create_passes_for_show(db, show.id, show.num_pass_pairs)

    for slug, target_url, note in SHORT_LINKS:
        db.add(
            ShortLink(
                slug=slug,
                target_url=target_url,
                note=note,
                created_by_email="jordan.ellis@example.com",
            )
        )
    db.commit()


if __name__ == "__main__":
    from app.database import SessionLocal

    session = SessionLocal()
    try:
        seed(session)
    finally:
        session.close()
