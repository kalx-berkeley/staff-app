"""
The nightly station ID lookup job: looks up names waiting for MusicBrainz,
only while no DJ is on air (station ID spec, decision 7).

It wakes every 15 minutes and does nothing unless the slot on air is KALX
Overnights (`settings.station_id_lookup_show_titles`). Then it looks names
up in a worker thread, at most one MusicBrainz request a second, checking
every few minutes that Overnights is still on, and stops when it ends;
anything left waits for the next night.
"""

import asyncio
import logging
import time

import httpx2 as httpx
from sqlalchemy.orm import Session

from app.common.schemas.admin import JobRunResult
from app.common.services import cache_service
from app.config import settings
from app.models.job_log import JobLog
from app.pass_giveaway.services import station_ids
from app.pass_giveaway.services.on_air_identity import on_air

logger = logging.getLogger(__name__)

JOB_ID = "station_id_lookups"

# MusicBrainz allows about one request per second per client.
REQUEST_INTERVAL_SECONDS = 1.1

# How long the worker thread looks names up before checking who's on air again.
BATCH_SECONDS = 180

# How long MusicBrainz answers stay cached. Names are only looked up once, or
# again on request, so this mostly saves requests when a lookup is redone.
CACHE_DAYS = 90


class ServerFetch:
    """The lookup's MusicBrainz GET: `external_api_cache`, one request a second."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self._last = 0.0
        self.requests = 0

    def __call__(self, url: str) -> dict | None:
        if not cache_service.is_fresh(self.db, url):
            wait = self._last + REQUEST_INTERVAL_SECONDS - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.requests += 1
        try:
            return cache_service.fetch_cached(
                self.db, url, headers=headers(), ttl_days=CACHE_DAYS
            )
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:
                return None
            raise


def headers() -> dict:
    """MusicBrainz's required User-Agent, with the app's contact."""
    return {
        "User-Agent": f"kalx-staff-app/1.0 ( {settings.api_contact_url} )",
        "Accept-Encoding": "gzip, deflate",
    }


def _no_dj_titles() -> set[str]:
    return {
        t.strip().upper()
        for t in settings.station_id_lookup_show_titles.split(",")
        if t.strip()
    }


async def no_dj_on_air(db: Session) -> bool:
    """Whether the slot on air now is one with no DJ (KALX Overnights)."""
    try:
        state = await on_air(db)
    except Exception:
        logger.exception("Couldn't tell who is on air; not looking up station IDs")
        return False
    title = (state.current.title or "") if state.current else ""
    return title.strip().upper() in _no_dj_titles()


def _new_session() -> Session:
    """A session for the worker thread (tests replace this)."""
    from app.database import SessionLocal

    return SessionLocal()


def _batch(seconds: float) -> int:
    """Look up pending names for up to *seconds*, in this thread's own session."""
    db = _new_session()
    try:
        deadline = time.monotonic() + seconds
        return station_ids.look_up_pending(
            db, ServerFetch(db), lambda: time.monotonic() < deadline
        )
    finally:
        db.close()


async def run(db: Session, trigger: str) -> JobRunResult:
    """Look up pending names while no DJ is on air.

    A run that finds nothing to do, or a DJ on air, isn't written to the job log.
    """
    waiting = len(station_ids.pending_bands(db))
    if not waiting:
        return JobRunResult(success=True, message="No station ID names are waiting")
    if not await no_dj_on_air(db):
        return JobRunResult(
            success=True,
            message=(
                f"{waiting} station ID name(s) waiting. They're only looked up while"
                " KALX Overnights is on air."
            ),
        )
    db.add(JobLog(job_id=JOB_ID, trigger=trigger))
    db.commit()
    total = 0
    try:
        while True:
            done = await asyncio.to_thread(_batch, BATCH_SECONDS)
            total += done
            db.expire_all()
            if not done or not station_ids.pending_bands(db):
                break
            if not await no_dj_on_air(db):
                break
    except Exception as error:
        logger.exception("Station ID lookup stopped")
        return JobRunResult(
            success=False,
            message=f"Looked up {total} name(s), then stopped: {error}",
        )
    left = len(station_ids.pending_bands(db))
    return JobRunResult(
        success=True,
        message=f"Looked up {total} station ID name(s); {left} still waiting",
    )


async def run_scheduled() -> None:
    """The scheduled wake-up, every 15 minutes."""
    db = _new_session()
    try:
        await run(db, trigger="scheduled")
    except Exception:
        logger.exception("Station ID lookup failed")
    finally:
        db.close()
