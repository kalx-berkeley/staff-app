"""Tests for SpinitronService."""

from datetime import datetime, timedelta, timezone

from app.common.services.spinitron_service import SpinitronService, dedupe_by_id


class TestExtractPersonaId:
    def test_prefers_direct_persona_id_field(self):
        item = {"persona_id": 42, "_links": {"personas": [{"href": "/api/personas/99"}]}}

        assert SpinitronService.extract_persona_id(item) == 42

    def test_falls_back_to_links_personas_href(self):
        item = {"_links": {"personas": [{"href": "/api/personas/99"}]}}

        assert SpinitronService.extract_persona_id(item) == 99

    def test_returns_none_when_no_persona_present(self):
        assert SpinitronService.extract_persona_id({}) is None


def _item(id: int):
    now = datetime.now(timezone.utc)
    return {
        "id": id,
        "start": now,
        "end": now + timedelta(hours=1),
        "persona_id": None,
        "title": None,
    }


class TestDedupeById:
    def test_merges_lists_keeping_first_occurrence(self):
        first = [_item(1), _item(2)]
        second = [_item(2), _item(3)]

        merged = dedupe_by_id(first, second)

        assert [item["id"] for item in merged] == [1, 2, 3]
        # The kept copy of id=2 is the one from the first list.
        assert merged[1] is first[1]

    def test_handles_no_lists(self):
        assert dedupe_by_id() == []

    def test_handles_empty_lists(self):
        assert dedupe_by_id([], []) == []


def test_spins_keep_their_release_label_and_isrc(monkeypatch):
    """Station ID notifications work out a spin's artist from these."""
    import asyncio

    import httpx2 as httpx

    from app.common.services import spinitron_service
    from app.config import settings

    monkeypatch.setattr(settings, "spinitron_api_key", "key")
    payload = {
        "items": [
            {
                "id": 7,
                "start": "2026-12-09T02:00:00+0000",
                "artist": "Nemesis",
                "song": "Birdforest",
                "release": "Birdforest EP ",
                "label": "Thrill Jockey",
                "isrc": "USABC1234567",
                "playlist_id": 3,
            },
            {"id": 8, "start": "2026-12-09T02:05:00+0000", "artist": "Wilco"},
        ],
        "_meta": {"pageCount": 1},
    }
    real = httpx.AsyncClient
    monkeypatch.setattr(
        spinitron_service.httpx,
        "AsyncClient",
        lambda *args, **kwargs: real(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
        ),
    )
    first, second = asyncio.run(
        SpinitronService.fetch_spins(datetime.now(timezone.utc) - timedelta(minutes=15))
    )
    assert (first["release"], first["label"], first["isrc"]) == (
        "Birdforest EP",
        "Thrill Jockey",
        "USABC1234567",
    )
    assert (second["release"], second["label"], second["isrc"]) == (None, None, None)


class TestFetchShows:
    """The schedule is fetched a week at a time, so Spinitron doesn't run out of memory."""

    @staticmethod
    def _serve(monkeypatch, handler):
        """Answer Spinitron requests with *handler*; returns the (start, end) requested."""
        import httpx2 as httpx

        from app.common.services import spinitron_service
        from app.config import settings

        monkeypatch.setattr(settings, "spinitron_api_key", "key")
        windows = []

        def respond(request):
            start, end = (
                datetime.strptime(request.url.params[name], "%Y-%m-%dT%H:%M:%S%z")
                for name in ("start", "end")
            )
            windows.append((start, end))
            return handler(httpx, start, end)

        real = httpx.AsyncClient
        monkeypatch.setattr(
            spinitron_service.httpx,
            "AsyncClient",
            lambda *args, **kwargs: real(transport=httpx.MockTransport(respond)),
        )
        return windows

    async def test_covers_the_whole_range_in_windows_of_a_week_or_less(self, monkeypatch):
        windows = self._serve(
            monkeypatch, lambda httpx, start, end: httpx.Response(200, json={"items": []})
        )
        now = datetime.now(timezone.utc)
        end = now + timedelta(days=16)

        await SpinitronService.fetch_shows(end)

        assert len(windows) == 3
        assert abs(windows[0][0] - now) < timedelta(minutes=1)
        assert windows[-1][1] == end.replace(microsecond=0)
        assert all(e - s <= timedelta(days=7) for s, e in windows)
        assert [e for _, e in windows[:-1]] == [s for s, _ in windows[1:]]

    async def test_keeps_every_episode_once(self, monkeypatch):
        """A daily show keeps its id, and one on air at a boundary is in both windows."""
        length = timedelta(hours=2)
        first = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=1)
        episodes = [first + timedelta(days=day) for day in range(15)]
        served = []

        def handler(httpx, start, end):
            items = [
                {"id": 5, "start": s.isoformat(), "end": (s + length).isoformat()}
                for s in episodes
                if s <= end and s + length > start
            ]
            served.extend(items)
            return httpx.Response(200, json={"items": items})

        self._serve(monkeypatch, handler)

        shows = await SpinitronService.fetch_shows(first + timedelta(days=14, hours=1))

        assert len(served) > len(episodes)
        assert [show["start"] for show in shows] == episodes

    async def test_fails_when_any_window_fails(self, monkeypatch):
        """A partial schedule would look like DJs aren't scheduled."""
        import pytest

        windows = self._serve(
            monkeypatch,
            lambda httpx, start, end: httpx.Response(
                200 if len(windows) == 1 else 500, json={"items": []}
            ),
        )

        with pytest.raises(RuntimeError, match="500"):
            await SpinitronService.fetch_shows(
                datetime.now(timezone.utc) + timedelta(days=14)
            )
