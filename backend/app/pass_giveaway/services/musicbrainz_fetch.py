"""
The server's MusicBrainz GET for station IDs: answers cached in
`external_api_cache`, and at most one request a second across the whole app,
as MusicBrainz asks (https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting).

Used by the nightly station ID lookup and by station ID notifications, which
work out a spin's MusicBrainz artist when a match is unsure.
"""

import threading
import time

import httpx2 as httpx
from sqlalchemy.orm import Session

from app.common.services import cache_service
from app.config import settings

# MusicBrainz allows about one request per second per client.
REQUEST_INTERVAL_SECONDS = 1.1

# How long answers stay cached. Names and spins are looked up rarely, so this
# mostly saves requests when the same one comes up again.
CACHE_DAYS = 90

_lock = threading.Lock()
_last_request = 0.0


def headers() -> dict:
    """MusicBrainz's required User-Agent, with the app's contact."""
    return {
        "User-Agent": f"kalx-staff-app/1.0 ( {settings.api_contact_url} )",
        "Accept-Encoding": "gzip, deflate",
    }


class ServerFetch:
    """A MusicBrainz GET returning the JSON, or None for a 404.

    :raises httpx.HTTPError: When MusicBrainz fails or can't be reached.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.requests = 0

    def __call__(self, url: str) -> dict | None:
        global _last_request
        if not cache_service.is_fresh(self.db, url):
            with _lock:
                wait = _last_request + REQUEST_INTERVAL_SECONDS - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                _last_request = time.monotonic()
            self.requests += 1
        try:
            return cache_service.fetch_cached(
                self.db, url, headers=headers(), ttl_days=CACHE_DAYS
            )
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:
                return None
            raise
