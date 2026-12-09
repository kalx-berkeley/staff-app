"""Tests for reading artist names out of station ID recording titles."""

import pytest

from app.pass_giveaway.services.station_id_titles import name_key, name_parts, parse_title


@pytest.mark.parametrize(
    "title, first_reading",
    [
        ("*** ChatPile", "ChatPile"),
        ("*** Dal Forno, Carla", "Carla Dal Forno"),
        ("Watt,Mike", "Mike Watt"),
        ("McDonald ,Country Joe (Heaven on Earth)", "Country Joe McDonald"),
        ("Bongos,The", "The Bongos"),
        ("Carroll Band, The Jim", "The Jim Carroll Band"),
        ("Allah-Las (with music)", "Allah-Las"),
        ("Reid, Junior (vox only)", "Junior Reid"),
        ("Amendola, Scott - Blades, Will [no music]", "Scott Amendola & Will Blades"),
        ("Dead Milkmen Legal ID", "Dead Milkmen"),
        ("Hoquinai TUNE", "Hoquinai"),
        ("Hot ToddiesTune", "Hot Toddies"),
        ("Rancid (Tim)", "Rancid"),
        ("Squid (Ollie Judge)", "Squid"),
        ("Plaid (with The Bee)", "Plaid"),
        ("Go Get Laid", "Go Get Laid"),
        ("Cassidy, David", "David Cassidy"),
        ("Sonne, Astrid", "Astrid Sonne"),
        ("Vicious, Sid", "Sid Vicious"),
        ("Neptune", "Neptune"),
        ("Bacon,Annie KALX Tune", "Annie Bacon"),
        ("Yelle French ID", "Yelle"),
        ("Amyl and the Sniffers (Amy) 2024 Non-Legal ID", "Amyl and the Sniffers"),
        ("Kilbey, Steve (The Church) Version 1", "Steve Kilbey"),
        ('Pop Will Eat Itself ( "terrific" with music  )', "Pop Will Eat Itself"),
    ],
)
def test_first_reading(title: str, first_reading: str) -> None:
    """The most likely reading strips variant notes and flips Last, First."""
    assert parse_title(title).names[0] == first_reading


@pytest.mark.parametrize(
    "title, reading",
    [
        ("BlitzenTrapper", "Blitzen Trapper"),
        ("Dead Milkmen 2", "Dead Milkmen"),
        ("Young Fathers-Alloysious", "Young Fathers"),
    ],
)
def test_other_readings(title: str, reading: str) -> None:
    """Run-together words, take numbers, tight dashes and duos get extra readings."""
    assert reading in parse_title(title).names


def test_trailing_number_reading_comes_first() -> None:
    """A number that may be part of the name is tried before the name without it."""
    assert parse_title("Spot 1019").names[0] == "Spot 1019"
    assert parse_title("ADG7").names[:2] == ["ADG7", "ADG"]


@pytest.mark.parametrize(
    "title, members",
    [
        ("*** COLA (Tim)", [["Tim"]]),
        ("La Luz (Shana & Audrey)", [["Shana"], ["Audrey"]]),
        ("Ride (Andy Bell)", [["Andy Bell"]]),
        ("A Place to Bury Strangers - Oliver Ackerman", [["Oliver Ackerman"]]),
        ("PUP (Sladkowski, Steve)", [["Steve Sladkowski"], ["Sladkowski"], ["Steve"]]),
        ("JOYFULTALK (Dicey, Sean; Crocker, Jay)", [["Sean Dicey"], ["Jay Crocker"]]),
        (
            "Warpaint (Mozgawa, Stella & Wayman, Theresa)",
            [["Stella Mozgawa"], ["Theresa Wayman"]],
        ),
    ],
)
def test_members(title: str, members: list[list[str]]) -> None:
    """Members are pulled out of brackets and dashes."""
    parsed = parse_title(title)
    assert parsed.members == members
    assert "names a member" in parsed.artist_signals


@pytest.mark.parametrize(
    "title, note",
    [
        ("Allison, Aimee (Author) 1", "Author"),
        ("Lumps 2 (Cartoon)", "Cartoon"),
        ("Bill McKibben (Global Warming Dude)", "Global Warming Dude"),
    ],
)
def test_notes_are_not_members(title: str, note: str) -> None:
    """Bracketed descriptions are kept as notes, not members."""
    parsed = parse_title(title)
    assert note in parsed.notes
    assert parsed.members == []


@pytest.mark.parametrize(
    "title, signal",
    [
        ("Relax, It's KALX", "mentions KALX"),
        ("Easy Punk 90.7", "mentions 90.7"),
        ("Accordion Babes Jingle", "jingle"),
        ("New York Caller 2", "caller"),
        ("Bush: Deep Concern", "political clip"),
        ("In case you were wondering", "several lowercase words"),
        ("Can KALX Come Out And Play?", "punctuated like a sentence"),
    ],
)
def test_produced_signals(title: str, signal: str) -> None:
    """Produced IDs' titles give reasons against being an artist."""
    assert signal in parse_title(title).produced_signals


@pytest.mark.parametrize(
    "title", ["Deerhoof (Satomi)", "Pedro the Lion", "Camilo y los Robot Ninjas", "AC/DC"]
)
def test_artist_titles_have_no_produced_signals(title: str) -> None:
    """Band names, including ones with small lowercase words, aren't sentences."""
    assert parse_title(title).produced_signals == []


def test_lost_character_flagged() -> None:
    """A title the export lost a character from is flagged."""
    assert parse_title("Adig�ry, Charlotte & Bolis Pupul").lost_character


@pytest.mark.parametrize(
    "a, b",
    [
        ("The Fresh & Onlys", "Fresh and Onlys"),
        ("BlitzenTrapper", "Blitzen Trapper"),
        ("Charlotte Adigéry", "charlotte adigery"),
        ("Bongos, The", "The Bongos"),
    ],
)
def test_name_key(a: str, b: str) -> None:
    """Names that differ only in case, accents, punctuation, spacing or "The" match."""
    assert name_key(a) == name_key(b)


@pytest.mark.parametrize(
    "name, parts",
    [
        ("Ian Carr & Karen Tweed", [["Ian Carr"], ["Karen Tweed"]]),
        ("Brijean and Dougie Stu", [["Brijean"], ["Dougie Stu"]]),
        ("Lol x Budgie", [["Lol"], ["Budgie"]]),
        ("Horrible/Adorable", [["Horrible"], ["Adorable"]]),
        ("Throbbing Gristle vs. Captain", [["Throbbing Gristle"], ["Captain"]]),
        (
            "WrecklessEric & AmyRigby",
            [["WrecklessEric", "Wreckless Eric"], ["AmyRigby", "Amy Rigby"]],
        ),
    ],
)
def test_name_parts(name: str, parts: list[list[str]]) -> None:
    """A joined name splits into each part's readings."""
    assert name_parts(name) == parts


@pytest.mark.parametrize("name", ["Deerhoof", "Sleater-Kinney", "Xeno", "& Sons"])
def test_name_parts_of_a_single_name(name: str) -> None:
    """A name with no joiner, or an empty side, has no parts."""
    assert name_parts(name) == []


def test_collaboration_keeps_only_the_whole_name() -> None:
    """A collaboration's readings are the whole name, never just the first artist."""
    names = parse_title("Carr, Ian & Tweed, Karen").names
    assert names[0] == "Ian Carr & Karen Tweed"
    assert "Ian Carr" not in names
