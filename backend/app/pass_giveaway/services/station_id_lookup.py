"""Look up station ID artist names on MusicBrainz.

Shared by the offline enrichment script (`backend/scripts/enrich_station_ids.py`)
and the server's nightly lookup (`station_id_import.look_up_pending`), which
each pass in their own `fetch`: the script's rate-limited SQLite-cached client,
or the server's `external_api_cache`.

`identify` finds the MusicBrainz artist a parsed title's name is (exact names
only, decision 24), `identify_aliases` the members a spin could also match on,
`classify` how likely the name is an artist rather than a produced ID, and
`split` whether a joined name is really several artists (decision 25). The
design is in docs/pass-giveaway/specs/station-id-spins/plan.md.
"""

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import quote

from rapidfuzz import fuzz

from app.pass_giveaway.services.station_id_titles import (
    ParsedTitle,
    name_key,
    name_parts,
)

MUSICBRAINZ_API = "https://musicbrainz.org/ws/2"

# A search's limit (MusicBrainz's default and maximum).
SEARCH_LIMIT = 25

# A MusicBrainz name at least this similar (rapidfuzz ratio of the two
# `name_key`s) to a reading, but not the same, is reported as a possible
# misspelling. It never counts as a match: "Eargasm" isn't Feargasm. Shorter
# keys are never reported, since one letter changes a short name.
NEAR_MATCH_RATIO = 90
NEAR_MATCH_MIN_LENGTH = 6

# At most this many same-named candidates get their members and release
# group counts fetched.
MAX_CANDIDATES_CHECKED = 6

# Artist confidence score weights, summed into a logit (see `classify`).
WEIGHT_EXACT_MATCH = 2.0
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


@dataclass
class Candidate:
    """A MusicBrainz artist whose name matches, or nearly matches, a reading.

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
    :ivar member_confirmed: Whether a named member picked the best candidate.
    :ivar reasons: How the identity was decided.
    :ivar misspelling: With no match, the closest near-matching artist, if any.
    """

    name: str
    candidates: list[Candidate] = field(default_factory=list)
    musicbrainz_id: str = ""
    confidence: float = 0.0
    member_confirmed: bool = False
    reasons: list[str] = field(default_factory=list)
    misspelling: Candidate | None = None


def _same_name(reading: str, other: str) -> bool:
    """Whether *other* is the same name as *reading*, compared by `name_key`.

    A character the export lost ("Adig�ry") stands for any one character, or
    none, since it may have been punctuation.

    :param reading: A reading of the title.
    :type reading: str
    :param other: A MusicBrainz name.
    :type other: str
    :rtype: bool
    """
    other_key = name_key(other)
    if not other_key:
        return False
    if "�" not in reading:
        return other_key == name_key(reading)
    pattern = ".?".join(re.escape(name_key(part)) for part in reading.split("�"))
    return re.fullmatch(pattern, other_key) is not None


def match_ratio(reading: str, artist: dict) -> float:
    """How closely a MusicBrainz search result's names match *reading*.

    :param reading: A reading of the title.
    :type reading: str
    :param artist: One artist from a MusicBrainz search.
    :type artist: dict
    :returns: 100 for the same name, else the best ratio over its name, sort
        name and aliases if it's a near match (a possible misspelling), or 0.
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
        if _same_name(reading, other):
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
    :returns: The artists whose names match, exact matches first, then near
        matches (possible misspellings), which never count as the artist.
    :rtype: list[Candidate]
    """
    query = search_query(reading, phrase)
    if not query:
        return []
    data = fetch(search_url(query)) or {}
    candidates = []
    for artist in data.get("artists", []):
        ratio = match_ratio(reading, artist)
        if ratio:
            mb_name = artist.get("name", "")
            candidates.append(
                Candidate(
                    id=artist["id"],
                    # Keep the reading when only an alias or sort name
                    # matched ("ADG7", not its Korean name).
                    name=(
                        mb_name if ratio < 100 or _same_name(reading, mb_name) else reading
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

    A full name must be a member's name. A single first name ("Tim")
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
                if _same_name(reading, member):
                    return member
            elif member.split() and name_key(member.split()[0]) == key:
                return member
    return None


def identify(fetch: Fetch, parsed: ParsedTitle) -> Identity:
    """Work out which MusicBrainz artist a station ID title is most likely from.

    Tries every reading of the name and keeps the first with an exact match.
    With none, the closest near match is kept as a possible misspelling, but
    there's no identity. When several artists share the name, a named member
    picks the one they're in; failing that, the candidates are weighed by how
    many release groups each has.

    :param fetch: The MusicBrainz GET.
    :type fetch: Fetch
    :param parsed: The parsed title.
    :type parsed: ParsedTitle
    :returns: The identity.
    :rtype: Identity
    """
    chosen: tuple[str, list[Candidate]] | None = None
    near: Candidate | None = None

    def look(reading: str, phrase: bool) -> bool:
        """Search *reading*, keeping its exact matches or its nearest miss."""
        nonlocal chosen, near
        candidates = search_candidates(fetch, reading, phrase)
        exact = [c for c in candidates if c.ratio == 100]
        if exact:
            chosen = (reading, exact)
            return True
        if candidates and (near is None or candidates[0].ratio > near.ratio):
            near = candidates[0]
        return False

    for reading in parsed.names:
        if look(reading, phrase=True):
            break
    else:
        # Searching the words separately finds names the export lost a
        # character from ("Adig?ry") or punctuated differently.
        for reading in parsed.names:
            if look(reading, phrase=False):
                break
    if chosen is None:
        name = parsed.names[0] if parsed.names else parsed.title
        reasons = ["no MusicBrainz match"]
        if near:
            reasons.append(f"possibly a misspelling of {near.name!r}")
        return Identity(name=name, reasons=reasons, misspelling=near)

    reading, candidates = chosen
    identity = Identity(name=reading, candidates=candidates)
    identity.reasons.append(
        f"exact MusicBrainz match for {reading!r}"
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
        identity.confidence = 0.9
    else:
        for candidate in checked:
            _fill_release_groups(fetch, candidate)
        weights = {c.id: 1 + math.log1p(c.release_groups or 0) for c in checked}
        best = max(checked, key=lambda c: weights[c.id])
        share = weights[best.id] / sum(weights.values())
        identity.confidence = round(0.85 * share, 3)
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
        member_names = full_names(member_readings)
        if not member_names:
            continue
        member = _member_matches(member_names, best) if best and best.members else None
        if member:
            alias = Identity(
                name=member,
                musicbrainz_id=best.member_ids.get(member, ""),
                confidence=0.95,
                member_confirmed=True,
                reasons=[f"member of {best.name} in MusicBrainz"],
            )
            aliases.append((member, alias))
            continue
        for reading in member_names:
            people = [c for c in search_candidates(fetch, reading) if c.type == "Person"]
            exact = [c for c in people if c.ratio == 100]
            if not exact:
                continue
            alias = Identity(
                name=exact[0].name,
                candidates=exact,
                musicbrainz_id=exact[0].id,
                confidence=0.9 if len(exact) == 1 else round(0.85 / len(exact), 3),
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
        score += WEIGHT_EXACT_MATCH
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


def format_candidates(candidates: list[Candidate]) -> str:
    """Format candidates as `id|name|disambiguation` joined by `; `."""
    clean = [
        "|".join(
            s.replace("|", "/").replace(";", ",") for s in (c.id, c.name, c.disambiguation)
        )
        for c in candidates
    ]
    return "; ".join(clean)


def full_names(member_readings: list[str]) -> list[str]:
    """Return the readings of a named member that are full names (two words or more)."""
    return [r for r in member_readings if len(r.split()) >= 2]


def split(fetch: Fetch, name: str) -> list[str] | None:
    """Whether a joined name is several artists, and if so their names.

    Only call this once the whole name has no exact match ("Tegan & Sara" is
    one act). The name splits when every part is exactly a MusicBrainz artist
    and no part is a one-word name several artists share, which would match
    by chance ("Sick And Tired" isn't "Sick" and "Tired").

    :param fetch: The MusicBrainz GET.
    :type fetch: Fetch
    :param name: A reading of the name ("Ian Carr & Karen Tweed").
    :type name: str
    :returns: Each part's name as found (MusicBrainz's spelling when its own
        name matched), or None if the name doesn't split.
    :rtype: list[str] | None
    """
    parts = name_parts(name)
    if not parts:
        return None
    names = []
    for readings in parts:
        identity = identify(fetch, ParsedTitle(title=name, names=readings))
        if not identity.musicbrainz_id:
            return None
        if len(identity.name.split()) == 1 and len(identity.candidates) >= 3:
            return None
        names.append(identity.name)
    return names
