"""Enrich the automation system's station ID export with MusicBrainz artists.

Reads the CSV exported from the automation system (TITLE, LENGTH, Legal ID),
or an enriched CSV from an earlier run or from the Station IDs admin page,
and writes the enriched CSV that the admin page uploads. For each recording
it works out whether the station ID is from an artist (`is_artist`,
`artist_confidence`), which MusicBrainz artist (`musicbrainz_id`,
`identity_confidence`, `candidates`), and which named band members could
also match a spin (`aliases`). `override_is_artist` and
`override_musicbrainz_id` are for you to fill in by hand. They're copied
through untouched on every re-run.

It only calls MusicBrainz, never Spinitron, so it's meant to run on a laptop,
not the server. MusicBrainz allows about one request per second, and often
refuses requests when it's busy, so a first run over ~2,500 recordings takes
a few hours. It starts by batching the artist searches, about ten to a
request, then fetches each title's band members and release counts. Every
request is logged with how it went, and every response is cached
in a SQLite file (``--cache``), so the script can be stopped and started
again, and a re-run only fetches names it hasn't seen.

Run from backend/ with the backend virtualenv:

    venv/bin/python scripts/enrich_station_ids.py export.csv enriched.csv
    venv/bin/python scripts/enrich_station_ids.py enriched.csv enriched-2.csv -v

The design is in docs/pass-giveaway/specs/station-id-spins/plan.md.
"""

import argparse
import csv
import itertools
import json
import logging
import math
import re
import sqlite3
import sys
import time
from collections import Counter, deque
from collections.abc import Callable
from typing import NoReturn
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, unquote

import httpx2 as httpx
from rapidfuzz import fuzz

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.pass_giveaway.services.station_id_titles import (  # noqa: E402
    ParsedTitle,
    name_key,
    parse_title,
)

logger = logging.getLogger("enrich_station_ids")

MUSICBRAINZ_API = "https://musicbrainz.org/ws/2"

# The User-Agent is "<APP_NAME>/<APP_VERSION> ( <contact> )", the format
# MusicBrainz asks for (https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting).
APP_NAME = "kalx-station-id-enrichment"
APP_VERSION = "1.1"
USER_AGENT_FORMAT = re.compile(r"[\w.-]+/[\w.-]+ \( (https?://\S+|\S+@\S+) \)")

# The contact the app already gives MusicBrainz (settings.api_contact_url).
DEFAULT_CONTACT = "https://cs.cementhorizon.com/contact/"

# MusicBrainz allows about one request per second per client.
REQUEST_INTERVAL_SECONDS = 1.1

# When MusicBrainz throttles us for our own pace (our IP address or User-Agent
# is over its limit, or it doesn't say which limit), returns a server error or
# can't be reached, space every request at least this far apart, doubling the
# spacing after each failure up to the cap. Each success shrinks it by
# RECOVERY_FACTOR, back down to REQUEST_INTERVAL_SECONDS. One URL that fails
# this many tries in a row stops the run (about ten minutes of waiting).
RETRY_FIRST_WAIT_SECONDS = 5
RETRY_MAX_WAIT_SECONDS = 120
RECOVERY_FACTOR = 0.8
MAX_ATTEMPTS = 10

# When MusicBrainz is too busy for everyone (its global limit, or shedding
# search load), it refuses requests at random whatever our pace, with
# Retry-After: 1, and the same request usually works a second or two later.
# Those refusals don't slow later requests. A URL is retried at the usual
# pace this many times, then with a doubling wait up to the cap, and the run
# stops if one URL is refused for longer than SHED_GIVE_UP_SECONDS.
SHED_QUICK_RETRIES = 5
SHED_MAX_WAIT_SECONDS = 60
SHED_GIVE_UP_SECONDS = 15 * 60

# A search's limit on its own, and a batch of searches ORed together (both
# MusicBrainz's default and maximum). A batch is split in two whenever
# MusicBrainz found more than it returned. Ten names to a batch took the fewest
# requests when tried against real station ID names (2026-12-08).
SEARCH_LIMIT = 25
SEARCH_BATCH_LIMIT = 100
SEARCH_BATCH_SIZE = 10

# The time-left estimate uses the pace of about this many recent titles.
ETA_WINDOW_TITLES = 100

# A MusicBrainz name at least this similar (rapidfuzz ratio of the two
# `name_key`s) to a reading counts as the same name. Shorter keys must match
# exactly, since one letter changes a short name.
NEAR_MATCH_RATIO = 90
NEAR_MATCH_MIN_LENGTH = 6

# At most this many same-named candidates get their members and release
# group counts fetched.
MAX_CANDIDATES_CHECKED = 6

INPUT_COLUMNS = ["TITLE", "LENGTH", "Legal ID"]
OUTPUT_COLUMNS = INPUT_COLUMNS + [
    "artist_name",
    "is_artist",
    "artist_confidence",
    "musicbrainz_id",
    "identity_confidence",
    "candidates",
    "aliases",
    "reasons",
    "override_is_artist",
    "override_musicbrainz_id",
]

# Artist confidence score weights, summed into a logit (see `classify`).
WEIGHT_EXACT_MATCH = 2.0
WEIGHT_NEAR_MATCH = 1.0
WEIGHT_NO_MATCH = -1.5
WEIGHT_MEMBER_CONFIRMED = 2.5
WEIGHT_MEMBER_NAMED = 0.5
WEIGHT_LAST_FIRST = 1.0
WEIGHT_MENTIONS_KALX = -2.5
WEIGHT_PRODUCED_SIGNAL = -1.5
WEIGHT_COMMON_WORD = -1.0

Fetch = Callable[[str], dict | None]

# Characters with a meaning in MusicBrainz's (Lucene) search syntax, plus the
# export's lost-character mark, all searched as spaces.
_LUCENE_SPECIAL = re.compile(r'[�\\"+\-!(){}\[\]^~*?:/&|]')


class MusicBrainzUnavailable(Exception):
    """MusicBrainz stayed busy or unreachable through every retry."""


class MusicBrainzRefusedUserAgent(Exception):
    """MusicBrainz refused our User-Agent, so retrying won't help."""


@dataclass
class Refusal:
    """Why MusicBrainz refused a request with a 503 or 429.

    :ivar kind: ``shed`` (MusicBrainz is too busy for everyone, not our
        fault), ``ip`` (our IP address is over its limit), ``user-agent``
        (our User-Agent is over its limit) or ``unknown``.
    :ivar description: The reason in words, with MusicBrainz's headers.
    """

    kind: str
    description: str


def refusal_reason(status: int, headers: httpx.Headers) -> Refusal:
    """Work out which MusicBrainz limit refused a request, from its headers.

    MusicBrainz's gateway names the limit in ``X-RateLimit-Zone`` and
    ``X-RateLimit-Who``: ``global``/``global`` when it's over its overall
    limit, ``search``/``search-shed`` when it's shedding search load, and a
    ``per-ip`` zone or a ``ua-…`` who for our own IP address or User-Agent.

    :param status: The response's status code.
    :type status: int
    :param headers: The response's headers.
    :type headers: httpx.Headers
    :returns: The kind of refusal and its description.
    :rtype: Refusal
    """
    zone = headers.get("X-RateLimit-Zone", "")
    who = headers.get("X-RateLimit-Who", "")
    detail = f"{status}, zone={zone or '(none)'}, who={who or '(none)'}"
    words = set(re.split(r"[^a-z]+", f"{zone} {who}".lower()))
    if words & {"ua", "agent", "useragent"}:
        return Refusal("user-agent", f"our User-Agent is over its limit ({detail})")
    if "ip" in words:
        return Refusal("ip", f"our IP address is over its limit ({detail})")
    if words & {"global", "search", "shed"}:
        return Refusal(
            "shed", f"MusicBrainz is too busy for everyone, not our fault ({detail})"
        )
    return Refusal("unknown", f"throttled, MusicBrainz didn't say why ({detail})")


def describe_url(url: str) -> str:
    """Shorten a MusicBrainz URL for the log, keeping what it asks for.

    :param url: The full MusicBrainz URL.
    :type url: str
    :returns: Its path and query, decoded, without the API root and fmt=json.
    :rtype: str
    """
    short = unquote(url.removeprefix(MUSICBRAINZ_API + "/"))
    return re.sub(r"[?&]fmt=json$", "", short)


class MusicBrainzClient:
    """A rate-limited MusicBrainz GET with every response cached in SQLite.

    :param cache_path: The SQLite file to cache responses in.
    :type cache_path: Path
    :param contact: A URL or email for MusicBrainz's User-Agent rules.
    :type contact: str
    :param transport: An httpx transport to send through (for tests).
    :type transport: httpx.BaseTransport | None
    :raises ValueError: If the User-Agent isn't in MusicBrainz's format.
    """

    def __init__(
        self,
        cache_path: Path,
        contact: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.user_agent = f"{APP_NAME}/{APP_VERSION} ( {contact} )"
        if not USER_AGENT_FORMAT.fullmatch(self.user_agent):
            raise ValueError(
                f"User-Agent {self.user_agent!r} isn't MusicBrainz's"
                " 'Application name/<version> ( contact-url )' format: the"
                " contact must be an http(s) URL or an email address."
            )
        self._db = sqlite3.connect(cache_path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS responses"
            " (url TEXT PRIMARY KEY, status INTEGER, body TEXT, fetched_at REAL)"
        )
        # One search's results, picked out of a batched search's response.
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS batched_searches (url TEXT PRIMARY KEY, body TEXT)"
        )
        self._client = httpx.Client(
            timeout=30.0,
            headers={"User-Agent": self.user_agent, "Accept": "application/json"},
            event_hooks={"request": [self._check_user_agent]},
            transport=transport,
        )
        self.sent_user_agent: str | None = None
        self._last_request = 0.0
        self._interval = REQUEST_INTERVAL_SECONDS
        self.network_requests = 0
        self.outcomes: Counter[str] = Counter()

    def _check_user_agent(self, request: httpx.Request) -> None:
        """Check every request goes out with our User-Agent, logging the first.

        :param request: The request about to be sent.
        :type request: httpx.Request
        :raises MusicBrainzRefusedUserAgent: If it carries any other User-Agent.
        """
        sent = request.headers.get("User-Agent")
        if sent != self.user_agent:
            raise MusicBrainzRefusedUserAgent(
                f"A request was about to go out with User-Agent {sent!r},"
                f" not {self.user_agent!r}"
            )
        if self.sent_user_agent is None:
            logger.info("First request sent with User-Agent: %s", sent)
        self.sent_user_agent = sent

    def is_cached(self, url: str) -> bool:
        """Whether *url*'s response is cached, fetched or from a batched search.

        :param url: The full MusicBrainz URL.
        :type url: str
        :rtype: bool
        """
        return self._cached(url) is not None

    def _cached(self, url: str) -> tuple[int, str] | None:
        """Return *url*'s cached status and body, or None."""
        row = self._db.execute(
            "SELECT status, body FROM responses WHERE url = ?", (url,)
        ).fetchone()
        if row is None:
            row = self._db.execute(
                "SELECT 200, body FROM batched_searches WHERE url = ?", (url,)
            ).fetchone()
        return row

    def store_batched(self, url: str, data: dict) -> None:
        """Cache one search's results taken from a batched search.

        :param url: The URL the search would have on its own.
        :type url: str
        :param data: Its results.
        :type data: dict
        """
        self._db.execute(
            "INSERT OR REPLACE INTO batched_searches VALUES (?, ?)", (url, json.dumps(data))
        )
        self._db.commit()

    def summary(self) -> str:
        """Count this run's requests by outcome, for the progress log.

        :returns: For example "12 MusicBrainz requests: 10 OK, 2 too busy".
        :rtype: str
        """
        labels = {
            "ok": "OK",
            "shed": "refused as MusicBrainz was too busy (not our fault)",
            "ip": "throttled for our IP address",
            "user-agent": "throttled for our User-Agent",
            "unknown": "throttled for no stated reason",
            "error": "failed",
        }
        parts = [
            f"{self.outcomes[k]} {label}" for k, label in labels.items() if self.outcomes[k]
        ]
        return f"{self.network_requests} MusicBrainz requests: {', '.join(parts) or 'none'}"

    def get(self, url: str) -> dict | None:
        """Return the JSON at *url*, or None for a 404, from the cache if there.

        Logs every request it sends and how it went. Retries 503s and 429s
        (MusicBrainz's throttling), other 5xx server errors and network
        errors. When MusicBrainz is too busy for everyone, it waits
        Retry-After and tries again without slowing later requests (see
        ``SHED_QUICK_RETRIES``). Any other failure doubles the spacing
        between all later requests (or sets it to Retry-After, if longer),
        and each success shrinks it again, so a struggling MusicBrainz gets
        a slower pace rather than one pause per URL. Gives up after
        ``MAX_ATTEMPTS`` such failures of one URL.

        :param url: The full MusicBrainz URL.
        :type url: str
        :returns: The parsed JSON, or None if MusicBrainz has no such thing.
        :rtype: dict | None
        :raises MusicBrainzUnavailable: If MusicBrainz kept refusing *url*.
        :raises MusicBrainzRefusedUserAgent: If MusicBrainz refused our User-Agent.
        """
        row = self._cached(url)
        if row is not None:
            return json.loads(row[1]) if row[0] == 200 else None

        what = describe_url(url)
        started = time.monotonic()
        failures = sheds = 0
        retry_wait = 0.0
        for attempt in itertools.count(1):
            wait = max(self._interval, retry_wait) - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            self.network_requests += 1
            tag = f"GET {what}" + (f" (try {attempt})" if attempt > 1 else "")
            try:
                response = self._client.get(url)
            except httpx.TransportError as error:
                self.outcomes["error"] += 1
                logger.info("%s: couldn't reach MusicBrainz (%s)", tag, error)
                failures += 1
                retry_wait = 0.0
                self._slow_down(0)
            else:
                took = time.monotonic() - self._last_request
                status = response.status_code
                if status in (200, 404):
                    self.outcomes["ok"] += 1
                    logger.info(
                        "%s: %s (%.1f s)", tag, "OK" if status == 200 else "not found", took
                    )
                    self._speed_up()
                    self._db.execute(
                        "INSERT OR REPLACE INTO responses VALUES (?, ?, ?, ?)",
                        (url, status, response.text, time.time()),
                    )
                    self._db.commit()
                    return response.json() if status == 200 else None
                header = response.headers.get("Retry-After", "")
                retry_after = int(header) if header.isdigit() else 0
                if status in (429, 503) or (
                    status == 403 and "X-RateLimit-Who" in response.headers
                ):
                    refusal = refusal_reason(status, response.headers)
                    self.outcomes[refusal.kind] += 1
                    logger.info("%s: refused, %s", tag, refusal.description)
                    if status == 403:
                        raise MusicBrainzRefusedUserAgent(
                            f"MusicBrainz refused User-Agent {self.user_agent!r}"
                            f" ({refusal.description}): {response.text}"
                        )
                    if refusal.kind == "shed":
                        sheds += 1
                        retry_wait = (
                            max(retry_after, 1)
                            if sheds <= SHED_QUICK_RETRIES
                            else min(
                                2 ** (sheds - SHED_QUICK_RETRIES), SHED_MAX_WAIT_SECONDS
                            )
                        )
                        if time.monotonic() - started + retry_wait > SHED_GIVE_UP_SECONDS:
                            break
                        logger.info("Trying again in %d s", max(retry_wait, self._interval))
                        continue
                    failures += 1
                    retry_wait = 0.0
                    self._slow_down(retry_after)
                elif status >= 500:
                    self.outcomes["error"] += 1
                    logger.info("%s: MusicBrainz server error %d", tag, status)
                    failures += 1
                    retry_wait = 0.0
                    self._slow_down(retry_after)
                else:
                    self.outcomes["error"] += 1
                    logger.info("%s: failed with %d: %s", tag, status, response.text[:200])
                    response.raise_for_status()
            if failures >= MAX_ATTEMPTS:
                break
        raise MusicBrainzUnavailable(f"MusicBrainz kept refusing {url}")

    def _slow_down(self, retry_after: int) -> None:
        """Double the spacing between requests after a failure.

        :param retry_after: Seconds MusicBrainz's Retry-After asked for, or 0.
        :type retry_after: int
        """
        doubled = min(
            max(self._interval * 2, RETRY_FIRST_WAIT_SECONDS), RETRY_MAX_WAIT_SECONDS
        )
        self._interval = max(doubled, retry_after)
        logger.info("Slowing to one request every %d s", self._interval)

    def _speed_up(self) -> None:
        """Shrink the spacing between requests after a success."""
        if self._interval <= REQUEST_INTERVAL_SECONDS:
            return
        self._interval = max(REQUEST_INTERVAL_SECONDS, self._interval * RECOVERY_FACTOR)
        if self._interval == REQUEST_INTERVAL_SECONDS:
            logger.info("MusicBrainz is keeping up again, back to full speed")


@dataclass
class Candidate:
    """A MusicBrainz artist whose name matches a reading of the title.

    :ivar id: The MusicBrainz artist ID.
    :ivar name: Its name.
    :ivar disambiguation: MusicBrainz's comment telling same-named artists apart.
    :ivar type: Person, Group and so on, if known.
    :ivar ratio: How closely its name matched (100 is exact).
    :ivar members: Names of its band members, if fetched.
    :ivar member_ids: Each member name's MusicBrainz ID.
    :ivar release_groups: How many release groups it has, if fetched.
    """

    id: str
    name: str
    disambiguation: str
    type: str
    ratio: float
    members: list[str] = field(default_factory=list)
    member_ids: dict[str, str] = field(default_factory=dict)
    release_groups: int | None = None


@dataclass
class Identity:
    """The MusicBrainz identity worked out for one name.

    :ivar name: The name it was found under (MusicBrainz's spelling if matched).
    :ivar candidates: Every same-named candidate, best first.
    :ivar musicbrainz_id: The best candidate's ID, or "" if none.
    :ivar confidence: How sure we are the best candidate is the right one.
    :ivar exact: Whether the best candidate's name matched exactly.
    :ivar member_confirmed: Whether a named member picked the best candidate.
    :ivar reasons: How the identity was decided.
    """

    name: str
    candidates: list[Candidate] = field(default_factory=list)
    musicbrainz_id: str = ""
    confidence: float = 0.0
    exact: bool = False
    member_confirmed: bool = False
    reasons: list[str] = field(default_factory=list)


def _match_ratio(reading: str, artist: dict) -> float:
    """How closely a MusicBrainz search result's names match *reading*.

    :param reading: A reading of the title.
    :type reading: str
    :param artist: One artist from a MusicBrainz search.
    :type artist: dict
    :returns: The best ratio over its name, sort name and aliases, or 0.
    :rtype: float
    """
    key = name_key(reading)
    names = [artist.get("name", ""), artist.get("sort-name", "")]
    names += [a.get("name", "") for a in artist.get("aliases") or []]
    best = 0.0
    for other in names:
        other_key = name_key(other)
        if not other_key:
            continue
        if other_key == key:
            return 100.0
        if min(len(key), len(other_key)) >= NEAR_MATCH_MIN_LENGTH:
            best = max(best, fuzz.ratio(key, other_key))
    return best if best >= NEAR_MATCH_RATIO else 0.0


def search_query(reading: str, phrase: bool = True) -> str:
    """Build the MusicBrainz (Lucene) query for artists named *reading*.

    :param reading: A reading of the title.
    :type reading: str
    :param phrase: Search for the words as a phrase (the default), or as
        separate words, which finds names the export lost a character from.
    :type phrase: bool
    :returns: The query, or "" if the reading has no words to search.
    :rtype: str
    """
    if phrase:
        words = _LUCENE_SPECIAL.sub(" ", reading).split()
        return f'"{" ".join(words)}"' if words else ""
    # A word the export lost a character from is searched by what comes
    # before the loss ("Adig*").
    words = []
    for word in reading.split():
        head, lost, _ = word.partition("�")
        head = _LUCENE_SPECIAL.sub("", head)
        if lost:
            if len(head) >= 3:
                words.append(f"{head}*")
        else:
            words.extend(_LUCENE_SPECIAL.sub(" ", word).split())
    return " AND ".join(words)


def search_url(query: str, limit: int = SEARCH_LIMIT) -> str:
    """Return the MusicBrainz artist search URL for *query*.

    :param query: A Lucene query from `search_query`.
    :type query: str
    :param limit: The most artists to return.
    :type limit: int
    :rtype: str
    """
    return f"{MUSICBRAINZ_API}/artist/?query={quote(query)}&limit={limit}&fmt=json"


def search_candidates(fetch: Fetch, reading: str, phrase: bool = True) -> list[Candidate]:
    """Search MusicBrainz for artists named *reading*, best match first.

    :param fetch: The MusicBrainz GET.
    :type fetch: Fetch
    :param reading: A reading of the title.
    :type reading: str
    :param phrase: Search for the words as a phrase (the default), or as
        separate words, which finds names the export lost a character from.
    :type phrase: bool
    :returns: The artists whose names match, exact matches first.
    :rtype: list[Candidate]
    """
    query = search_query(reading, phrase)
    if not query:
        return []
    data = fetch(search_url(query)) or {}
    candidates = []
    for artist in data.get("artists", []):
        ratio = _match_ratio(reading, artist)
        if ratio:
            mb_name = artist.get("name", "")
            candidates.append(
                Candidate(
                    id=artist["id"],
                    # Keep the reading when only an alias or sort name
                    # matched ("ADG7", not its Korean name).
                    name=(
                        mb_name
                        if fuzz.ratio(name_key(mb_name), name_key(reading))
                        >= NEAR_MATCH_RATIO
                        else reading
                    ),
                    disambiguation=artist.get("disambiguation", ""),
                    type=artist.get("type", ""),
                    ratio=ratio,
                )
            )
    candidates.sort(key=lambda c: -c.ratio)
    return candidates


def _fill_members(fetch: Fetch, candidate: Candidate) -> None:
    """Fetch *candidate*'s band members (and bands, for a person) from MusicBrainz.

    :param fetch: The MusicBrainz GET.
    :type fetch: Fetch
    :param candidate: The candidate to fill in.
    :type candidate: Candidate
    """
    data = fetch(f"{MUSICBRAINZ_API}/artist/{candidate.id}?inc=artist-rels&fmt=json") or {}
    for relation in data.get("relations", []):
        if relation.get("type") != "member of band" or "artist" not in relation:
            continue
        member = relation["artist"]
        for name in (member.get("name", ""), relation.get("target-credit", "")):
            if name:
                candidate.members.append(name)
                candidate.member_ids[name] = member.get("id", "")


def _fill_release_groups(fetch: Fetch, candidate: Candidate) -> None:
    """Fetch how many release groups *candidate* has.

    :param fetch: The MusicBrainz GET.
    :type fetch: Fetch
    :param candidate: The candidate to fill in.
    :type candidate: Candidate
    """
    data = fetch(f"{MUSICBRAINZ_API}/release-group?artist={candidate.id}&limit=1&fmt=json")
    candidate.release_groups = (data or {}).get("release-group-count", 0)


def _member_matches(member_readings: list[str], candidate: Candidate) -> str | None:
    """Return the candidate's member that one of *member_readings* names, if any.

    A full name must match a member's name. A single first name ("Tim")
    matches a member whose first name it is.

    :param member_readings: Readings of one member named in the title.
    :type member_readings: list[str]
    :param candidate: A candidate with its members filled in.
    :type candidate: Candidate
    :returns: The member's name as MusicBrainz spells it, or None.
    :rtype: str | None
    """
    for reading in member_readings:
        key = name_key(reading)
        for member in candidate.members:
            if " " in reading.strip():
                if fuzz.ratio(key, name_key(member)) >= NEAR_MATCH_RATIO:
                    return member
            elif member.split() and name_key(member.split()[0]) == key:
                return member
    return None


def identify(fetch: Fetch, parsed: ParsedTitle) -> Identity:
    """Work out which MusicBrainz artist a station ID title is most likely from.

    Tries every reading of the name and keeps the first with an exact match
    (or else the best near match). When several artists share the name, a
    named member picks the one they're in; failing that, the candidates are
    weighed by how many release groups each has.

    :param fetch: The MusicBrainz GET.
    :type fetch: Fetch
    :param parsed: The parsed title.
    :type parsed: ParsedTitle
    :returns: The identity.
    :rtype: Identity
    """
    chosen: tuple[str, list[Candidate]] | None = None
    for reading in parsed.names:
        candidates = search_candidates(fetch, reading)
        if candidates and candidates[0].ratio == 100:
            chosen = (reading, [c for c in candidates if c.ratio == 100])
            break
        if candidates and (chosen is None or candidates[0].ratio > chosen[1][0].ratio):
            chosen = (reading, candidates)
    for reading in parsed.names if chosen is None else []:
        # Searching the words separately finds names the export lost a
        # character from ("Adig?ry") or punctuated differently.
        candidates = search_candidates(fetch, reading, phrase=False)
        if candidates:
            chosen = (reading, candidates)
            break
    if chosen is None:
        name = parsed.names[0] if parsed.names else parsed.title
        return Identity(name=name, reasons=["no MusicBrainz match"])

    reading, candidates = chosen
    identity = Identity(
        name=reading, candidates=candidates, exact=candidates[0].ratio == 100
    )
    identity.reasons.append(
        f"{'exact' if identity.exact else 'near'} MusicBrainz match for {reading!r}"
        f" ({len(candidates)} candidate{'s' if len(candidates) != 1 else ''})"
    )
    checked = candidates[:MAX_CANDIDATES_CHECKED]

    if parsed.members:
        for candidate in checked:
            _fill_members(fetch, candidate)
        scores = {
            c.id: sum(1 for m in parsed.members if _member_matches(m, c)) for c in checked
        }
        best = max(checked, key=lambda c: scores[c.id])
        others = [scores[c.id] for c in checked if c.id != best.id]
        if scores[best.id] and (not others or scores[best.id] > max(others)):
            identity.candidates = [best] + [c for c in candidates if c.id != best.id]
            identity.musicbrainz_id = best.id
            identity.name = best.name
            identity.confidence = 0.97
            identity.member_confirmed = True
            identity.reasons.append("a named member is in this band")
            return identity

    best = candidates[0]
    if len(candidates) == 1:
        identity.confidence = 0.9 if identity.exact else 0.7
    else:
        for candidate in checked:
            _fill_release_groups(fetch, candidate)
        weights = {c.id: 1 + math.log1p(c.release_groups or 0) for c in checked}
        best = max(checked, key=lambda c: weights[c.id])
        share = weights[best.id] / sum(weights.values())
        identity.confidence = round((0.85 if identity.exact else 0.6) * share, 3)
        identity.candidates = [best] + [c for c in candidates if c.id != best.id]
        identity.reasons.append("several artists share the name; picked by release count")
    identity.musicbrainz_id = best.id
    identity.name = best.name
    return identity


def identify_aliases(
    fetch: Fetch, parsed: ParsedTitle, band: Identity
) -> list[tuple[str, Identity]]:
    """Work out the named members a spin could also match the station ID on.

    Only full names count. A member listed in the identified band's
    MusicBrainz members is taken from there. Otherwise the member must be a
    Person in a MusicBrainz search of their own.

    :param fetch: The MusicBrainz GET.
    :type fetch: Fetch
    :param parsed: The parsed title.
    :type parsed: ParsedTitle
    :param band: The band's identity.
    :type band: Identity
    :returns: Each alias's name and identity.
    :rtype: list[tuple[str, Identity]]
    """
    aliases = []
    best = band.candidates[0] if band.musicbrainz_id and band.candidates else None
    for member_readings in parsed.members:
        full_names = _full_names(member_readings)
        if not full_names:
            continue
        member = _member_matches(full_names, best) if best and best.members else None
        if member:
            alias = Identity(
                name=member,
                musicbrainz_id=best.member_ids.get(member, ""),
                confidence=0.95,
                exact=True,
                member_confirmed=True,
                reasons=[f"member of {best.name} in MusicBrainz"],
            )
            aliases.append((member, alias))
            continue
        for reading in full_names:
            people = [c for c in search_candidates(fetch, reading) if c.type == "Person"]
            exact = [c for c in people if c.ratio == 100]
            if not exact:
                continue
            alias = Identity(
                name=exact[0].name,
                candidates=exact,
                musicbrainz_id=exact[0].id,
                confidence=0.9 if len(exact) == 1 else round(0.85 / len(exact), 3),
                exact=True,
                reasons=[f"{len(exact)} person(s) named {reading!r} in MusicBrainz"],
            )
            aliases.append((exact[0].name, alias))
            break
    return aliases


def classify(parsed: ParsedTitle, identity: Identity) -> tuple[float, list[str]]:
    """Score how likely a station ID is from an artist rather than produced.

    Sums weighted title and MusicBrainz signals into a logit and returns its
    logistic, so 0.5 means no idea either way.

    :param parsed: The parsed title.
    :type parsed: ParsedTitle
    :param identity: Its MusicBrainz identity.
    :type identity: Identity
    :returns: The artist confidence (0 to 1) and the reasons behind it.
    :rtype: tuple[float, list[str]]
    """
    score = 0.0
    reasons = []
    if identity.musicbrainz_id:
        score += WEIGHT_EXACT_MATCH if identity.exact else WEIGHT_NEAR_MATCH
    else:
        score += WEIGHT_NO_MATCH
    if identity.member_confirmed:
        score += WEIGHT_MEMBER_CONFIRMED
    elif parsed.members:
        score += WEIGHT_MEMBER_NAMED
    if "Last, First" in parsed.artist_signals:
        score += WEIGHT_LAST_FIRST
        reasons.append("Last, First")
    for signal in parsed.produced_signals:
        score += (
            WEIGHT_MENTIONS_KALX if signal == "mentions KALX" else WEIGHT_PRODUCED_SIGNAL
        )
        reasons.append(signal)
    if len(name_key(identity.name)) and len(identity.name.split()) == 1:
        if len(identity.candidates) >= 3:
            score += WEIGHT_COMMON_WORD
            reasons.append("one word shared by several artists")
    if parsed.lost_character:
        reasons.append("the export lost a character")
    return round(1 / (1 + math.exp(-score)), 3), reasons


def _format_candidates(candidates: list[Candidate]) -> str:
    """Format candidates as `id|name|disambiguation` joined by `; `."""
    clean = [
        "|".join(
            s.replace("|", "/").replace(";", ",") for s in (c.id, c.name, c.disambiguation)
        )
        for c in candidates
    ]
    return "; ".join(clean)


def enrich_row(fetch: Fetch, row: dict) -> dict:
    """Return *row* with the enrichment columns filled in.

    The override columns are copied from *row* untouched.

    :param fetch: The MusicBrainz GET.
    :type fetch: Fetch
    :param row: One CSV row, with at least TITLE, LENGTH and Legal ID.
    :type row: dict
    :returns: The enriched row, with exactly OUTPUT_COLUMNS.
    :rtype: dict
    """
    parsed = parse_title(row["TITLE"])
    identity = identify(fetch, parsed)
    artist_confidence, reasons = classify(parsed, identity)
    aliases = identify_aliases(fetch, parsed, identity) if identity.musicbrainz_id else []
    alias_text = "; ".join(
        "|".join([
            name.replace("|", "/").replace(";", ","),
            alias.musicbrainz_id,
            f"{alias.confidence:.3f}",
            ",".join(c.id for c in alias.candidates),
        ])
        for name, alias in aliases
    )
    return {
        "TITLE": row["TITLE"],
        "LENGTH": row["LENGTH"],
        "Legal ID": row["Legal ID"],
        "artist_name": identity.name,
        "is_artist": "True" if artist_confidence >= 0.5 else "False",
        "artist_confidence": f"{artist_confidence:.3f}",
        "musicbrainz_id": identity.musicbrainz_id,
        "identity_confidence": f"{identity.confidence:.3f}",
        "candidates": _format_candidates(identity.candidates),
        "aliases": alias_text,
        "reasons": "; ".join(identity.reasons + reasons),
        "override_is_artist": row.get("override_is_artist", ""),
        "override_musicbrainz_id": row.get("override_musicbrainz_id", ""),
    }


def _full_names(member_readings: list[str]) -> list[str]:
    """Return the readings of a named member that are full names (two words or more)."""
    return [r for r in member_readings if len(r.split()) >= 2]


def prefetch_searches(client: MusicBrainzClient, searches: list[tuple[str, bool]]) -> None:
    """Run many artist searches in a few requests, by ORing them together.

    Each search not already cached is put in a batch of ``SEARCH_BATCH_SIZE``
    queries joined with OR. When MusicBrainz returns everything a batch found,
    each search's results are the batch's artists whose names match its
    reading (the only ones `search_candidates` keeps), and are cached under
    the search's own URL, so `search_candidates` never sends it. A batch that
    found more than ``SEARCH_BATCH_LIMIT`` artists is split in two and tried
    again; a single search that did keeps its first ``SEARCH_BATCH_LIMIT``.

    :param client: The MusicBrainz client.
    :type client: MusicBrainzClient
    :param searches: Each search's reading and whether it's a phrase search.
    :type searches: list[tuple[str, bool]]
    :raises MusicBrainzUnavailable: If MusicBrainz kept refusing a batch.
    """
    pending: dict[str, tuple[str, str]] = {}
    for reading, phrase in searches:
        query = search_query(reading, phrase)
        url = search_url(query)
        if query and url not in pending and not client.is_cached(url):
            pending[url] = (reading, query)
    if not pending:
        return
    items = [(url, reading, query) for url, (reading, query) in pending.items()]
    logger.info(
        "Batching %d uncached %s searches, up to %d to a request",
        len(items),
        "phrase" if searches[0][1] else "word",
        SEARCH_BATCH_SIZE,
    )
    for start in range(0, len(items), SEARCH_BATCH_SIZE):
        _search_batch(client, items[start : start + SEARCH_BATCH_SIZE])


def _search_batch(client: MusicBrainzClient, batch: list[tuple[str, str, str]]) -> None:
    """Run one batch of searches for `prefetch_searches`, splitting it if needed.

    :param client: The MusicBrainz client.
    :type client: MusicBrainzClient
    :param batch: Each search's own URL, reading and query.
    :type batch: list[tuple[str, str, str]]
    """
    query = " OR ".join(f"({q})" for _, _, q in batch) if len(batch) > 1 else batch[0][2]
    data = client.get(search_url(query, SEARCH_BATCH_LIMIT)) or {}
    artists = data.get("artists", [])
    if len(batch) > 1 and data.get("count", 0) > len(artists):
        logger.info(
            "MusicBrainz found %d artists for %d searches, more than it returns at"
            " once, so splitting them in two",
            data["count"],
            len(batch),
        )
        middle = len(batch) // 2
        _search_batch(client, batch[:middle])
        _search_batch(client, batch[middle:])
        return
    for url, reading, _ in batch:
        matches = [a for a in artists if _match_ratio(reading, a)]
        client.store_batched(url, {"count": len(matches), "artists": matches})


def prefetch_all_searches(client: MusicBrainzClient, rows: list[dict]) -> None:
    """Batch every search `enrich_row` could send for *rows*, before enriching.

    First the phrase searches for every reading of every title's name, and of
    every named member's full name. Then the word searches `identify` falls
    back to for titles whose phrase searches all found nothing.

    :param client: The MusicBrainz client.
    :type client: MusicBrainzClient
    :param rows: The CSV rows.
    :type rows: list[dict]
    :raises MusicBrainzUnavailable: If MusicBrainz kept refusing a batch.
    """
    parsed = [parse_title(row["TITLE"]) for row in rows]
    prefetch_searches(
        client,
        [(reading, True) for p in parsed for reading in p.names]
        + [(r, True) for p in parsed for m in p.members for r in _full_names(m)],
    )
    prefetch_searches(
        client,
        [
            (reading, False)
            for p in parsed
            if not any(search_candidates(client.get, r) for r in p.names)
            for reading in p.names
        ],
    )


def print_report(rows: list[dict]) -> None:
    """Print the confidence distributions and the least certain rows.

    :param rows: The enriched rows.
    :type rows: list[dict]
    """
    print(f"\n{len(rows)} recordings")
    for column in ("artist_confidence", "identity_confidence"):
        values = [float(r[column]) for r in rows]
        if column == "identity_confidence":
            values = [float(r[column]) for r in rows if r["is_artist"] == "True"]
            print(f"\n{column} (artists only, {len(values)}):")
        else:
            print(f"\n{column}:")
        for low in range(10):
            count = sum(
                1 for v in values if low / 10 <= v < (low + 1) / 10 or (low == 9 and v == 1)
            )
            print(
                f"  {low / 10:.1f}-{(low + 1) / 10:.1f}  {count:5}  {'#' * (count // 10)}"
            )
    unsure = sorted(rows, key=lambda r: abs(float(r["artist_confidence"]) - 0.5))[:40]
    print("\nLeast certain artist/produced calls:")
    for r in unsure:
        print(
            f"  {r['artist_confidence']}  {r['TITLE']}  ->  {r['artist_name']} "
            f" ({r['reasons']})"
        )


def main() -> None:
    """Parse arguments, enrich every row, write the output and print a report."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("input", type=Path, help="the export, or an earlier enriched CSV")
    parser.add_argument("output", type=Path, help="where to write the enriched CSV")
    parser.add_argument(
        "--cache",
        type=Path,
        default=Path("station-ids-cache.sqlite"),
        help="SQLite file caching MusicBrainz responses (default: %(default)s)",
    )
    parser.add_argument(
        "--contact",
        default=DEFAULT_CONTACT,
        help="URL or email for MusicBrainz's User-Agent (default: %(default)s)",
    )
    parser.add_argument("--log-file", type=Path, help="log to this file instead of stderr")
    parser.add_argument("-v", "--verbose", action="store_true", help="log every title")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        filename=args.log_file,
    )
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    with args.input.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    missing = [c for c in INPUT_COLUMNS if rows and c not in rows[0]]
    if missing:
        sys.exit(f"{args.input} has no {', '.join(missing)} column")

    try:
        client = MusicBrainzClient(args.cache, args.contact)
    except ValueError as error:
        sys.exit(str(error))
    print(f"User-Agent: {client.user_agent}", flush=True)

    def stop(error: Exception, where: str) -> NoReturn:
        """Exit with *error*, saying how to carry on."""
        sys.exit(
            f"{error}\nStopped {where}. Run the same command again to carry on:"
            f" everything fetched so far is cached in {args.cache}.\n{client.summary()}"
        )

    try:
        prefetch_all_searches(client, rows)
    except (MusicBrainzUnavailable, MusicBrainzRefusedUserAgent) as error:
        stop(error, "while batching searches")
    logger.info("Searches done, %s", client.summary())
    # (title index, time) at recent progress reports, for the time-left
    # estimate, so titles served quickly from the cache don't skew it.
    pace = deque([(0, time.monotonic())], maxlen=ETA_WINDOW_TITLES // 25 + 1)
    enriched = []
    for index, row in enumerate(rows, start=1):
        try:
            enriched.append(enrich_row(client.get, row))
        except (MusicBrainzUnavailable, MusicBrainzRefusedUserAgent) as error:
            stop(error, f"at title {index} of {len(rows)} ({row['TITLE']})")
        logger.debug("%s -> %s", row["TITLE"], enriched[-1]["artist_name"])
        if index % 25 == 0 or index == len(rows):
            pace.append((index, time.monotonic()))
            (first_index, first_time), (_, now) = pace[0], pace[-1]
            remaining = (now - first_time) / (index - first_index) * (len(rows) - index)
            logger.info(
                "%d/%d titles, about %d min left. %s",
                index,
                len(rows),
                remaining / 60,
                client.summary(),
            )

    with args.output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(enriched)
    print_report(enriched)
    print(f"\n{client.summary()}")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
