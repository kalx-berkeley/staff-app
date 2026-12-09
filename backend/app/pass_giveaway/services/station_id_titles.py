"""Turn station ID recording titles into the artist names they might be from.

DAD names station ID recordings by hand, so one artist's
recordings look like "COLA (Tim)", "Dal Forno, Carla", "Allah-Las (with
music)" or "Dead Milkmen Legal ID", while produced IDs look like "Relax, It's
KALX" or "KALX Word 20 Flibbertigibbet". `parse_title` strips the variant
notes, pulls out band members and flips "Last, First", and returns every
plausible reading of the name (`ParsedTitle.names`), most likely first, for
the enrichment script (`backend/scripts/enrich_station_ids.py`) to check
against MusicBrainz. It also returns the title-only signals for and against
the title being an artist at all.

`name_parts` splits a name joined by "&", "and", "/", "x", "vs" or "+" into
the artists it might be ("Ian Carr & Karen Tweed"); the lookup decides
whether it really is several artists (decision 25). `name_key` is the
comparison form of a name, shared with the spin matching (see
docs/pass-giveaway/specs/station-id-spins/plan.md).
"""

import re
import unicodedata
from dataclasses import dataclass, field

# The character the export left where it lost one (for example "Adig�ry").
LOST_CHARACTER = "�"

# Words that only describe which version of a recording this is. A
# parenthetical, or a run of trailing words, made only of these is dropped.
_VARIANT_WORDS = {
    "with",
    "w",
    "w/",
    "w-",
    "music",
    "no",
    "voice",
    "vox",
    "only",
    "short",
    "long",
    "version",
    "vers",
    "alternate",
    "alt",
    "tune",
    "kalx",
    "legal",
    "non",
    "nonlegal",
    "non-legal",
    "lid",
    "nlid",
    "id",
    "mix",
    "new",
    "orig",
    "original",
    "and",
    "&",
    "-",
    "english",
    "french",
    "spanish",
    "polish",
    "swedish",
    "italian",
    "german",
    "portuguese",
    "japanese",
    "chinese",
    "korean",
    "hindi",
    "arabic",
    "hebrew",
    "russian",
    "dutch",
    "danish",
    "norwegian",
    "finnish",
    "turkish",
    "greek",
    "czech",
    "ukrainian",
    "swahili",
    "tagalog",
    "vietnamese",
    "drums",
    "intro",
    "edit",
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "sept",
    "oct",
    "nov",
    "dec",
}

# Trailing words that mark a recording's version rather than its artist, as
# in "Dead Milkmen Legal ID", "Hoquinai TUNE", "Yelle French ID" or "Dakh
# Daughters 1". Stripped repeatedly from the end of the name. With no
# separator, the word has to start with a capital or a digit, so "ToddiesTune"
# loses "Tune" but "Rancid", "Squid" and "David" keep their "id".
_TRAILING_VARIANT = re.compile(r"""(?ix)
    (?:[\s\-_]+|(?<=[a-z])(?-i:(?=[A-Z0-9])))   # a separator, or a capital after lowercase
    (?:
        (?:kalx\s+)?tune
      | (?:kalx\s+)?song
      | (?:non[\s\-]?)?legal(?:\s+id)?
      | n?lid
      | singing\s+id
      | (?:english|french|spanish|polish|swedish)\s+id
      | id
      | version\s*\d+
      | (?:19|20)\d\d
      | \d{1,2}
    )
    \s*$
    """)

# What joins several artists' names in one title: "Ian Carr & Karen Tweed",
# "Brijean and Dougie Stu", "Lol x Budgie", "Horrible/Adorable".
_JOINER = re.compile(r"\s+(?:&|and|x|vs\.?|\+)\s+|\s*/\s*", re.IGNORECASE)

# Bracketed notes: "(Tim)", "[no music]", "( "terrific" with music )".
_BRACKETED = re.compile(r"\s*[(\[]([^()\[\]]*)[)\]]\s*")

# "Band - Member" or "Band -Member", with at least a space before the dash.
_SPACED_DASH = re.compile(r"\s+-\s*|\s*-\s+")

# "Young Fathers-Alloysious", "SilverJews-ChrisStroffol": a hyphen between a
# lowercase letter and a capital, which a hyphenated band name ("Sleater-Kinney",
# "A-WA", "Tune-Yards") can also have, so it's only an extra reading.
_TIGHT_DASH = re.compile(r"(?<=[a-z])-(?=[A-Z])")

# A run-together name: "BlitzenTrapper", "SharkAlleyHobos".
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z])(?=[A-Z][a-z])")

# Names with a capital inside them that are spelled that way ("McDonald",
# "DeLaPrade", "LaBarbara"), so they aren't run-together words.
_INNER_CAPITAL_PREFIXES = ("Mc", "Mac", "De", "La", "Le", "Di", "Da", "Van", "Von", "O'")

# Small words a name can have in lowercase ("Pedro the Lion", "Camilo y los
# Robot Ninjas"). More lowercase words than this makes a title read as a
# sentence.
_NAME_LOWERCASE_WORDS = {
    "a",
    "an",
    "and",
    "at",
    "by",
    "de",
    "del",
    "der",
    "des",
    "di",
    "do",
    "du",
    "el",
    "for",
    "from",
    "in",
    "is",
    "la",
    "las",
    "le",
    "les",
    "los",
    "of",
    "on",
    "the",
    "to",
    "van",
    "von",
    "with",
    "y",
}

# What a produced (not artist) station ID's title tends to contain, with the
# reason recorded for each.
_PRODUCED_PATTERNS = (
    (re.compile(r"(?i)\bkalx\b|apokalx|\bkalx"), "mentions KALX"),
    (re.compile(r"90\.7"), "mentions 90.7"),
    (re.compile(r"(?i)\bradio\b"), "mentions radio"),
    (re.compile(r"(?i)\bstation\b"), "mentions station"),
    (re.compile(r"(?i)jingle"), "jingle"),
    (re.compile(r"(?i)\bcaller\b"), "caller"),
    (re.compile(r"(?i)\bpromo\b|\bpsa\b"), "promo"),
    (re.compile(r"(?i)\blisteners?\b"), "mentions listeners"),
    (re.compile(r"(?i)\bdj'?s\b|\bdj training\b"), "mentions DJs"),
    (re.compile(r"(?i)\bcartoon\b"), "cartoon"),
    (re.compile(r"(?i)\bshort id\b"), "short ID"),
    (re.compile(r"(?i)\bsnl\b|\banniv"), "anniversary"),
    (
        re.compile(r"(?i)^(?:bush|obama|romney|mccain|palin|reagan|trump)\b"),
        "political clip",
    ),
    (re.compile(r"(?i)\bdefective cart\b"), "cart note"),
)

# Contractions that make a title read as a sentence ("Relax, It's KALX").
_CONTRACTION = re.compile(
    r"(?i)\b(?:it's|its|you're|youre|don't|dont|can't|cant|i'm|i like|that's|"
    r"we're|let's|let|you|your|i)\b"
)

# Bracketed notes that are about the recording, not who is in it.
_NOTE_WORDS = {
    "author",
    "poet",
    "cartoon",
    "shout",
    "out",
    "parody",
    "chant",
    "song",
    "singing",
    "sung",
    "spacey",
    "distorted",
    "backward",
    "soundcheck",
    "smell",
    "laugh",
    "goofy",
    "presents",
    "the",
    "movie",
    "computer",
    "musician",
    "dude",
    "ca",
    "bashing",
    "calif",
    "mix1",
}


@dataclass
class ParsedTitle:
    """What a station ID title says about the artist it might be from.

    :ivar title: The title as exported.
    :ivar names: Readings of the artist's name, most likely first.
    :ivar members: Readings of each band member named in the title. Each entry
        is one member, as a list of readings ("Gill, Andy" gives "Andy Gill"
        and, in case it's two first names, nothing else); single first names
        such as "Tim" are included, since they still help pick the right band.
    :ivar notes: Bracketed or dashed text that isn't a variant note or a member.
    :ivar artist_signals: Title-only reasons it looks like an artist.
    :ivar produced_signals: Title-only reasons it looks like a produced ID.
    :ivar lost_character: Whether the export lost a character from the title.
    """

    title: str
    names: list[str] = field(default_factory=list)
    members: list[list[str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    artist_signals: list[str] = field(default_factory=list)
    produced_signals: list[str] = field(default_factory=list)
    lost_character: bool = False


def name_key(name: str) -> str:
    """Return the form of *name* used to compare artist names.

    Lowercase, with accents, punctuation, spaces and a leading "the" removed,
    and "&" read as "and", so "The Fresh & Onlys" and "Fresh and Onlys"
    compare equal, as do "BlitzenTrapper" and "Blitzen Trapper".

    :param name: An artist name.
    :type name: str
    :returns: The comparison key.
    :rtype: str
    """
    text = unicodedata.normalize("NFKD", name)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"^\s*the\s+|,\s*the\s*$", "", text.replace("&", " and "))
    return re.sub(r"[^a-z0-9]", "", text)


def _flip_last_first(text: str) -> str | None:
    """Return "First Last" for a "Last, First" name, or None if it isn't one.

    Handles messy spacing ("Watt,Mike", "McDonald ,Country Joe"), a trailing
    "The" ("Bongos,The", "Carroll Band, The Jim"), and a "Last, First & Other"
    collaboration ("Adigéry, Charlotte & Bolis Pupul").

    :param text: A name with no bracketed notes.
    :type text: str
    :returns: The flipped name, or None.
    :rtype: str | None
    """
    head, sep, rest = text.partition(" & ")
    if head.count(",") != 1 or re.search(r"\d,\d", head):
        return None
    last, first = (part.strip() for part in head.split(","))
    if not last or not first or len(last.split()) > 4 or len(first.split()) > 3:
        return None
    if first.lower() == "the":
        flipped = f"The {last}"
    elif first.lower().startswith("the "):
        flipped = f"The {first[4:]} {last}"
    else:
        flipped = f"{first} {last}"
    if sep:
        flipped_rest = _flip_last_first(rest) or rest
        flipped = f"{flipped} & {flipped_rest}"
    return flipped


def _member_readings(text: str) -> list[list[str]]:
    """Split a bracketed or dashed member note into the members it names.

    "Shana & Audrey" names two members, "Gill, Andy" one ("Andy Gill"), and
    "Dicey, Sean; Crocker, Jay" two. Two single words around a comma ("Daniel,
    Britt") could be either, so both readings are returned.

    :param text: The note's text.
    :type text: str
    :returns: One list of readings per member.
    :rtype: list[list[str]]
    """
    members: list[list[str]] = []
    for group in re.split(r"\s*;\s*", text):
        people = re.split(r"\s+(?:&|and)\s+", group.strip())
        if len(people) >= 2 and all(person.count(",") == 1 for person in people):
            # "Mozgawa, Stella & Wayman, Theresa": several "Last, First" names.
            for person in people:
                last, first = (part.strip() for part in person.split(","))
                members.append([f"{first} {last}"])
            continue
        parts = [p.strip() for p in re.split(r"\s*,\s*", group) if p.strip()]
        if len(parts) == 2 and " & " not in group and " and " not in group:
            flipped = f"{parts[1]} {parts[0]}"
            single_words = len(parts[0].split()) == 1 and len(parts[1].split()) == 1
            if single_words and ";" not in text:
                # "Gill, Andy" or "Daniel, Britt": one member or two.
                members.append([flipped])
                members.extend([[p] for p in parts])
            else:
                members.append([flipped])
            continue
        for part in parts:
            for person in re.split(r"\s+(?:&|and)\s+", part):
                if person:
                    members.append([person])
    return members


def _looks_like_people(text: str) -> bool:
    """Whether a note reads as people's names ("Tim", "Shana & Audrey").

    :param text: The note's text.
    :type text: str
    :returns: True if every word is capitalized and none is a note word.
    :rtype: bool
    """
    words = re.findall(r"[^\s,;&]+", text)
    if not words or len(words) > 12:
        return False
    for word in words:
        bare = word.strip(".'\"!?")
        if not bare or bare.lower() in ("and",):
            continue
        if bare.lower() in _NOTE_WORDS or bare.lower() in _VARIANT_WORDS:
            return False
        if not bare[0].isupper():
            return False
    return True


def _is_variant_note(text: str) -> bool:
    """Whether a note only describes the recording's version ("with music").

    :param text: The note's text.
    :type text: str
    :returns: True if every word is a variant word, a number or a year.
    :rtype: bool
    """
    words = re.findall(r"[a-z0-9/&\-]+", text.lower().replace('"', " "))
    if not words:
        return True
    return all(
        w in _VARIANT_WORDS or w.isdigit() or re.fullmatch(r"v\d+", w) for w in words
    )


def _strip_trailing_variants(text: str) -> str:
    """Remove trailing version words ("Legal ID", "TUNE", "2") from a name.

    :param text: A name.
    :type text: str
    :returns: The name without them, never empty.
    :rtype: str
    """
    while True:
        stripped = _TRAILING_VARIANT.sub("", text).strip(" -_.")
        if stripped == text or not stripped:
            return text
        text = stripped


def _split_camel(text: str) -> str:
    """Split run-together words ("BlitzenTrapper" to "Blitzen Trapper").

    :param text: A name.
    :type text: str
    :returns: The name with spaces added between run-together words.
    :rtype: str
    """
    words = []
    for word in text.split():
        if any(word.startswith(p) and len(word) > len(p) for p in _INNER_CAPITAL_PREFIXES):
            head, tail = word[:3], word[3:]
            words.append(head + _CAMEL_BOUNDARY.sub(" ", tail))
        else:
            words.append(_CAMEL_BOUNDARY.sub(" ", word))
    return " ".join(words)


def _sentence_signals(text: str) -> list[str]:
    """Return reasons *text* reads as a sentence rather than a name.

    :param text: The name part of a title.
    :type text: str
    :returns: The reasons, if any.
    :rtype: list[str]
    """
    reasons = []
    words = text.split()
    lowercase = [
        w
        for w in words
        if w[:1].islower() and w.lower().strip(".,") not in _NAME_LOWERCASE_WORDS
    ]
    if len(lowercase) >= 2:
        reasons.append("several lowercase words")
    if len(words) >= 6:
        reasons.append("six or more words")
    if re.search(r"[?!]", text):
        reasons.append("punctuated like a sentence")
    if _CONTRACTION.search(text):
        reasons.append("reads like a sentence")
    return reasons


def _add(readings: list[str], name: str) -> None:
    """Append *name* to *readings* unless the same reading is already there.

    Readings with the same `name_key` but different spacing are both kept,
    since MusicBrainz searches "BlitzenTrapper" and "Blitzen Trapper"
    differently.
    """
    name = re.sub(r"\s+", " ", name).strip(" -_.,")
    if name and all(r.lower() != name.lower() for r in readings):
        readings.append(name)


def name_parts(name: str) -> list[list[str]]:
    """Split a joined name into the readings of each artist it might be.

    "Ian Carr & Karen Tweed" gives ``[["Ian Carr"], ["Karen Tweed"]]`` and
    "WrecklessEric & AmyRigby" gives each part its run-together reading too.
    Whether the name really is several artists is for the lookup to decide,
    since "Tegan & Sara" and "Frankie and the Witch Fingers" are one act.

    :param name: A reading of an artist's name.
    :type name: str
    :returns: One list of readings per part, or ``[]`` if the name isn't
        joined (or a part would be empty).
    :rtype: list[list[str]]
    """
    parts = [p.strip(" -_.,") for p in _JOINER.split(name)]
    if len(parts) < 2 or not all(parts):
        return []
    result = []
    for part in parts:
        readings: list[str] = []
        _add(readings, part)
        _add(readings, _split_camel(part))
        result.append(readings)
    return result


def parse_title(title: str) -> ParsedTitle:
    """Work out the artist names a station ID title might mean.

    :param title: The recording title as exported.
    :type title: str
    :returns: The readings and title-only signals.
    :rtype: ParsedTitle
    """
    parsed = ParsedTitle(title=title, lost_character=LOST_CHARACTER in title)
    text = re.sub(r"^\s*\*+\s*", "", title).replace("_", " ").strip()
    text = re.sub(r"\s+", " ", text)

    # Bracketed notes: drop version notes, keep members and other notes.
    for note in _BRACKETED.findall(text):
        note = note.strip().strip('"').strip()
        if _is_variant_note(note):
            continue
        if _looks_like_people(note):
            parsed.members.extend(_member_readings(note))
        else:
            parsed.notes.append(note)
    base = _BRACKETED.sub(" ", text).strip()
    base = re.sub(r"[\"]", "", base).strip()

    for pattern, reason in _PRODUCED_PATTERNS:
        if pattern.search(base) and reason not in parsed.produced_signals:
            parsed.produced_signals.append(reason)

    base = _strip_trailing_variants(base)
    readings: list[str] = []

    # "Band - Member" or "Band - Song".
    dashed = _SPACED_DASH.split(base, maxsplit=1)
    if len(dashed) == 2 and dashed[0] and dashed[1]:
        left, right = (_strip_trailing_variants(p.strip()) for p in dashed)
        right_is_variant = _is_variant_note(right)
        if right_is_variant:
            base = left
        elif _flip_last_first(left) and _flip_last_first(right):
            # "Amendola, Scott - Blades, Will": two people, not a band and
            # its member.
            base = f"{left} & {right}"
        elif _looks_like_people(right) or _flip_last_first(right):
            flipped = _flip_last_first(right)
            parsed.members.append([flipped] if flipped else [right])
            base = left
        else:
            parsed.notes.append(right)
            _add(readings, base)
            base = left

    flipped = _flip_last_first(base)
    if flipped:
        parsed.artist_signals.append("Last, First")
        _add(readings, flipped)
    _add(readings, base)

    for reading in list(readings):
        tight = _TIGHT_DASH.split(reading, maxsplit=1)
        if len(tight) == 2 and not _is_variant_note(tight[1]):
            _add(readings, tight[0])
            parsed.members.append([_split_camel(tight[1])])
        camel = _split_camel(reading)
        if camel != reading:
            _add(readings, camel)

    # A trailing number may be part of the name ("Spot 1019", "ADG7") rather
    # than a take number ("Dead Milkmen 2"), so the reading with it is tried
    # first; MusicBrainz decides.
    unstripped = re.sub(r"\s+", " ", _BRACKETED.sub(" ", text)).strip()
    numbered = re.fullmatch(r"(.*?)[\s\-]*\d+", unstripped)
    if numbered and readings and name_key(numbered.group(1)) == name_key(readings[0]):
        readings.insert(0, unstripped)

    parsed.names = readings
    parsed.members = [m for m in parsed.members if m]

    if parsed.members:
        parsed.artist_signals.append("names a member")
    primary = readings[0] if readings else base
    for reason in _sentence_signals(primary):
        parsed.produced_signals.append(reason)
    return parsed
