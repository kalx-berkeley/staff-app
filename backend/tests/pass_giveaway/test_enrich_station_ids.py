"""Tests for the offline station ID enrichment script, with MusicBrainz faked."""

import importlib.util
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "enrich_station_ids.py"
_spec = importlib.util.spec_from_file_location("enrich_station_ids", _SCRIPT)
enrich = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(enrich)


@pytest.fixture(autouse=True)
def close_clients(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Close every MusicBrainz client a test makes, and so its cache database."""
    clients = []

    class TrackedClient(enrich.MusicBrainzClient):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            clients.append(self)

    monkeypatch.setattr(enrich, "MusicBrainzClient", TrackedClient)
    yield
    for client in clients:
        client.close()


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
    row = enrich.enrich_row(fetch, _row("Adig�ry, Charlotte"))
    assert row["musicbrainz_id"] == "c1"
    assert row["artist_name"] == "Charlotte Adigéry"


def test_lost_character_matches_only_one_character() -> None:
    """The lost character stands for one character, not a longer run."""
    fetch = FakeMusicBrainz({
        "Charlotte AND Adig*": [_artist("c2", "Charlotte Adigeeery", "Person")],
    })
    row = enrich.enrich_row(fetch, _row("Adig�ry, Charlotte"))
    assert row["musicbrainz_id"] == ""


def test_near_match_is_only_a_possible_misspelling() -> None:
    """A name a letter off isn't the artist, but is reported as a possible misspelling."""
    fetch = FakeMusicBrainz({'"Eargasm"': [_artist("f1", "Feargasm")]})
    row = enrich.enrich_row(fetch, _row("Eargasm"))
    assert row["musicbrainz_id"] == ""
    assert row["artist_name"] == "Eargasm"
    assert row["candidates"] == ""
    assert row["possible_misspelling"] == "f1|Feargasm|"
    assert "possibly a misspelling of 'Feargasm'" in row["reasons"]


def test_exact_match_has_no_possible_misspelling() -> None:
    """With an exact match, near matches found alongside it aren't reported."""
    fetch = FakeMusicBrainz({
        '"King Britt"': [_artist("k1", "King Britt"), _artist("k2", "King Brit")],
    })
    row = enrich.enrich_row(fetch, _row("King Britt"))
    assert row["musicbrainz_id"] == "k1"
    assert row["candidates"] == "k1|King Britt|"
    assert row["possible_misspelling"] == ""


def test_misspelled_member_does_not_pick_the_band() -> None:
    """A full-name member has to be spelled as MusicBrainz has it to pick the band."""
    fetch = FakeMusicBrainz(
        {'"Nemesis"': [_artist("n1", "Nemesis"), _artist("n2", "Nemesis")]},
        members={"n1": [("Ann Other", "p1")], "n2": [("Andrew Smith", "p2")]},
    )
    row = enrich.enrich_row(fetch, _row("Nemesis (Andrew Smyth)"))
    assert "a named member is in this band" not in row["reasons"]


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


def test_artist_name_override_is_looked_up_instead_of_the_title() -> None:
    """An overridden artist name replaces the title's reading, and is searched."""
    fetch = FakeMusicBrainz({
        '"Five"': [_artist("f5", "Five")],
        '"The 5.6.7.8\'s"': [_artist("s1", "The 5.6.7.8's")],
    })
    row = enrich.enrich_row(
        fetch, _row("Five - 6 - 7 - 8s", override_artist_name="The 5.6.7.8's")
    )
    assert row["artist_name"] == "The 5.6.7.8's"
    assert row["musicbrainz_id"] == "s1"
    assert row["override_artist_name"] == "The 5.6.7.8's"
    assert "artist name overridden" in row["reasons"]
    assert not any("Five" in url for url in fetch.urls)


def test_artist_name_override_keeps_the_title_members() -> None:
    """Members named in the title still pick the band under an overridden name."""
    fetch = FakeMusicBrainz(
        {'"Nemesis"': [_artist("n1", "Nemesis"), _artist("n2", "Nemesis")]},
        members={"n1": [("Ann Other", "p1")], "n2": [("Joe Smith", "p2")]},
    )
    row = enrich.enrich_row(fetch, _row("Nemisis (Joe)", override_artist_name="Nemesis"))
    assert row["musicbrainz_id"] == "n2"


def test_word_searches_use_the_overridden_name(tmp_path: Path) -> None:
    """Batched searches are for the overridden name, not the title's reading."""
    client, sent = _search_client(tmp_path, {})
    enrich.prefetch_all_searches(
        client, [_row("Carpenter, Richard Intvw", override_artist_name="Richard Carpenter")]
    )
    queries = " ".join(sent)
    assert "Richard Carpenter" in queries
    assert "Intvw" not in queries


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
    client = enrich.MusicBrainzClient(tmp_path / "cache.sqlite", "me@example.com")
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

    def __init__(self, status: int, retry_after: str = "", **headers: str) -> None:
        self.status_code = status
        self.text = '{"ok": true}' if status == 200 else "{}"
        if retry_after:
            headers["Retry-After"] = retry_after
        self.headers = enrich.httpx.Headers(
            {k.replace("_", "-"): v for k, v in headers.items()}
        )

    def json(self) -> dict:
        return {"ok": True}


def _client_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcomes: list
) -> tuple["enrich.MusicBrainzClient", list[float]]:
    """A client whose GETs return (or raise) *outcomes* in turn, recording sleeps
    on a fake clock that only moves when the client sleeps."""
    monkeypatch.setattr(enrich, "REQUEST_INTERVAL_SECONDS", 0)
    client = enrich.MusicBrainzClient(tmp_path / "cache.sqlite", "me@example.com")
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


def _shed() -> _Response:
    """A 503 from MusicBrainz shedding search load for everyone."""
    return _Response(
        503, retry_after="1", X_RateLimit_Zone="search", X_RateLimit_Who="search-shed"
    )


def test_client_retries_shed_requests_without_slowing_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 503 for MusicBrainz being too busy for everyone is retried after
    Retry-After, and later requests keep the usual pace."""
    client, sleeps = _client_with(
        tmp_path, monkeypatch, [_shed(), _shed(), _Response(200), _Response(200)]
    )
    client.get("https://mb/a")
    client.get("https://mb/b")
    assert sleeps == [1, 1]
    assert client.outcomes == {"shed": 2, "ok": 2}


def test_client_waits_longer_when_shedding_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After SHED_QUICK_RETRIES quick retries, the wait doubles up to its cap."""
    quick = enrich.SHED_QUICK_RETRIES
    client, sleeps = _client_with(
        tmp_path, monkeypatch, [_shed()] * (quick + 8) + [_Response(200)]
    )
    assert client.get("https://mb/a") == {"ok": True}
    assert sleeps == [1] * quick + [2, 4, 8, 16, 32, 60, 60, 60]


def test_client_gives_up_when_shedding_lasts_too_long(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One URL refused for longer than SHED_GIVE_UP_SECONDS stops the run."""
    client, sleeps = _client_with(tmp_path, monkeypatch, [_shed()] * 100)
    with pytest.raises(enrich.MusicBrainzUnavailable):
        client.get("https://mb/a")
    assert sum(sleeps) <= enrich.SHED_GIVE_UP_SECONDS


def test_client_slows_down_when_our_ip_is_throttled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 503 for our own IP address's rate slows every later request."""
    ip = _Response(503, retry_after="1", X_RateLimit_Zone="per-ip", X_RateLimit_Who="ip")
    client, sleeps = _client_with(
        tmp_path, monkeypatch, [ip, _Response(200), _Response(200)]
    )
    client.get("https://mb/a")
    client.get("https://mb/b")
    assert sleeps == pytest.approx([5, 4])
    assert client.outcomes == {"ip": 1, "ok": 2}


def test_client_stops_when_musicbrainz_refuses_the_user_agent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 403 for our User-Agent stops at once: retrying wouldn't help."""
    client, _ = _client_with(
        tmp_path, monkeypatch, [_Response(403, X_RateLimit_Who="ua-missing")]
    )
    with pytest.raises(enrich.MusicBrainzRefusedUserAgent):
        client.get("https://mb/a")


@pytest.mark.parametrize(
    "zone, who, kind",
    [
        ("search", "search-shed", "shed"),
        ("global", "global", "shed"),
        ("per-ip", "", "ip"),
        ("", "ua-missing", "user-agent"),
        ("", "", "unknown"),
    ],
)
def test_refusal_reason_reads_the_rate_limit_headers(
    zone: str, who: str, kind: str
) -> None:
    """X-RateLimit-Zone and X-RateLimit-Who say which limit refused a request."""
    headers = enrich.httpx.Headers(
        {k: v for k, v in {"X-RateLimit-Zone": zone, "X-RateLimit-Who": who}.items() if v}
    )
    assert enrich.refusal_reason(503, headers).kind == kind


def test_client_sends_its_user_agent(tmp_path: Path) -> None:
    """Every request goes out with the script's MusicBrainz-format User-Agent."""
    sent = []

    def handler(request: "enrich.httpx.Request") -> "enrich.httpx.Response":
        sent.append(request.headers["User-Agent"])
        return enrich.httpx.Response(200, json={})

    client = enrich.MusicBrainzClient(
        tmp_path / "cache.sqlite",
        "https://example.com/contact",
        transport=enrich.httpx.MockTransport(handler),
    )
    client._interval = 0
    client.get("https://mb/a")
    expected = (
        f"kalx-station-id-enrichment/{enrich.APP_VERSION} ( https://example.com/contact )"
    )
    assert sent == [expected]
    assert client.sent_user_agent == expected


@pytest.mark.parametrize("contact", ["", "test", "call me"])
def test_client_refuses_a_user_agent_without_a_contact(
    tmp_path: Path, contact: str
) -> None:
    """A contact that isn't a URL or email address doesn't make a valid User-Agent."""
    with pytest.raises(ValueError):
        enrich.MusicBrainzClient(tmp_path / "cache.sqlite", contact)


def _search_client(
    tmp_path: Path, found: dict[str, list[dict]], counts: dict[str, int] | None = None
) -> tuple["enrich.MusicBrainzClient", list[str]]:
    """A client whose searches are answered from *found* (query to artists),
    ORed queries included, recording each query sent. *counts* overrides how
    many artists MusicBrainz says a query found."""
    counts = counts or {}
    queries = []

    def handler(request: "enrich.httpx.Request") -> "enrich.httpx.Response":
        query = request.url.params["query"]
        queries.append(query)
        parts = [p.removeprefix("(").removesuffix(")") for p in query.split(" OR ")]
        artists = [a for p in parts for a in found.get(p, [])]
        count = sum(counts.get(p, len(found.get(p, []))) for p in parts)
        return enrich.httpx.Response(200, json={"count": count, "artists": artists})

    client = enrich.MusicBrainzClient(
        tmp_path / "cache.sqlite",
        "me@example.com",
        transport=enrich.httpx.MockTransport(handler),
    )
    client._interval = 0
    return client, queries


def test_searches_are_batched_into_one_request(tmp_path: Path) -> None:
    """Several titles' searches go out as one ORed request, and each title is
    then enriched from it without searching again."""
    client, queries = _search_client(
        tmp_path,
        {
            '"Deerhoof"': [_artist("d1", "Deerhoof")],
            '"Ride"': [_artist("r1", "Ride")],
        },
    )
    rows = [_row("Deerhoof"), _row("Ride"), _row("Wilco")]
    enrich.prefetch_all_searches(client, rows)
    assert len([q for q in queries if " OR " in q]) == 1
    sent = len(queries)
    deerhoof = enrich.enrich_row(client.get, rows[0])
    assert deerhoof["musicbrainz_id"] == "d1"
    assert enrich.enrich_row(client.get, rows[1])["musicbrainz_id"] == "r1"
    assert enrich.enrich_row(client.get, rows[2])["musicbrainz_id"] == ""
    assert len(queries) == sent


def test_batched_results_go_only_to_the_names_they_match(tmp_path: Path) -> None:
    """An artist found by one search in a batch isn't a candidate for another."""
    client, _ = _search_client(
        tmp_path,
        {'"Nemesis"': [_artist("n1", "Nemesis")], '"Ride"': [_artist("r1", "Ride")]},
    )
    enrich.prefetch_searches(client, [("Nemesis", True), ("Ride", True)])
    assert [c.id for c in enrich.search_candidates(client.get, "Ride")] == ["r1"]


def test_a_batch_that_found_too_much_is_split(tmp_path: Path) -> None:
    """When MusicBrainz found more than it returned, the batch is split in two."""
    client, queries = _search_client(
        tmp_path,
        {'"Deerhoof"': [_artist("d1", "Deerhoof")], '"The"': [_artist("t1", "The")]},
        counts={'"The"': 500},
    )
    enrich.prefetch_searches(client, [("Deerhoof", True), ("The", True)])
    assert queries == ['("Deerhoof") OR ("The")', '"Deerhoof"', '"The"']
    assert [c.id for c in enrich.search_candidates(client.get, "The")] == ["t1"]
    assert len(queries) == 3


def test_word_searches_are_batched_for_titles_with_no_phrase_match(tmp_path: Path) -> None:
    """The word search fallback is batched too, only for titles whose phrase
    searches all found nothing."""
    client, queries = _search_client(
        tmp_path,
        {
            "Charlotte AND Adig*": [_artist("c1", "Charlotte Adigéry", "Person")],
            '"Deerhoof"': [_artist("d1", "Deerhoof")],
        },
    )
    rows = [_row("Adig\ufffdry, Charlotte"), _row("Deerhoof")]
    enrich.prefetch_all_searches(client, rows)
    word_batches = [q for q in queries if "AND" in q]
    assert len(word_batches) == 1
    assert "Deerhoof AND" not in word_batches[0]
    sent = len(queries)
    assert enrich.enrich_row(client.get, rows[0])["musicbrainz_id"] == "c1"
    assert len(queries) == sent
