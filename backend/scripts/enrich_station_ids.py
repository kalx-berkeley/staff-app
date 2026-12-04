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
not the server. MusicBrainz allows about one request per second, so a first
run over ~2,250 recordings takes one to two hours. Every response is cached
in a SQLite file (``--cache``), so the script can be stopped and started
again, and a re-run only fetches names it hasn't seen.

Run from backend/ with the backend virtualenv:

    venv/bin/python scripts/enrich_station_ids.py export.csv enriched.csv
    venv/bin/python scripts/enrich_station_ids.py enriched.csv enriched-2.csv -v

The design is in docs/pass-giveaway/specs/station-id-spins/plan.md.
"""

import argparse
import csv
import json
import logging
import math
import re
import sqlite3
import sys
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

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

# The contact the app already gives MusicBrainz (settings.api_contact_url).
DEFAULT_CONTACT = "https://cs.cementhorizon.com/contact/"

# MusicBrainz allows about one request per second per client.
REQUEST_INTERVAL_SECONDS = 1.1

# When MusicBrainz is busy (a 429 or 5xx) or can't be reached, space every
# request at least this far apart, doubling the spacing after each failure up
# to the cap. Each success shrinks it by RECOVERY_FACTOR, back down to
# REQUEST_INTERVAL_SECONDS. One URL that fails this many tries in a row stops
# the run (about ten minutes of waiting).
RETRY_FIRST_WAIT_SECONDS = 5
RETRY_MAX_WAIT_SECONDS = 120
RECOVERY_FACTOR = 0.8
MAX_ATTEMPTS = 10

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


class MusicBrainzClient:
    """A rate-limited MusicBrainz GET with every response cached in SQLite.

    :param cache_path: The SQLite file to cache responses in.
    :type cache_path: Path
    :param contact: A URL or email for MusicBrainz's User-Agent rules.
    :type contact: str
    """

    def __init__(self, cache_path: Path, contact: str) -> None:
        self._db = sqlite3.connect(cache_path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS responses"
            " (url TEXT PRIMARY KEY, status INTEGER, body TEXT, fetched_at REAL)"
        )
        self._client = httpx.Client(
            timeout=30.0,
            headers={
                "User-Agent": f"kalx-station-id-enrichment/1.0 ({contact})",
                "Accept": "application/json",
            },
        )
        self._last_request = 0.0
        self._interval = REQUEST_INTERVAL_SECONDS
        self.network_requests = 0

    def get(self, url: str) -> dict | None:
        """Return the JSON at *url*, or None for a 404, from the cache if there.

        Retries 429s and 503s (MusicBrainz's rate limiting), other 5xx
        server errors and network errors. Each failure doubles the spacing
        between all later requests (or sets it to Retry-After, if longer),
        and each success shrinks it again, so a struggling MusicBrainz gets
        a slower pace rather than one pause per URL. Gives up after
        ``MAX_ATTEMPTS`` tries of one URL.

        :param url: The full MusicBrainz URL.
        :type url: str
        :returns: The parsed JSON, or None if MusicBrainz has no such thing.
        :rtype: dict | None
        :raises MusicBrainzUnavailable: If every try failed.
        """
        row = self._db.execute(
            "SELECT status, body FROM responses WHERE url = ?", (url,)
        ).fetchone()
        if row is not None:
            return json.loads(row[1]) if row[0] == 200 else None

        for attempt in range(MAX_ATTEMPTS):
            wait = self._last_request + self._interval - time.monotonic()
            if attempt:
                logger.info(
                    "Waiting %d s before try %d of %d",
                    max(wait, 0),
                    attempt + 1,
                    MAX_ATTEMPTS,
                )
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            self.network_requests += 1
            try:
                response = self._client.get(url)
            except httpx.TransportError as error:
                logger.info("Couldn't reach MusicBrainz (%s)", error)
                self._slow_down(0)
                continue
            if response.status_code == 429 or response.status_code >= 500:
                logger.info("MusicBrainz is busy (%s)", response.status_code)
                header = response.headers.get("Retry-After", "")
                self._slow_down(int(header) if header.isdigit() else 0)
                continue
            if response.status_code not in (200, 404):
                response.raise_for_status()
            self._speed_up()
            self._db.execute(
                "INSERT OR REPLACE INTO responses VALUES (?, ?, ?, ?)",
                (url, response.status_code, response.text, time.time()),
            )
            self._db.commit()
            return response.json() if response.status_code == 200 else None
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
    if phrase:
        words = _LUCENE_SPECIAL.sub(" ", reading).split()
        query = f'"{" ".join(words)}"'
    else:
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
        query = " AND ".join(words)
    if not words:
        return []
    url = f"{MUSICBRAINZ_API}/artist/?query={quote(query)}&limit=25&fmt=json"
    data = fetch(url) or {}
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
        full_names = [r for r in member_readings if len(r.split()) >= 2]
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

    client = MusicBrainzClient(args.cache, args.contact)
    # (title index, time) at recent progress reports, for the time-left
    # estimate, so titles served quickly from the cache don't skew it.
    pace = deque([(0, time.monotonic())], maxlen=ETA_WINDOW_TITLES // 25 + 1)
    enriched = []
    for index, row in enumerate(rows, start=1):
        try:
            enriched.append(enrich_row(client.get, row))
        except MusicBrainzUnavailable as error:
            sys.exit(
                f"{error}\nStopped at title {index} of {len(rows)} ({row['TITLE']})."
                " Run the same command again to carry on: everything fetched so far"
                f" is cached in {args.cache}."
            )
        logger.debug("%s -> %s", row["TITLE"], enriched[-1]["artist_name"])
        if index % 25 == 0 or index == len(rows):
            pace.append((index, time.monotonic()))
            (first_index, first_time), (_, now) = pace[0], pace[-1]
            remaining = (now - first_time) / (index - first_index) * (len(rows) - index)
            logger.info(
                "%d/%d titles, %d MusicBrainz requests, about %d min left",
                index,
                len(rows),
                client.network_requests,
                remaining / 60,
            )

    with args.output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(enriched)
    print_report(enriched)
    print(f"\nWrote {args.output}")


if __name__ == "__main__":
    main()
