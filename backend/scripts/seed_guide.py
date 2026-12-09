"""
Seed an empty database with the KALX Staff Guide's recording data.

Everything here is invented (the staff, their emails and phone numbers, the
bands, the Spinitron personas and shows) except the venues, which are real Bay
Area venues, so pages look familiar without showing real people or real shows.

Dates are relative to the guide's "today" (``GUIDE_NOW`` below), which
``run_guide_backend.py`` freezes the clock at, so every recording shows the
same dates. ``run_guide_backend.py`` runs this on a fresh database before it
starts the backend; guide/README.md says how the capture scripts use it. Add
data here when a new guide page needs it.

Two steps: ``seed`` writes what the nightly syncs and Airtable would (people,
venues, Spinitron's schedule), and ``act`` does what people do on the site
(creating shows, claiming passes, giving pass pairs away) through the app's
own API, so the results follow the app's real rules.
"""

import datetime
import sys
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.analytics_event import AnalyticsEvent  # noqa: E402
from app.models.external_api_cache import ExternalApiCache  # noqa: E402
from app.models.feature_bin_release import FeatureBinRelease  # noqa: E402
from app.models.job_log import JobLog  # noqa: E402
from app.models.kalx_live_appearance import KalxLiveAppearance  # noqa: E402
from app.models.prohibited_caller import ProhibitedCaller  # noqa: E402
from app.models.studio_agent_status import StudioAgentStatus  # noqa: E402
from app.models.promoter import Promoter  # noqa: E402
from app.models.promoter_contact import PromoterContact  # noqa: E402
from app.models.promoter_owner import PromoterOwner  # noqa: E402
from app.models.short_link import ShortLink  # noqa: E402
from app.models.show import Show  # noqa: E402
from app.models.specialty_show import SpecialtyShow  # noqa: E402
from app.models.specialty_show_dj import SpecialtyShowDJ  # noqa: E402
from app.models.specialty_show_owner import SpecialtyShowOwner  # noqa: E402
from app.models.specialty_show_spinitron_show import (  # noqa: E402
    SpecialtyShowSpinitronShow,
)
from app.models.spinitron_persona import SpinitronPersona  # noqa: E402
from app.models.spinitron_show import SpinitronShow  # noqa: E402
from app.models.spinitron_spin_cache import SpinitronSpinCache  # noqa: E402
from app.models.staff import Staff  # noqa: E402
from app.models.staff_department import StaffDepartment  # noqa: E402
from app.models.staff_genre_preference import StaffGenrePreference  # noqa: E402
from app.models.staff_status import StaffStatus  # noqa: E402
from app.models.talk_show_staff import TalkShowStaff  # noqa: E402
from app.models.venue import Venue  # noqa: E402
from app.models.venue_contact import VenueContact  # noqa: E402
from app.models.venue_owner import VenueOwner  # noqa: E402
from app.models.station_id import LOOKUP_DONE, StationIdArtist  # noqa: E402
from app.pass_giveaway.services import station_ids  # noqa: E402

# The guide's "today": Thursday 12 March 2026 at 3:30pm Pacific (22:30 UTC,
# daylight saving time). Keep it in step with GUIDE_NOW in
# guide/capture/lib/config.mjs.
GUIDE_NOW = datetime.datetime(2026, 3, 12, 22, 30, tzinfo=datetime.timezone.utc)
TODAY = datetime.date(2026, 3, 12)
PACIFIC_OFFSET = datetime.timedelta(hours=-7)

# What Apache sends for a computer in the DJ studio (see guide/capture/lib/config.mjs)
DJ_STUDIO = {"X-Forwarded-For": "192.168.1.20", "X-DJ-Network": "1"}


def day(offset: int) -> datetime.date:
    """
    A date relative to the guide's today.

    :param offset: Days after today (negative for before)
    :type offset: int
    :returns: The date
    :rtype: datetime.date
    """
    return TODAY + datetime.timedelta(days=offset)


def pacific(date: datetime.date, hour: int, minute: int = 0) -> datetime.datetime:
    """
    A Pacific (daylight saving) wall-clock time, in UTC.

    :param date: The day
    :type date: datetime.date
    :param hour: The hour, 0–23 (24 for midnight at the end of the day)
    :type hour: int
    :param minute: The minute
    :type minute: int
    :returns: The moment, in UTC
    :rtype: datetime.datetime
    """
    local = datetime.datetime.combine(date, datetime.time(0)) + datetime.timedelta(
        hours=hour, minutes=minute
    )
    return (local - PACIFIC_OFFSET).replace(tzinfo=datetime.timezone.utc)


@dataclass
class Person:
    """
    A staff member, as the Airtable sync would store them.

    :param email: Their Google sign-in address, which capture scripts sign in as
    :param name: Their full name
    :param departments: Their KALX departments
    :param statuses: Their Airtable statuses ("Paid Staff", "Sublist DJ", ...)
    :param persona: Their Spinitron persona, as (ID, name), for DJs
    :param genres: The genres they like
    :param birth_year: Their birth year, for the 21+ check
    :param lifecycle: Their Airtable lifecycle, "Recruit" or "Staffer"
    """

    email: str
    name: str
    departments: list[str] = field(default_factory=list)
    statuses: list[str] = field(default_factory=list)
    persona: tuple[int, str] | None = None
    genres: list[str] = field(default_factory=list)
    birth_year: int | None = None
    lifecycle: str = "Staffer"


# The people capture scripts sign in as. guide/capture/lib/config.mjs names
# them by role (USERS), so keep the two in step.
ROBIN = "robin.alvarez@example.com"
DANA = "dana.whitfield@example.com"
SAM = "sam.okafor@example.com"
MARISOL = "marisol.vega@example.com"
THEO = "theo.brandt@example.com"
KENJI = "kenji.ito@example.com"
AVA = "ava.chen@example.com"
PEOPLE = [
    Person(ROBIN, "Robin Alvarez", ["Promotions"]),
    Person(DANA, "Dana Whitfield", ["Promotions"]),
    Person(SAM, "Sam Okafor", ["Music"], ["Sublist DJ"], (9001, "DJ Sammo")),
    Person("lee.nakamura@example.com", "Lee Nakamura", ["News"], lifecycle="Recruit"),
    Person("priya.raman@example.com", "Priya Raman", ["Publicity"]),
    Person("jordan.ellis@example.com", "Jordan Ellis", ["Operations"], ["Paid Staff"]),
    Person(
        MARISOL,
        "Marisol Vega",
        ["Music"],
        ["Sublist DJ"],
        (9002, "Marisol V"),
        ["shoegaze", "post-punk", "dream pop"],
    ),
    Person(THEO, "Theo Brandt", ["News"]),
    Person(KENJI, "Kenji Ito", ["Sports"]),
    Person(AVA, "Ava Chen", ["Music"], birth_year=2006),
]

# Spinitron personas the nightly sync would have: the DJs above, and an
# overnight DJ nobody on staff holds
PERSONAS = [(9001, "DJ Sammo"), (9002, "Marisol V"), (9003, "Late Night Lark")]

# Spinitron shows that are a Specialty Music Show or a Talk & Info Show
LOST_FREQUENCIES = 7001
BAY_AREA_BULLETIN = 7002


@dataclass
class GuideVenue:
    """
    A venue and the settings its guide pages need.

    :param name: Its real name
    :param address: Its address
    :param reps: The KALX promotions reps' emails
    :param settings: Venue columns to set
    :param contacts: (name, title, email, phone) of its contacts
    """

    name: str
    address: str
    reps: list[str]
    settings: dict = field(default_factory=dict)
    contacts: list[tuple[str, str, str, str]] = field(default_factory=list)


VENUES = [
    GuideVenue(
        "The Freight",
        "2020 Addison St, Berkeley",
        [ROBIN],
        {
            "win_frequency_days": 30,
            "requires_phone_number": True,
            "staff_guest_requires_name": True,
            "track_pass_call_in": True,
            "pass_call_instructions": "Call the box office by 5pm the day of the show.",
            "default_num_pass_pairs": 2,
            "default_close_hours_before_show": 24,
        },
        [("Morgan Lee", "Box office", "boxoffice@example.org", "510-555-0170")],
    ),
    GuideVenue(
        "Cornerstone",
        "2367 Shattuck Ave, Berkeley",
        [ROBIN],
        {"shows_have_external_promoter": True},
        [("Casey Moran", "Talent buyer", "casey@example.org", "510-555-0171")],
    ),
    GuideVenue(
        "Ivy Room",
        "860 San Pablo Ave, Albany",
        [ROBIN],
        {"default_age_restriction": "21+"},
    ),
    GuideVenue(
        "The UC Theatre",
        "2036 University Ave, Berkeley",
        [DANA],
        {"default_lottery_enabled": True},
        [("Jesse Park", "Marketing", "jesse@example.org", "510-555-0172")],
    ),
    GuideVenue("Fox Theater", "1807 Telegraph Ave, Oakland", [DANA]),
    GuideVenue("Bottom of the Hill", "1233 17th St, San Francisco", [DANA]),
    GuideVenue(
        "Rickshaw Stop",
        "155 Fell St, San Francisco",
        [ROBIN],
        {"staff_pass_day_offset": 1},
    ),
    GuideVenue(
        "Roxie Theater",
        "3117 16th St, San Francisco",
        [ROBIN],
        {"venue_type": "movie_theater", "expects_band_tags": False},
    ),
]

# (name, reps, settings, the venues it's the default promoter for)
PROMOTERS = [
    ("Fog City Presents", [ROBIN], {"hold_close_notifications": True}, ["Cornerstone"]),
]


@dataclass
class GuideShow:
    """
    A show, created through the app as a promotions rep would.

    :param event_name: The show's name, with invented bands
    :param venue: The venue's name, from VENUES
    :param days_away: How many days after the guide's today the show is
    :param time: Its start time, Pacific
    :param genre: Its genres
    :param bands: The band names in event_name to tag
    :param pass_pairs: How many on-air pass pairs it has
    :param extra: Other ShowCreate fields, and "promoter" by name
    :param publish: Whether to publish it
    """

    event_name: str
    venue: str
    days_away: int
    time: datetime.time
    genre: list[str]
    bands: list[str] = field(default_factory=list)
    pass_pairs: int = 2
    extra: dict = field(default_factory=dict)
    publish: bool = True


SHOWS = [
    GuideShow(
        "Marigold Static w/ The Low Tides",
        "Cornerstone",
        3,
        datetime.time(20),
        ["indie rock"],
        ["Marigold Static", "The Low Tides"],
        extra={"promoter": "Fog City Presents"},
    ),
    GuideShow(
        "Juniper Wade",
        "The Freight",
        5,
        datetime.time(19, 30),
        ["folk"],
        ["Juniper Wade"],
        extra={"auto_close": True},
    ),
    GuideShow(
        "Cassette Weather",
        "Ivy Room",
        6,
        datetime.time(21),
        ["post-punk"],
        ["Cassette Weather"],
        extra={"age_restriction": "21+", "auto_close": True},
    ),
    GuideShow(
        "Silent Shorts Night",
        "Roxie Theater",
        8,
        datetime.time(19),
        ["film"],
        extra={"movie_rating": "NR", "age_restriction": None},
    ),
    GuideShow(
        "Hollow Pines, Sunday Static",
        "The UC Theatre",
        9,
        datetime.time(20),
        ["shoegaze"],
        ["Hollow Pines", "Sunday Static"],
        3,
        {"lottery_enabled": True, "lottery_window_hours": 72},
    ),
    GuideShow(
        "Ruby Ansel Trio",
        "Bottom of the Hill",
        11,
        datetime.time(20, 30),
        ["jazz"],
        ["Ruby Ansel Trio"],
        1,
        {"age_restriction": "21+"},
    ),
    GuideShow(
        "Static Bloom",
        "Cornerstone",
        14,
        datetime.time(20),
        ["dream pop"],
        publish=False,
        extra={"promoter": "Fog City Presents"},
    ),
    GuideShow(
        "Velvet Orchard",
        "Fox Theater",
        16,
        datetime.time(19),
        ["soul", "r&b"],
        ["Velvet Orchard"],
        3,
        {"co_announce": True, "num_tabler_passes": 2, "tabler_open_days": 7},
    ),
    # Past its close, waiting to be closed (made with a future close, so pass
    # pairs can be given away, then moved back)
    GuideShow(
        "Paper Lanterns",
        "The Freight",
        -1,
        datetime.time(20),
        ["indie folk"],
        ["Paper Lanterns"],
    ),
    GuideShow(
        "Lowlight Parade",
        "Cornerstone",
        -1,
        datetime.time(21),
        ["garage rock"],
        ["Lowlight Parade"],
        1,
        {"promoter": "Fog City Presents"},
    ),
    # Closed last week, passes not yet called in
    GuideShow(
        "Dune Choir", "The Freight", -4, datetime.time(19, 30), ["ambient"], ["Dune Choir"]
    ),
]

FEATURE_BIN = [("Juniper Wade", "Salt Year", "Tumbleweed Tapes", "RED")]
KALX_LIVE = [("Cassette Weather", day(-21))]
SHORT_LINKS = [
    ("schedule", "https://kalx.berkeley.edu/schedule/", "The on-air schedule"),
    ("volunteer", "https://forms.example.org/kalx-volunteer", "Volunteer sign-up form"),
]

# DAD's station ID export (Promotions → Admin → Station
# IDs), and what the nightly lookup found for each name: (MusicBrainz ID or
# None, whether it's an artist, a near name if nothing matched, other bands
# with the name). Names not listed are still waiting for the lookup. Two
# bands are called Dune Choir, so a spin of one asks the DJ which.
STATION_ID_EXPORT = """TITLE,LENGTH,Legal ID
Velvet Orchard (Mira),00:00:05.2,True
Velvet Orchard,00:00:31.0,False
Juniper Wade,00:00:04.4,True
Cassette Weather & Juniper Wade,00:00:06.1,True
Dune Choir Legal ID,00:00:03.9,True
Lowlight Parad,00:00:04.8,True
KALX Word 20 Flibbertigibbet,00:00:09.5,True
"""
STATION_ID_LOOKUPS = {
    "Velvet Orchard": ("3f1c2a6e-8d4b-4c1e-9a7f-2b5d6e8f0a11", True, None, []),
    "Juniper Wade": ("7a2b9c4d-1e3f-4a5b-8c6d-9e0f1a2b3c22", True, None, []),
    "Dune Choir": (
        "c4d5e6f7-a8b9-4c0d-9e1f-2a3b4c5d6e33",
        True,
        None,
        [("d5e6f7a8-b9c0-4d1e-8f2a-3b4c5d6e7f55", "Glasgow folk duo")],
    ),
    "Lowlight Parad": (None, True, "Lowlight Parade", []),
    "KALX Word 20 Flibbertigibbet": (None, False, None, []),
}

# The nightly jobs' last runs, as (job ID, hour Pacific today it ran)
JOB_RUNS = [
    ("airtable_user_sync", 3),
    ("spinitron_persona_sync", 3),
    ("feature_bin_sync", 4),
    ("kalx_live_sync", 4),
    ("expire_stale_dj_preassignments", 0),
    ("analytics_rollup", 2),
]


def seed(db: Session) -> None:
    """
    Add what Airtable and the nightly syncs would: people, venues, promoters,
    Spinitron's schedule and the library's feature bin.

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
            birth_year=person.birth_year,
            lifecycle=person.lifecycle,
        )
        if person.persona:
            persona_id, persona_name = person.persona
            staff.spinitron_ids = [persona_id]
            staff.dj_name = persona_name
            staff.dj_personas = [{"id": persona_id, "name": persona_name}]
        db.add(staff)
        db.flush()
        for department in person.departments:
            db.add(StaffDepartment(staff_id=staff.id, department=department))
        for status in person.statuses:
            db.add(StaffStatus(staff_id=staff.id, status=status))
        if person.genres:
            db.add(StaffGenrePreference(staff_id=staff.id, genres=person.genres))
        staff_by_email[person.email] = staff

    for persona_id, name in PERSONAS:
        db.add(
            SpinitronPersona(
                id=persona_id,
                name=name,
                last_playlist_at=GUIDE_NOW - datetime.timedelta(days=7),
            )
        )

    lost = SpecialtyShow(name="Lost Frequencies", category="music")
    bulletin = SpecialtyShow(name="Bay Area Bulletin", category="talk")
    db.add_all([lost, bulletin])
    db.flush()
    for show, spinitron_id in ((lost, LOST_FREQUENCIES), (bulletin, BAY_AREA_BULLETIN)):
        db.add(
            SpecialtyShowSpinitronShow(
                specialty_show_id=show.id, spinitron_show_id=spinitron_id, title=show.name
            )
        )
    db.add(SpecialtyShowDJ(specialty_show_id=lost.id, persona_id=9002))
    db.add(
        SpecialtyShowOwner(specialty_show_id=lost.id, staff_id=staff_by_email[MARISOL].id)
    )
    db.add(TalkShowStaff(specialty_show_id=bulletin.id, staff_id=staff_by_email[THEO].id))

    # Today's schedule, as the hourly Spinitron sync caches it: DJ Sammo is on
    # air now, then Lost Frequencies, then the Bay Area Bulletin
    for spinitron_id, start, end, persona_id, title in (
        (8001, pacific(TODAY, 14), pacific(TODAY, 16), 9001, "DJ Sammo"),
        (
            LOST_FREQUENCIES,
            pacific(TODAY, 16),
            pacific(TODAY, 18),
            9002,
            "Lost Frequencies",
        ),
        (
            BAY_AREA_BULLETIN,
            pacific(TODAY, 18),
            pacific(TODAY, 19),
            None,
            "Bay Area Bulletin",
        ),
        (8004, pacific(TODAY, 19), pacific(TODAY, 24), 9003, "Late Night Lark"),
    ):
        db.add(
            SpinitronShow(
                id=spinitron_id,
                start=start,
                end=end,
                persona_id=persona_id,
                title=title,
                fetched_at=GUIDE_NOW,
            )
        )

    # The next eight weeks of the schedule, as the pre-assignment date picker
    # reads it (SpinitronUpcomingScheduleService): DJ Sammo on Mondays and
    # Thursdays, Lost Frequencies on Tuesdays, the Bay Area Bulletin on Wednesdays
    entries = []
    for offset in range(56):
        date = day(offset).isoformat()
        weekday = day(offset).weekday()
        if weekday in (0, 3):
            entries.append({"date": date, "persona_id": 9001, "spinitron_show_id": 8001})
        if weekday == 1:
            entries.append(
                {"date": date, "persona_id": 9002, "spinitron_show_id": LOST_FREQUENCIES}
            )
        if weekday == 2:
            entries.append(
                {"date": date, "persona_id": None, "spinitron_show_id": BAY_AREA_BULLETIN}
            )
    naive_now = GUIDE_NOW.replace(tzinfo=None)
    db.add(
        ExternalApiCache(
            url="spinitron:upcoming-schedule:v3",
            payload={"entries": entries},
            fetched_at=naive_now,
            expires_at=naive_now + datetime.timedelta(days=30),
        )
    )

    # DJ Sammo just played Juniper Wade, who has passes to give away and a
    # station ID, and before that Dune Choir, who has a station ID from one of
    # two bands with the name. The DJ pages refetch spins after a minute,
    # which fails with no Spinitron key, so these show for the first minute
    # of a recording.
    db.add(
        SpinitronSpinCache(
            id=1,
            fetched_at=GUIDE_NOW,
            spins=[
                {
                    "id": 5002,
                    "start": (GUIDE_NOW - datetime.timedelta(minutes=1)).isoformat(),
                    "artist": "Dune Choir",
                    "song": "Salt Flats",
                    "image": None,
                    "playlist_id": None,
                },
                {
                    "id": 5001,
                    "start": (GUIDE_NOW - datetime.timedelta(minutes=3)).isoformat(),
                    "artist": "Juniper Wade",
                    "song": "Harbor Light",
                    "image": None,
                    "playlist_id": None,
                },
            ],
        )
    )

    for artist, album, label, dot in FEATURE_BIN:
        db.add(
            FeatureBinRelease(artist=artist, album=album, label=label, dot=dot, media="LP")
        )
    for band, date in KALX_LIVE:
        db.add(KalxLiveAppearance(band_name=band, event_date=date))

    promoter_by_name: dict[str, Promoter] = {}
    for name, reps, settings, _ in PROMOTERS:
        promoter = Promoter(name=name, **settings)
        db.add(promoter)
        db.flush()
        for email in reps:
            db.add(
                PromoterOwner(promoter_id=promoter.id, staff_id=staff_by_email[email].id)
            )
        db.add(
            PromoterContact(
                promoter_id=promoter.id,
                name="Rae Dominguez",
                title="Booking",
                email="rae@example.org",
                phone="415-555-0175",
            )
        )
        promoter_by_name[name] = promoter

    for guide_venue in VENUES:
        venue = Venue(
            name=guide_venue.name, address=guide_venue.address, **guide_venue.settings
        )
        for name, _, _, defaults_for in PROMOTERS:
            if guide_venue.name in defaults_for:
                venue.promoter_id = promoter_by_name[name].id
        db.add(venue)
        db.flush()
        for email in guide_venue.reps:
            db.add(VenueOwner(venue_id=venue.id, staff_id=staff_by_email[email].id))
        for name, title, email, phone in guide_venue.contacts:
            db.add(
                VenueContact(
                    venue_id=venue.id, name=name, title=title, email=email, phone=phone
                )
            )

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
    seed_station_ids(db)


def seed_station_ids(db: Session) -> None:
    """Upload the station ID export and fill in the lookups the nightly job would have.

    :param db: The session ``seed`` used
    :type db: Session
    :returns: None
    :rtype: None
    """
    upload = station_ids.parse_upload(STATION_ID_EXPORT.encode())
    station_ids.apply_upload(db, upload)
    for band in station_ids.pending_bands(db):
        if band.name not in STATION_ID_LOOKUPS:
            continue
        musicbrainz_id, is_artist, near, others = STATION_ID_LOOKUPS[band.name]
        band.lookup_status = LOOKUP_DONE
        band.looked_up_at = pacific(day(-1), 2, 10)
        band.lookup_is_artist = is_artist
        band.artist_confidence = 0.95 if is_artist else 0.05
        band.lookup_musicbrainz_id = musicbrainz_id
        band.identity_confidence = (0.45 if others else 0.9) if musicbrainz_id else 0.0
        band.candidates = (
            [{"id": musicbrainz_id, "name": band.name, "disambiguation": "Oakland choir"}]
            if musicbrainz_id
            else []
        ) + [
            {"id": other, "name": band.name, "disambiguation": note}
            for other, note in others
        ]
        band.possible_misspelling = (
            {
                "id": "e8f9a0b1-c2d3-4e4f-8a5b-6c7d8e9f0a44",
                "name": near,
                "disambiguation": "",
            }
            if near
            else None
        )
        band.reasons = (
            "exact MusicBrainz match" if musicbrainz_id else "no MusicBrainz match"
        )
    db.commit()


def history(db: Session) -> None:
    """
    Add three weeks of what KALX Staff Analytics tracks and KALX Staff Admin
    logs: staff using the site, DJ studio and station office sessions, short
    link clicks, and the nightly jobs' last runs. Written directly, as the
    events of past days, since the app only records them as they happen.

    :param db: A session on the seeded database
    :type db: Session
    :returns: None
    :rtype: None
    """

    def event(when: datetime.datetime, event_type: str, area: str, **fields) -> None:
        db.add(
            AnalyticsEvent(
                occurred_at=when.replace(tzinfo=None),
                event_type=event_type,
                area=area,
                **fields,
            )
        )

    # Who uses the site on which days: (email, every how many days, sub-sites)
    usage = [
        (ROBIN, 1, ["pass-giveaway", "analytics"]),
        (DANA, 2, ["pass-giveaway"]),
        (SAM, 3, ["pass-giveaway", "home"]),
        (MARISOL, 4, ["pass-giveaway"]),
        (THEO, 5, ["pass-giveaway"]),
        (KENJI, 3, ["pass-giveaway"]),
        (AVA, 6, ["pass-giveaway", "home"]),
        ("jordan.ellis@example.com", 2, ["admin", "analytics", "home"]),
    ]
    for offset in range(1, 22):
        date = day(-offset)
        for index, (email, every, subsites) in enumerate(usage):
            if (offset + index) % every:
                continue
            for subsite in subsites:
                event(
                    pacific(date, 10 + index),
                    "active_day",
                    "Common",
                    actor_email=email,
                    dimension=subsite,
                )
        # The DJ studio is used through the day; the station office, afternoons
        for hour in (9, 13, 17, 21) if offset % 2 else (11, 15, 19):
            event(
                pacific(date, hour),
                "guest_session",
                "Radio Pass Giveaway",
                network="dj_studio",
                ref=f"studio-{offset}-{hour}",
            )
        if date.weekday() < 5:
            event(
                pacific(date, 14),
                "guest_session",
                "Radio Pass Giveaway",
                network="station_office",
                ref=f"office-{offset}",
            )

    # Calls to the studio's phone lines (caller ID's call log): a few each
    # evening, some private, and the seeded abusive caller now and then
    abusive = (
        db.query(ProhibitedCaller).filter(ProhibitedCaller.number == "5105550166").one()
    )
    for offset in range(1, 22):
        date = day(-offset)
        for index, hour in enumerate((10, 14, 17, 19, 20, 21, 22)[: 3 + offset % 5]):
            line = 1 + (offset + index) % 2
            minute = (offset * 7 + index * 13) % 60
            if index == 2 and offset % 4 == 0:
                number, status, prohibited = "5105550166", "known", abusive.id
            elif (offset + index) % 6 == 0:
                number, status, prohibited = "", "private", None
            else:
                number, status, prohibited = f"415555{offset:02d}{index:02d}", "known", None
            event(
                pacific(date, hour, minute),
                "studio_call",
                "pass_giveaway",
                network="dj_studio",
                ref=f"guide-call-{offset}-{index}",
                dimension=f"{line}:{status}",
                entity_type="prohibited_caller" if prohibited else None,
                entity_id=prohibited,
                details={"number": number} if number else None,
            )

    # Station ID notifications the DJ pages showed: a few most evenings, each
    # (spin, station ID artist) once
    artists = [
        a.id
        for a in db.query(StationIdArtist).filter(StationIdArtist.alias_of_id.is_(None))
    ]
    per_evening = [2, 1, 3, 0, 1, 4, 2, 1, 0, 2, 3, 1, 2, 0, 1, 3, 2, 1, 4, 0, 2]
    for offset in range(1, 22):
        for index in range(per_evening[offset - 1]):
            event(
                pacific(day(-offset), 17 + index, (offset * 11) % 60),
                "station_id_notice",
                "Radio Pass Giveaway",
                network="dj_studio",
                ref=str(7000 + offset * 10 + index),
                entity_type="station_id_artist",
                entity_id=artists[(offset + index) % len(artists)],
            )

    # The DJ studio's pages report caller ID working (KALX Staff Admin)
    db.add(
        StudioAgentStatus(
            id=1,
            reported_state="ok",
            notified_state="ok",
            reported_since=(GUIDE_NOW - datetime.timedelta(days=2)).replace(tzinfo=None),
            last_report_at=(GUIDE_NOW - datetime.timedelta(minutes=1)).replace(tzinfo=None),
            agent_version="0.1.0",
        )
    )

    links = {link.slug: link for link in db.query(ShortLink).all()}
    for offset in range(1, 15):
        for slug, every in (("schedule", 1), ("volunteer", 3)):
            if offset % every:
                continue
            link = links[slug]
            event(
                pacific(day(-offset), 12),
                "short_link_redirect",
                "Short Links",
                actor_email=usage[offset % len(usage)][0],
                entity_type="short_link",
                entity_id=link.id,
                dimension="redirected",
                details={"slug": slug},
            )
    # Someone signed in with their personal Google account first
    event(
        pacific(day(-2), 18),
        "short_link_redirect",
        "Short Links",
        actor_email="sam.okafor.music@example.com",
        entity_type="short_link",
        entity_id=links["volunteer"].id,
        dimension="blocked_not_staff",
        details={"slug": "volunteer"},
    )

    for job_id, hour in JOB_RUNS:
        db.add(
            JobLog(
                job_id=job_id,
                ran_at=pacific(TODAY, hour).replace(tzinfo=None),
                trigger="scheduled",
            )
        )
    db.commit()


def _ok(response, what: str):
    """
    The JSON of a response that worked, or stop with why it didn't.

    :param response: The test client's response
    :param what: What the request was doing, for the error
    :type what: str
    :returns: The response's JSON
    :raises RuntimeError: If the request failed
    """
    if response.status_code >= 400:
        raise RuntimeError(
            f"Seeding failed to {what}: {response.status_code} {response.text}"
        )
    return response.json() if response.content else None


def act(client, db: Session) -> None:
    """
    Do what people would on the site, through its API: create and publish the
    shows, then claim passes, give pass pairs away and close a show.

    :param client: A FastAPI TestClient for the app
    :param db: A session on the same database
    :type db: Session
    :returns: None
    :rtype: None
    """

    def as_user(email: str) -> dict:
        return {"X-Forwarded-User": email}

    venues = {v.name: v for v in db.query(Venue).all()}
    reps = {
        v.name: next(g.reps[0] for g in VENUES if g.name == v.name) for v in venues.values()
    }
    promoters = {p.name: p for p in db.query(Promoter).all()}
    shows: dict[str, dict] = {}
    for guide_show in SHOWS:
        venue = venues[guide_show.venue]
        rep = reps[venue.name]
        # A past show is made in the future, so its pass pairs can be given
        # away, and moved back below
        show_date = day(max(guide_show.days_away, 2))
        close_date = show_date - datetime.timedelta(days=1)
        extra = dict(guide_show.extra)
        promoter = extra.pop("promoter", None)
        body = {
            "event_name": guide_show.event_name,
            "genre": guide_show.genre,
            "venue_id": venue.id,
            "promoter_id": promoters[promoter].id if promoter else None,
            "show_date": show_date.isoformat(),
            "show_time": guide_show.time.isoformat(),
            "age_restriction": "all_ages",
            "wheelchair_accessible": "yes",
            "num_pass_pairs": guide_show.pass_pairs,
            "planned_close_date": close_date.isoformat(),
            "planned_close_time": guide_show.time.isoformat(),
            "auto_close": False,
            "bands": [
                {
                    "band_name": band,
                    "start_pos": guide_show.event_name.index(band),
                    "end_pos": guide_show.event_name.index(band) + len(band),
                    "musicbrainz_id": None,
                }
                for band in guide_show.bands
            ],
            **extra,
        }
        show = _ok(
            client.post("/api/shows", json=body, headers=as_user(rep)), "create a show"
        )
        if guide_show.publish:
            _ok(
                client.post(f"/api/shows/{show['id']}/publish", headers=as_user(rep)),
                "publish a show",
            )
        shows[guide_show.event_name] = _ok(
            client.get(f"/api/shows/{show['id']}", headers=as_user(rep)), "read a show"
        )

    def passes(name: str, kind: str) -> list[int]:
        return [p["id"] for p in shows[name]["passes"] if p["pass_type"] == kind]

    def give_away(pass_id: int, name: str, phone: str, **caller_id) -> None:
        _ok(
            client.post(
                f"/api/passes/{pass_id}/giveaway",
                json={"recipient_name": name, "recipient_phone": phone, **caller_id},
                headers=DJ_STUDIO,
            ),
            "give away a pass pair",
        )

    def claim(pass_id: int, email: str, guest: str | None = None) -> None:
        body = {"has_guest": True, "guest_name": guest} if guest else {}
        _ok(
            client.post(f"/api/passes/{pass_id}/claim", json=body, headers=as_user(email)),
            "claim a staff pass",
        )

    def join_alternates(name: str, email: str) -> None:
        _ok(
            client.post(
                f"/api/shows/{shows[name]['id']}/alternates",
                json={},
                headers=as_user(email),
            ),
            "join the alternate list",
        )

    # An abusive caller the DJ studio is warned about (caller ID), added by
    # whoever the schedule has on air
    _ok(
        client.post(
            "/api/dj/prohibited-callers",
            json={
                "number": "510-555-0166",
                "note": (
                    "Swore at the DJ and called back four times in a row. Hang up if"
                    " you answer by mistake."
                ),
            },
            headers=DJ_STUDIO,
        ),
        "add a prohibited caller",
    )

    # On-air winners: two spellings of one caller, with two numbers (Linked Callers)
    give_away(
        passes("Marigold Static w/ The Low Tides", "pair")[0], "Jamie Tores", "415-555-0142"
    )
    give_away(passes("Paper Lanterns", "pair")[0], "Jamie Torres", "510-555-0188")
    _ok(
        client.post(
            f"/api/shows/{shows['Paper Lanterns']['id']}/attempt",
            json={},
            headers=DJ_STUDIO,
        ),
        "record a try",
    )
    # Filled in from the giveaway page's Recent calls (caller ID)
    filled = {"filled_from_caller_id": True}
    give_away(
        passes("Lowlight Parade", "pair")[0],
        "Alex Rivera",
        "510-555-0190",
        called_from="5105550190",
        called_on_line=1,
        **filled,
    )
    # One pair per show per DJ per shift, so DJ Sammo gives away one each
    give_away(
        passes("Dune Choir", "pair")[0],
        "Chris Okoye",
        "510-555-0191",
        called_from="5105550191",
        called_on_line=2,
        **filled,
    )

    # Staff passes: Sam and a +1 at Paper Lanterns, a full Ruby Ansel Trio and
    # Lowlight Parade with an alternate waiting
    claim(passes("Paper Lanterns", "staff")[0], SAM, "Riley Park")
    claim(passes("Dune Choir", "staff")[0], KENJI)
    claim(passes("Ruby Ansel Trio", "staff")[0], KENJI)
    join_alternates("Ruby Ansel Trio", THEO)
    claim(passes("Lowlight Parade", "staff")[0], KENJI)
    join_alternates("Lowlight Parade", AVA)
    claim(passes("Juniper Wade", "staff")[0], SAM)
    # Marigold Static's promoter holds close emails, and Kenji's +1 is waiting on one
    claim(passes("Marigold Static w/ The Low Tides", "staff")[0], KENJI, "Sky Lee")

    # A Velvet Orchard pair held for Lost Frequencies on Tuesday the 24th, when it's on air
    lost = db.query(SpecialtyShow).filter(SpecialtyShow.name == "Lost Frequencies").one()
    _ok(
        client.post(
            f"/api/passes/{passes('Velvet Orchard', 'pair')[0]}/preassign",
            json={"specialty_show_id": lost.id, "assignment_date": day(12).isoformat()},
            headers=as_user(ROBIN),
        ),
        "pre-assign a pass pair",
    )

    # A Juniper Wade pair held for DJ Sammo today, while they're on air
    _ok(
        client.post(
            f"/api/passes/{passes('Juniper Wade', 'pair')[1]}/preassign",
            json={"persona_id": 9001, "assignment_date": TODAY.isoformat()},
            headers=as_user(ROBIN),
        ),
        "pre-assign a pass pair",
    )

    # Dune Choir closed last week
    _ok(
        client.post(
            f"/api/shows/{shows['Dune Choir']['id']}/close", headers=as_user(ROBIN)
        ),
        "close a show",
    )

    # Lowlight Parade's winner called in during a gap in the schedule, so the
    # giveaway is unattributed (Promotions → Admin → Giveaway Credit)
    lowlight = db.get(Show, shows["Lowlight Parade"]["id"])
    for pass_ in lowlight.passes:
        if pass_.status == "given_away":
            pass_.given_away_persona_id = None
            pass_.given_away_specialty_show_id = None
            pass_.on_air_winner.given_away_persona_id = None
            pass_.on_air_winner.given_away_specialty_show_id = None
    db.commit()

    # Move the past shows back to their dates, closing the day before
    db.expire_all()
    for guide_show in SHOWS:
        if guide_show.days_away < 2:
            show = db.get(Show, shows[guide_show.event_name]["id"])
            show.show_date = day(guide_show.days_away)
            show.planned_close_date = show.show_date - datetime.timedelta(days=1)
    db.commit()
