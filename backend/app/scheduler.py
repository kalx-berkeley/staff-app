"""Scheduler for periodic tasks."""

import logging
import os
from datetime import datetime, timedelta, timezone
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.common.services.user_service import UserService
from app.pass_giveaway.services.pass_service import PassService
from app.pass_giveaway.services.show_service import ShowService

logger = logging.getLogger(__name__)

# Global scheduler instance
scheduler = AsyncIOScheduler(timezone="America/Los_Angeles")


def _log_job_failure(job_id: str, message: str, error: Exception) -> None:
    """
    Log that a scheduled job failed. Call it while handling *error*.

    The job ID makes KALX Staff Admin and the alert emails
    (`problem_alerts`) show the failure with the job.
    """
    logger.error(f"{message}: {str(error)}", exc_info=True, extra={"job_id": job_id})


async def sync_users_from_airtable():
    """
    Scheduled task to sync users from Airtable.
    Runs daily at 2 AM.
    """
    from app.database import SessionLocal

    logger.info("Starting scheduled Airtable user sync")

    db = SessionLocal()
    try:
        result = await UserService.sync_from_airtable(db, trigger="scheduled")

        logger.info(
            "Scheduled sync completed successfully: "
            f"{len(result['promotions_upserted'])} promotions upserted, "
            f"{len(result['staff_upserted'])} staff upserted"
        )

        if result.get("errors"):
            logger.error(f"Sync completed with errors: {result['errors']}")

    except Exception as e:
        _log_job_failure("airtable_user_sync", "Scheduled sync failed", e)
    finally:
        db.close()


async def expire_stale_dj_preassignments():
    """
    Scheduled task to clear DJ pre-assignments whose date has elapsed.
    Runs daily at 3 AM.
    """
    from app.database import SessionLocal

    logger.info("Starting scheduled expiry of stale DJ pre-assignments")

    db = SessionLocal()
    try:
        expired = PassService.expire_stale_preassignments(db, trigger="scheduled")
        logger.info(
            f"Stale preassignment expiry completed: {len(expired)} pass(es) cleared"
        )
    except Exception as e:
        _log_job_failure(
            "expire_stale_dj_preassignments", "Stale preassignment expiry failed", e
        )
    finally:
        db.close()


async def notify_unclosed_past_shows():
    """
    Scheduled task to notify venue owners of published shows whose date has passed
    but have not been closed. Runs daily at 4 AM Pacific.
    """
    from app.database import SessionLocal

    logger.info("Starting scheduled notification for unclosed past shows")

    db = SessionLocal()
    try:
        count = ShowService.notify_unclosed_past_shows(db, trigger="scheduled")
        logger.info(
            f"Unclosed past show notification completed: {count} show(s) with notifications"
            " sent"
        )
    except Exception as e:
        _log_job_failure(
            "notify_unclosed_past_shows", "Unclosed past show notification failed", e
        )
    finally:
        db.close()


async def sync_feature_bin():
    """
    Scheduled task to sync the feature bin from the Google Sheet.
    Runs daily at 1 AM.
    """
    from app.database import SessionLocal
    from app.pass_giveaway.services.feature_bin_service import FeatureBinService

    logger.info("Starting scheduled feature bin sync")

    db = SessionLocal()
    try:
        count = FeatureBinService.sync_feature_bin(db, trigger="scheduled")
        logger.info(f"Scheduled feature bin sync completed: {count} release(s) stored")
    except Exception as e:
        _log_job_failure("feature_bin_sync", "Scheduled feature bin sync failed", e)
    finally:
        db.close()


async def sync_kalx_live():
    """
    Scheduled task to sync the KALX Live! calendar from the public Google Calendar.
    Runs daily at 1:30 AM.
    """
    from app.database import SessionLocal
    from app.pass_giveaway.services.kalx_live_service import KalxLiveService

    logger.info("Starting scheduled KALX Live sync")

    db = SessionLocal()
    try:
        count = KalxLiveService.sync_kalx_live(db, trigger="scheduled")
        logger.info(f"Scheduled KALX Live sync completed: {count} appearance(s) stored")
    except Exception as e:
        _log_job_failure("kalx_live_sync", "Scheduled KALX Live sync failed", e)
    finally:
        db.close()


async def sync_spinitron_schedule():
    """
    Scheduled task to sync the upcoming Spinitron on-air schedule.
    Runs every hour.
    """
    from app.database import SessionLocal
    from app.pass_giveaway.services.spinitron_schedule_service import (
        SpinitronScheduleService,
    )

    logger.info("Starting scheduled Spinitron schedule sync")

    db = SessionLocal()
    try:
        count = await SpinitronScheduleService.sync_schedule(db, trigger="scheduled")
        logger.info(f"Scheduled Spinitron schedule sync completed: {count} show(s) cached")
    except Exception as e:
        _log_job_failure(
            "spinitron_schedule_sync", "Scheduled Spinitron schedule sync failed", e
        )
    finally:
        try:
            schedule_next_slot_resync(db)
        except Exception as e:
            logger.error(
                f"Scheduling the next slot re-sync failed: {str(e)}", exc_info=True
            )
        db.close()


# How long before each schedule slot starts the schedule is re-synced, to
# catch last-minute changes before the DJ pages credit it
SLOT_RESYNC_LEAD = timedelta(minutes=10)


def next_slot_resync_time(db, now: datetime | None = None) -> datetime | None:
    """
    When the next slot re-sync should run: 10 minutes before the first cached
    slot that starts more than 10 minutes from now, or None if there's none.
    """
    from app.models.spinitron_playlist import SpinitronPlaylist
    from app.models.spinitron_show import SpinitronShow

    now = now or datetime.now(timezone.utc)
    earliest = now + SLOT_RESYNC_LEAD
    starts = []
    for model in (SpinitronPlaylist, SpinitronShow):
        start = (
            db.query(model.start)
            .filter(model.start > earliest)
            .order_by(model.start.asc())
            .limit(1)
            .scalar()
        )
        if start is not None:
            starts.append(start if start.tzinfo else start.replace(tzinfo=timezone.utc))
    return min(starts) - SLOT_RESYNC_LEAD if starts else None


def schedule_next_slot_resync(db) -> None:
    """
    Re-sync the Spinitron schedule 10 minutes before the next slot (decision
    23 of docs/pass-giveaway/specs/spinitron-identity/plan.md). Each re-sync
    schedules the one after it, so a single job rolls through the day; the
    6-hourly sync restarts it if the cache ever runs dry.
    """
    run_at = next_slot_resync_time(db)
    if run_at is None:
        return
    scheduler.add_job(
        sync_spinitron_schedule,
        trigger=DateTrigger(run_date=run_at),
        id="spinitron_slot_resync",
        name="Re-sync Spinitron schedule before the next slot",
        replace_existing=True,
    )


async def sync_dj_shifts():
    """
    Scheduled task to copy the previous and current quarter's Spinitron
    playlists for the Staff Directory's Sublist DJ shift requirement.
    Runs nightly at 3:30 AM Pacific.
    """
    from app.database import SessionLocal
    from app.directory.services.shift_sync import sync_shift_playlists

    db = SessionLocal()
    try:
        await sync_shift_playlists(db)
    except Exception as e:
        _log_job_failure("dj_shift_sync", "DJ shift sync failed", e)
    finally:
        db.close()


async def sync_spinitron_personas():
    """
    Scheduled task to refresh the Spinitron persona names and staff personas'
    last playlist dates. Runs nightly at 2:15 AM Pacific, after the Airtable
    staff sync, so new staff members' personas are looked up the same night.
    """
    from app.common.services.spinitron_personas import sync_personas
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        await sync_personas(db)
    except Exception as e:
        _log_job_failure("spinitron_persona_sync", "Spinitron persona sync failed", e)
    finally:
        db.close()


async def roll_up_analytics_events():
    """
    Scheduled task to roll analytics events older than 13 months into daily
    counts, for KALX Staff Analytics. Runs nightly at 4:30 AM Pacific.
    """
    from app.database import SessionLocal
    from app.common.services.analytics_rollup import roll_up_old_events
    from app.models.job_log import JobLog

    db = SessionLocal()
    try:
        n = roll_up_old_events(db)
        db.add(JobLog(job_id="analytics_rollup", trigger="scheduled"))
        db.commit()
        logger.info(f"Rolled up {n} analytics event(s)")
    except Exception as e:
        _log_job_failure("analytics_rollup", "Analytics rollup failed", e)
    finally:
        db.close()


async def refresh_workform_records():
    """
    Scheduled task to refresh the local copy of the Airtable workforms table.
    Runs nightly at 2:30 AM Pacific.
    """
    from app.config import settings
    from app.database import SessionLocal
    from app.workforms.services.records import refresh_all

    if not settings.airtable_api_key or not settings.airtable_base_id:
        return
    db = SessionLocal()
    try:
        await refresh_all(db)
    except Exception as e:
        _log_job_failure("workform_records_refresh", "Workform records refresh failed", e)
    finally:
        db.close()


async def send_workform_emails():
    """
    Scheduled task to send KALX Workforms emails: reminders to submit (last
    day of the month and the 3rd) and the review email to heads (the 6th).
    Runs daily at 9 AM; each kind of email checks whether today is its day.
    Does nothing unless WORKFORMS_EMAILS_ENABLED is set.
    """
    from app.config import settings
    from app.database import SessionLocal
    from app.models.job_log import JobLog
    from app.workforms.services.notifications import send_reminders, send_review_emails

    if not settings.workforms_emails_enabled:
        return
    db = SessionLocal()
    try:
        db.add(JobLog(job_id="workform_emails", trigger="scheduled"))
        db.commit()
        await send_reminders(db)
    except Exception as e:
        _log_job_failure("workform_emails", "Workform reminders failed", e)
    try:
        await send_review_emails(db)
    except Exception as e:
        _log_job_failure("workform_emails", "Workform review emails failed", e)
    finally:
        db.close()


async def bootstrap_users_if_empty():
    """
    On startup, check if user tables are empty and sync from Airtable if so.
    This handles the case where a freshly deployed instance has no local user data.
    """
    if os.getenv("TESTING") == "1":
        return

    from app.database import SessionLocal
    from app.models.staff import Staff
    from app.models.staff_department import StaffDepartment

    db = SessionLocal()
    try:
        staff_count = db.query(Staff).count()
        promotions_count = (
            db.query(StaffDepartment)
            .filter(StaffDepartment.department == "Promotions")
            .count()
        )

        if promotions_count == 0 and staff_count == 0:
            logger.info("No user data found on startup - performing initial Airtable sync")
            await sync_users_from_airtable()
        else:
            logger.info(
                f"User data present on startup: {promotions_count} promotions, "
                f"{staff_count} staff - skipping bootstrap sync"
            )
    finally:
        db.close()


async def bootstrap_workforms_if_empty():
    """
    On startup, copy the department heads and the workforms table from
    Airtable if there's no copy yet, rather than waiting for the nightly staff
    sync and the next 15-minute refresh.
    """
    if os.getenv("TESTING") == "1":
        return

    from app.database import SessionLocal
    from app.models.workform_department import WorkformDepartment
    from app.workforms.services.departments import sync_department_heads

    db = SessionLocal()
    try:
        if db.query(WorkformDepartment).count() == 0:
            logger.info("No workform departments on startup - syncing department heads")
            result = {"errors": []}
            await sync_department_heads(db, result)
            if result["errors"]:
                logger.error(f"Department heads bootstrap failed: {result['errors']}")
    except Exception as e:
        logger.error(f"Department heads bootstrap failed: {str(e)}", exc_info=True)
    finally:
        db.close()
    await refresh_workform_records()


async def bootstrap_feature_bin_if_stale():
    """
    On startup, sync the feature bin if there's no local data yet or the
    existing data is more than a day old. Handles both a freshly deployed
    instance and a long period of scheduler downtime leaving it stale.
    """
    if os.getenv("TESTING") == "1":
        return

    from app.database import SessionLocal
    from app.pass_giveaway.services.feature_bin_service import FeatureBinService

    if not FeatureBinService.is_configured():
        logger.info("Feature bin sheet not configured - skipping startup sync check")
        return

    db = SessionLocal()
    try:
        if FeatureBinService.needs_sync(db):
            logger.info(
                "Feature bin data missing or stale on startup - performing initial sync"
            )
            await sync_feature_bin()
        else:
            logger.info("Feature bin data present and fresh on startup - skipping sync")
    finally:
        db.close()


async def bootstrap_kalx_live_if_stale():
    """
    On startup, sync the KALX Live! calendar if there's no local data yet or
    the existing data is more than a day old. Handles both a freshly
    deployed instance and a long period of scheduler downtime leaving it
    stale.
    """
    if os.getenv("TESTING") == "1":
        return

    from app.database import SessionLocal
    from app.pass_giveaway.services.kalx_live_service import KalxLiveService

    if not KalxLiveService.is_configured():
        logger.info("KALX Live calendar not configured - skipping startup sync check")
        return

    db = SessionLocal()
    try:
        if KalxLiveService.needs_sync(db):
            logger.info(
                "KALX Live data missing or stale on startup - performing initial sync"
            )
            await sync_kalx_live()
        else:
            logger.info("KALX Live data present and fresh on startup - skipping sync")
    finally:
        db.close()


async def bootstrap_spinitron_schedule():
    """
    On startup, fetch the Spinitron on-air schedule immediately rather than
    waiting for the next 6-hour scheduled run.
    """
    if os.getenv("TESTING") == "1":
        return

    from app.config import settings

    if not settings.spinitron_api_key:
        logger.info("SPINITRON_API_KEY not configured - skipping startup schedule sync")
        return

    await sync_spinitron_schedule()


def bootstrap_spinitron_personas_if_empty():
    """
    On startup, sync the Spinitron personas in the background if none are
    stored yet (a fresh install, or the first start after the table was
    added), rather than waiting for the nightly run.
    """
    if os.getenv("TESTING") == "1":
        return

    from app.config import settings
    from app.database import SessionLocal
    from app.models.spinitron_persona import SpinitronPersona

    if not settings.spinitron_api_key:
        return
    db = SessionLocal()
    try:
        if db.query(SpinitronPersona.id).first() is not None:
            return
    finally:
        db.close()
    logger.info("No Spinitron personas stored on startup - syncing in the background")
    scheduler.add_job(
        sync_spinitron_personas,
        trigger=DateTrigger(run_date=datetime.now(timezone.utc)),
        id="spinitron_persona_bootstrap",
        name="Sync Spinitron personas (startup)",
        replace_existing=True,
    )


def _close_automatically(db, show_id: int) -> None:
    """Close a show and do what follows."""
    from app.pass_giveaway.services.close_digest import CloseDigest
    from app.pass_giveaway.services.show_service import ShowService

    digest = CloseDigest()
    show = ShowService.close_show(db, show_id, digest)
    _finish_auto_close(db, show, digest)


def _finish_auto_close(db, show, digest) -> None:
    """Log the close, run its side effects, then email the reps (told of held emails)."""
    from app.common.areas import PASS_GIVEAWAY_AREA
    from app.common.services import audit_service
    from app.pass_giveaway.routers.shows import run_close_side_effects
    from app.pass_giveaway.services.show_service import ShowService

    db.refresh(show)
    audit_service.log_event(
        db,
        event_type="show_closed",
        area=PASS_GIVEAWAY_AREA,
        actor_role="system",
        entity_type="show",
        entity_id=show.id,
        details={"event_name": show.event_name},
    )
    run_close_side_effects(db, show, digest)
    ShowService._notify_venue_owners_of_auto_close(db, show)


async def auto_close_show(show_id: int):
    """DateTrigger job that closes a show and emails venue owners the guest list."""
    from app.database import SessionLocal
    from app.models.show import Show
    from app.pass_giveaway.services.close_digest import CloseDigest
    from app.pass_giveaway.services.show_service import ShowService

    logger.info(f"Auto-closing show {show_id}")

    db = SessionLocal()
    try:
        show = db.query(Show).filter(Show.id == show_id).first()
        if show is None:
            logger.warning(f"Auto-close job: show {show_id} not found")
            return
        if show.status != "published":
            logger.info(
                f"Auto-close job: show {show_id} status is '{show.status}', skipping"
            )
            return
        digest = CloseDigest()
        ShowService.close_show(db, show_id, digest)
        unschedule_lottery_job(show_id)
        _finish_auto_close(db, show, digest)
        logger.info(f"Auto-close complete for show {show_id} ({show.event_name})")
    except Exception as e:
        logger.error(f"Auto-close job failed for show {show_id}: {str(e)}", exc_info=True)
    finally:
        db.close()


def schedule_auto_close_job(show_id: int, run_date) -> None:
    """Add or replace an APScheduler DateTrigger job for a show's auto-close."""
    job_id = f"auto_close_show_{show_id}"
    scheduler.add_job(
        auto_close_show,
        trigger=DateTrigger(run_date=run_date),
        id=job_id,
        name=f"Auto-close show {show_id}",
        replace_existing=True,
        kwargs={"show_id": show_id},
    )
    logger.info(f"Scheduled auto-close job {job_id} at {run_date}")


def unschedule_auto_close_job(show_id: int) -> None:
    """Remove the auto-close APScheduler job for a show, if it exists."""
    job_id = f"auto_close_show_{show_id}"
    try:
        scheduler.remove_job(job_id)
        logger.info(f"Removed auto-close job {job_id}")
    except Exception:
        pass


def _as_utc(dt):
    """Treat a naive datetime as UTC, since SQLite drops the timezone."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _reschedule_pending_auto_close_jobs() -> None:
    """
    On startup, re-register DateTrigger auto-close jobs for shows that have
    auto_close=True, status='published', and a future planned close datetime.
    Shows whose window already passed are closed immediately, unless a rep
    reopened them after it passed.
    """
    if os.getenv("TESTING") == "1":
        return

    from app.database import SessionLocal
    from app.models.show import Show
    from datetime import datetime
    from zoneinfo import ZoneInfo

    _LA = ZoneInfo("America/Los_Angeles")
    now = datetime.now(_LA)

    db = SessionLocal()
    try:
        pending = (
            db.query(Show)
            .filter(
                Show.auto_close.is_(True),
                Show.status == "published",
                Show.planned_close_date.isnot(None),
                Show.planned_close_time.isnot(None),
            )
            .all()
        )
        for show in pending:
            close_dt = datetime.combine(
                show.planned_close_date, show.planned_close_time, tzinfo=_LA
            )
            if close_dt > now:
                schedule_auto_close_job(show.id, close_dt)
            elif show.reopened_at and _as_utc(show.reopened_at) >= close_dt:
                logger.info(
                    f"Show {show.id} was reopened after its auto-close time; leaving it"
                    " open"
                )
            else:
                logger.warning(
                    f"Auto-close datetime for show {show.id} already passed "
                    f"({close_dt}); closing now"
                )
                try:
                    _close_automatically(db, show.id)
                except Exception as e:
                    logger.error(f"Failed to close missed auto-close show {show.id}: {e}")
    finally:
        db.close()


async def run_lottery_draw(show_id: int):
    """DateTrigger job that runs the lottery for a show after its window closes."""
    from app.database import SessionLocal
    from app.models.show import Show
    from app.pass_giveaway.services.lottery_service import LotteryService

    logger.info(f"Running lottery draw for show {show_id}")

    db = SessionLocal()
    try:
        show = db.query(Show).filter(Show.id == show_id).first()
        if show is None:
            logger.warning(f"Lottery draw: show {show_id} not found")
            return
        if show.status != "published":
            logger.info(f"Lottery draw: show {show_id} status is '{show.status}', skipping")
            return
        result = LotteryService.run_lottery(db, show_id)
        logger.info(f"Lottery draw complete for show {show_id}: {result}")
    except Exception as e:
        logger.error(f"Lottery draw failed for show {show_id}: {str(e)}", exc_info=True)
    finally:
        db.close()


def schedule_lottery_job(show_id: int, run_date) -> None:
    """Add or replace an APScheduler DateTrigger job for a show's lottery draw."""
    job_id = f"lottery_draw_{show_id}"
    scheduler.add_job(
        run_lottery_draw,
        trigger=DateTrigger(run_date=run_date),
        id=job_id,
        name=f"Lottery draw show {show_id}",
        replace_existing=True,
        kwargs={"show_id": show_id},
    )
    logger.info(f"Scheduled lottery draw job {job_id} at {run_date}")


def unschedule_lottery_job(show_id: int) -> None:
    """Remove the lottery draw APScheduler job for a show, if it exists."""
    job_id = f"lottery_draw_{show_id}"
    try:
        scheduler.remove_job(job_id)
        logger.info(f"Removed lottery draw job {job_id}")
    except Exception:
        pass


def _reschedule_pending_lottery_jobs() -> None:
    """
    On startup, re-register DateTrigger lottery jobs for published shows with an active
    lottery window. Shows whose window already passed with entries still pending have
    the lottery run immediately.
    """
    if os.getenv("TESTING") == "1":
        return

    from app.database import SessionLocal
    from app.models.lottery_entry import LotteryEntry
    from app.models.show import Show
    from app.pass_giveaway.services.lottery_service import LotteryService
    from datetime import timedelta, timezone

    db = SessionLocal()
    try:
        pending = (
            db.query(Show)
            .filter(
                Show.lottery_enabled.is_(True),
                Show.status == "published",
                Show.published_at.isnot(None),
            )
            .all()
        )
        for show in pending:
            # Reschedule regardless of whether anyone has entered yet — a show with
            # zero entries still needs its draw job restored so the window closes
            # (and reports its status correctly) at the right time.
            published = show.published_at
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
            deadline = published + timedelta(hours=show.lottery_window_hours)
            now = datetime.now(timezone.utc)
            if deadline > now:
                schedule_lottery_job(show.id, deadline)
            else:
                # Running the lottery doesn't change anything this query filters on,
                # so shows drawn long ago come back on every restart. Only a show
                # with entries still pending actually missed its draw.
                has_pending = (
                    db.query(LotteryEntry.id)
                    .filter(
                        LotteryEntry.show_id == show.id,
                        LotteryEntry.status == "pending",
                    )
                    .first()
                    is not None
                )
                if not has_pending:
                    continue
                logger.warning(
                    f"Lottery deadline for show {show.id} already passed ({deadline}); "
                    "running lottery now"
                )
                try:
                    LotteryService.run_lottery(db, show.id)
                except Exception as e:
                    logger.error(f"Failed to run missed lottery for show {show.id}: {e}")
    finally:
        db.close()


def start_scheduler():
    """
    Start the scheduler and add jobs.
    Skips starting if in test environment.
    """
    # Skip scheduler in test environment
    if os.getenv("TESTING") == "1":
        logger.info("Skipping scheduler startup in test environment")
        return

    from app.config import settings

    _PT = "America/Los_Angeles"

    # Add daily feature bin sync job at 1 AM Pacific, ahead of the other jobs
    scheduler.add_job(
        sync_feature_bin,
        trigger=CronTrigger(hour=1, minute=0, timezone=_PT),
        id="feature_bin_sync",
        name="Sync feature bin from Google Sheet",
        replace_existing=True,
    )

    # Add daily KALX Live sync job at 1:30 AM Pacific, right after feature bin
    scheduler.add_job(
        sync_kalx_live,
        trigger=CronTrigger(hour=1, minute=30, timezone=_PT),
        id="kalx_live_sync",
        name="Sync KALX Live calendar",
        replace_existing=True,
    )

    # Add daily sync job at 2 AM Pacific
    scheduler.add_job(
        sync_users_from_airtable,
        trigger=CronTrigger(hour=2, minute=0, timezone=_PT),
        id="airtable_user_sync",
        name="Sync users from Airtable",
        replace_existing=True,
    )

    # Add daily job at 3 AM Pacific to clear elapsed DJ pre-assignments
    scheduler.add_job(
        expire_stale_dj_preassignments,
        trigger=CronTrigger(hour=3, minute=0, timezone=_PT),
        id="expire_stale_dj_preassignments",
        name="Expire stale DJ pre-assignments",
        replace_existing=True,
    )

    # Add daily job at 4 AM Pacific to notify venue owners of unclosed past shows
    scheduler.add_job(
        notify_unclosed_past_shows,
        trigger=CronTrigger(hour=4, minute=0, timezone=_PT),
        id="notify_unclosed_past_shows",
        name="Notify KALX promotions reps of unclosed past shows",
        replace_existing=True,
    )

    # Add Spinitron on-air schedule sync every hour (at :45, a minute no other
    # job uses, to avoid colliding with them)
    scheduler.add_job(
        sync_spinitron_schedule,
        trigger=CronTrigger(minute=45, timezone=_PT),
        id="spinitron_schedule_sync",
        name="Sync Spinitron on-air schedule",
        replace_existing=True,
    )

    # Look up new station ID names every 15 minutes; each run does nothing
    # unless KALX Overnights (no DJ) is on air
    from app.pass_giveaway.services import station_id_nightly

    scheduler.add_job(
        station_id_nightly.run_scheduled,
        trigger=CronTrigger(minute="5,20,35,50", timezone=_PT),
        id=station_id_nightly.JOB_ID,
        name="Look up new station ID names (only during KALX Overnights)",
        replace_existing=True,
    )

    # Roll analytics events older than 13 months into daily counts at 4:30 AM
    # Pacific
    scheduler.add_job(
        sync_spinitron_personas,
        trigger=CronTrigger(hour=2, minute=15, timezone=_PT),
        id="spinitron_persona_sync",
        name="Sync Spinitron personas and last playlists",
        replace_existing=True,
    )

    scheduler.add_job(
        roll_up_analytics_events,
        trigger=CronTrigger(hour=4, minute=30, timezone=_PT),
        id="analytics_rollup",
        name="Roll up analytics events older than 13 months",
        replace_existing=True,
    )

    if settings.directory_enabled:
        # Copy the Spinitron playlists the Sublist DJ shift requirement checks,
        # daily at 3:30 AM Pacific
        scheduler.add_job(
            sync_dj_shifts,
            trigger=CronTrigger(hour=3, minute=30, timezone=_PT),
            id="dj_shift_sync",
            name="Sync DJ shifts from Spinitron",
            replace_existing=True,
        )

    if settings.workforms_enabled:
        # Refresh the local copy of the Airtable workforms table daily at 2:30 AM
        # Pacific, after the Airtable sync has refreshed the department heads
        scheduler.add_job(
            refresh_workform_records,
            trigger=CronTrigger(hour=2, minute=30, timezone=_PT),
            id="workform_records_refresh",
            name="Refresh workforms from Airtable",
            replace_existing=True,
        )

        # Send KALX Workforms reminder and review emails daily at 9 AM Pacific
        scheduler.add_job(
            send_workform_emails,
            trigger=CronTrigger(hour=9, minute=0, timezone=_PT),
            id="workform_emails",
            name="Send workform reminder and review emails",
            replace_existing=True,
        )

    # Email the webmaster about problems. Not listed in KALX Staff Admin.
    from app.common.services import job_health, problem_alerts

    scheduler.add_job(
        problem_alerts.run_scheduled,
        trigger=IntervalTrigger(minutes=5),
        id="problem_alerts",
        name="Email the webmaster about problems",
        replace_existing=True,
    )

    scheduler.start()
    job_health.scheduler_started()
    logger.info(
        "Scheduler started - Feature bin sync at 1 AM PT, KALX Live sync at 1:30 AM PT,"
        " Airtable sync at 2 AM PT, stale preassignment expiry at 3 AM PT, unclosed past"
        " show notifications at 4 AM PT, analytics rollup at 4:30 AM PT, Spinitron"
        " schedule sync every hour at :45, station ID lookups every 15 minutes"
        " (during KALX Overnights only)"
        + (", DJ shift sync at 3:30 AM PT" if settings.directory_enabled else "")
        + (
            ", workforms refresh at 2:30 AM PT, workform emails at 9 AM PT"
            if settings.workforms_enabled
            else ""
        )
    )
    _reschedule_pending_auto_close_jobs()
    _reschedule_pending_lottery_jobs()


def shutdown_scheduler():
    """
    Shutdown the scheduler gracefully.
    """
    if scheduler.running:
        scheduler.shutdown()
        logger.info("Scheduler shut down")
