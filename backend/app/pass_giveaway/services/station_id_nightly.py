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

from sqlalchemy.orm import Session

from app.common.schemas.admin import JobRunResult
from app.config import settings
from app.models.job_log import JobLog
from app.pass_giveaway.services import station_id_matches, station_ids
from app.pass_giveaway.services.musicbrainz_fetch import ServerFetch
from app.pass_giveaway.services.on_air_identity import on_air

logger = logging.getLogger(__name__)

JOB_ID = "station_id_lookups"

# How long the worker thread looks names up before checking who's on air again.
BATCH_SECONDS = 180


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
    """Do up to *seconds* of lookups, in this thread's own session.

    Names first, then votes whose spin couldn't be worked out at the time.
    """
    db = _new_session()
    try:
        deadline = time.monotonic() + seconds
        fetch = ServerFetch(db)
        done = station_ids.look_up_pending(db, fetch, lambda: time.monotonic() < deadline)
        done += station_id_matches.resolve_votes(
            db, fetch, lambda: time.monotonic() < deadline
        )
        return done
    finally:
        db.close()


def _waiting(db: Session) -> tuple[int, int]:
    """Names waiting for their lookup, and votes waiting for their spin."""
    return len(station_ids.pending_bands(db)), len(station_id_matches.unresolved_votes(db))


async def run(db: Session, trigger: str) -> JobRunResult:
    """Look up pending names (and votes' spins) while no DJ is on air.

    A run that finds nothing to do, or a DJ on air, isn't written to the job log.
    """
    names, votes = _waiting(db)
    if not names and not votes:
        return JobRunResult(success=True, message="No station ID names are waiting")
    if not await no_dj_on_air(db):
        return JobRunResult(
            success=True,
            message=(
                f"{names} station ID name(s) and {votes} vote(s) waiting. They're only"
                " looked up while KALX Overnights is on air."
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
            if not done or not any(_waiting(db)):
                break
            if not await no_dj_on_air(db):
                break
    except Exception as error:
        logger.exception("Station ID lookup stopped")
        return JobRunResult(
            success=False,
            message=f"Looked up {total} name(s) and spin(s), then stopped: {error}",
        )
    names, votes = _waiting(db)
    return JobRunResult(
        success=True,
        message=(
            f"Looked up {total} station ID name(s) and spin(s); {names} name(s) and"
            f" {votes} vote(s) still waiting"
        ),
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
