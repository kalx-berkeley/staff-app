"""Tests for the offline station ID enrichment script, with MusicBrainz faked."""

import importlib.util
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "enrich_station_ids.py"
_spec = importlib.util.spec_from_file_location("enrich_station_ids", _SCRIPT)
enrich = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(enrich)


def _artist(mbid: str, name: str, type_: str = "Group", **extra) -> dict:
    return {"id": mbid, "name": name, "sort-name": name, "type": type_, **extra}


class FakeMusicBrainz:
    """Answers the script's MusicBrainz URLs from canned data.

    :param searches: Search phrase (as the script sends it) to artists found.
    :param members: Artist ID to member (name, ID) pairs.
    :param release_groups: Artist ID to release group count.
    """

    def __init__(
        self,
        searches: dict[str, list[dict]],
        members: dict[str, list[tuple[str, str]]] | None = None,
        release_groups: dict[str, int] | None = None,
    ) -> None:
        self.searches = searches
        self.members = members or {}
        self.release_groups = release_groups or {}
        self.urls: list[str] = []

    def __call__(self, url: str) -> dict | None:
        self.urls.append(url)
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        if parsed.path.endswith("/artist/"):
            return {"artists": self.searches.get(query["query"][0], [])}
        if parsed.path.endswith("/release-group"):
            return {"release-group-count": self.release_groups.get(query["artist"][0], 0)}
        mbid = parsed.path.rsplit("/", 1)[-1]
        return {
            "relations": [
                {"type": "member of band", "artist": {"id": member_id, "name": name}}
                for name, member_id in self.members.get(mbid, [])
            ]
        }


def _row(title: str, **extra) -> dict:
    return {"TITLE": title, "LENGTH": "00:00:05.0", "Legal ID": "True", **extra}


def test_single_exact_match_is_a_confident_artist() -> None:
    """One MusicBrainz artist with the name gives a confident identity."""
    fetch = FakeMusicBrainz({'"Deerhoof"': [_artist("d1", "Deerhoof")]})
    row = enrich.enrich_row(fetch, _row("Deerhoof (Satomi)"))
    assert row["is_artist"] == "True"
    assert row["musicbrainz_id"] == "d1"
    assert float(row["identity_confidence"]) >= 0.9


def test_named_member_picks_the_band() -> None:
    """A member named in the title picks which same-named band it is."""
    fetch = FakeMusicBrainz(
        {'"Nemesis"': [_artist("n1", "Nemesis"), _artist("n2", "Nemesis")]},
        members={"n1": [("Ann Other", "p1")], "n2": [("Joe Smith", "p2")]},
    )
    row = enrich.enrich_row(fetch, _row("Nemesis (Joe)"))
    assert row["musicbrainz_id"] == "n2"
    assert float(row["identity_confidence"]) >= 0.95
    assert "a named member is in this band" in row["reasons"]


def test_same_named_bands_without_a_member_are_unsure() -> None:
    """Without a member, same-named bands are weighed by release count and stay unsure."""
    fetch = FakeMusicBrainz(
        {'"Nemesis"': [_artist("n1", "Nemesis"), _artist("n2", "Nemesis")]},
        release_groups={"n1": 1, "n2": 20},
    )
    row = enrich.enrich_row(fetch, _row("Nemesis"))
    assert row["musicbrainz_id"] == "n2"
    assert float(row["identity_confidence"]) < 0.7
    assert row["candidates"].startswith("n2|Nemesis|")
    assert "n1|Nemesis|" in row["candidates"]


def test_full_name_member_becomes_an_alias() -> None:
    """A full-name member of the identified band is an alias with their own ID."""
    fetch = FakeMusicBrainz(
        {'"Ride"': [_artist("r1", "Ride")]}, members={"r1": [("Andy Bell", "ab1")]}
    )
    row = enrich.enrich_row(fetch, _row("Ride (Andy Bell)"))
    assert row["aliases"].startswith("Andy Bell|ab1|")


def test_member_who_is_not_a_person_is_not_an_alias() -> None:
    """A dashed note that MusicBrainz doesn't know as a person isn't an alias."""
    fetch = FakeMusicBrainz({
        '"Devo"': [_artist("dv", "Devo")],
        '"Beautiful Mutants"': [_artist("bm", "Beautiful Mutants", "Group")],
    })
    row = enrich.enrich_row(fetch, _row("Devo - Beautiful Mutants"))
    assert row["musicbrainz_id"] == "dv"
    assert row["aliases"] == ""


def test_produced_id_is_not_an_artist() -> None:
    """A KALX promo with no MusicBrainz match is confidently not an artist."""
    fetch = FakeMusicBrainz({})
    row = enrich.enrich_row(fetch, _row("Relax, It's KALX"))
    assert row["is_artist"] == "False"
    assert float(row["artist_confidence"]) < 0.1
    assert row["musicbrainz_id"] == ""


def test_alias_only_match_keeps_the_title_name() -> None:
    """When only an alias matched, the artist name stays as the title had it."""
    fetch = FakeMusicBrainz({
        '"ADG7"': [_artist("k1", "악단광칠", aliases=[{"name": "ADG7"}])],
    })
    row = enrich.enrich_row(fetch, _row("ADG7"))
    assert row["musicbrainz_id"] == "k1"
    assert row["artist_name"] == "ADG7"


def test_lost_character_found_by_word_search() -> None:
    """A name the export lost a character from is found by a wildcard word search."""
    fetch = FakeMusicBrainz({
        "Charlotte AND Adig*": [_artist("c1", "Charlotte Adigéry", "Person")],
    })
    row = enrich.enrich_row(fetch, _row("Adig�ry, Charlotte & Bolis Pupul"))
    assert row["musicbrainz_id"] == "c1"
    assert row["artist_name"] == "Charlotte Adigéry"


@pytest.mark.parametrize("override", ["False", "True"])
def test_overrides_are_copied_through(override: str) -> None:
    """Hand-filled override columns survive a re-run untouched."""
    fetch = FakeMusicBrainz({})
    row = enrich.enrich_row(
        fetch,
        _row("Happy", override_is_artist=override, override_musicbrainz_id="h1"),
    )
    assert row["override_is_artist"] == override
    assert row["override_musicbrainz_id"] == "h1"
    assert list(row) == enrich.OUTPUT_COLUMNS


def test_client_caches_responses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A response is fetched once, then served from the SQLite cache, even a 404."""

    class Response:
        def __init__(self, status: int) -> None:
            self.status_code = status
            self.text = '{"ok": true}' if status == 200 else "{}"

        def json(self) -> dict:
            return {"ok": True}

    calls = []
    monkeypatch.setattr(enrich, "REQUEST_INTERVAL_SECONDS", 0)
    client = enrich.MusicBrainzClient(tmp_path / "cache.sqlite", "test")
    monkeypatch.setattr(
        client._client,
        "get",
        lambda url: calls.append(url) or Response(404 if "missing" in url else 200),
    )
    assert client.get("https://mb/found") == {"ok": True}
    assert client.get("https://mb/found") == {"ok": True}
    assert client.get("https://mb/missing") is None
    assert client.get("https://mb/missing") is None
    assert calls == ["https://mb/found", "https://mb/missing"]


class _Response:
    """A stand-in httpx response."""

    def __init__(self, status: int, retry_after: str = "") -> None:
        self.status_code = status
        self.text = '{"ok": true}' if status == 200 else "{}"
        self.headers = {"Retry-After": retry_after} if retry_after else {}

    def json(self) -> dict:
        return {"ok": True}


def _client_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcomes: list
) -> tuple["enrich.MusicBrainzClient", list[float]]:
    """A client whose GETs return (or raise) *outcomes* in turn, recording sleeps
    on a fake clock that only moves when the client sleeps."""
    monkeypatch.setattr(enrich, "REQUEST_INTERVAL_SECONDS", 0)
    client = enrich.MusicBrainzClient(tmp_path / "cache.sqlite", "test")
    sleeps: list[float] = []
    clock = [1000.0]

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(enrich.time, "sleep", sleep)
    monkeypatch.setattr(enrich.time, "monotonic", lambda: clock[0])
    remaining = iter(outcomes)

    def get(url: str) -> _Response:
        outcome = next(remaining)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(client._client, "get", get)
    return client, sleeps


def test_client_retries_busy_and_unreachable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """503s, 429s, other 5xx errors and network errors are retried with a
    doubling wait (capped), or Retry-After's if longer."""
    client, sleeps = _client_with(
        tmp_path,
        monkeypatch,
        [
            _Response(503, retry_after="1"),
            enrich.httpx.ConnectError("down"),
            _Response(429, retry_after="60"),
            _Response(500),
            _Response(200),
        ],
    )
    assert client.get("https://mb/found") == {"ok": True}
    assert sleeps == [5, 10, 60, 120]


def test_client_gives_up_after_max_attempts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After MAX_ATTEMPTS busy replies it raises MusicBrainzUnavailable, without
    a last pointless wait, and caches nothing."""
    client, sleeps = _client_with(
        tmp_path, monkeypatch, [_Response(503)] * enrich.MAX_ATTEMPTS
    )
    with pytest.raises(enrich.MusicBrainzUnavailable):
        client.get("https://mb/busy")
    assert sleeps == [5, 10, 20, 40, 80, 120, 120, 120, 120]
    assert client._db.execute("SELECT COUNT(*) FROM responses").fetchone() == (0,)


def test_client_slowdown_carries_over_to_later_urls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure slows every later request, not just retries of the failed URL,
    and each success speeds back up by RECOVERY_FACTOR."""
    client, sleeps = _client_with(
        tmp_path,
        monkeypatch,
        [_Response(503), _Response(200), _Response(200), _Response(200)],
    )
    client.get("https://mb/a")
    client.get("https://mb/b")
    client.get("https://mb/c")
    assert sleeps == pytest.approx([5, 4, 3.2])
