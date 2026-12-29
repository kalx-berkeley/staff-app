"""The pass giveaway's scheduled jobs, as listed in KALX Staff Admin."""

from sqlalchemy.orm import Session

from app.common.areas import PASS_GIVEAWAY_AREA
from app.common.schemas.admin import JobRunResult
from app.common.services.job_registry import AdminJob
from app.config import settings
from app.pass_giveaway.services.feature_bin_service import FeatureBinService
from app.pass_giveaway.services.kalx_live_service import KalxLiveService
from app.pass_giveaway.services.pass_service import PassService
from app.pass_giveaway.services.show_service import ShowService
from app.pass_giveaway.services.spinitron_schedule_service import (
    SpinitronScheduleService,
)
from app.pass_giveaway.services import station_id_nightly


async def _run_feature_bin_sync(db: Session) -> JobRunResult:
    if not FeatureBinService.is_configured():
        return JobRunResult(
            success=False,
            message=(
                "Feature bin sheet not configured — set FEATURE_BIN_SHEET_ID and"
                " FEATURE_BIN_SHEET_GID"
            ),
        )
    count = FeatureBinService.sync_feature_bin(db, trigger="manual")
    return JobRunResult(success=True, message=f"Synced {count} feature bin release(s)")


async def _run_kalx_live_sync(db: Session) -> JobRunResult:
    if not KalxLiveService.is_configured():
        return JobRunResult(
            success=False,
            message="KALX Live calendar not configured — set KALX_LIVE_CALENDAR_ID",
        )
    count = KalxLiveService.sync_kalx_live(db, trigger="manual")
    return JobRunResult(success=True, message=f"Synced {count} KALX Live appearance(s)")


async def _run_expire_stale_dj_preassignments(db: Session) -> JobRunResult:
    expired = PassService.expire_stale_preassignments(db, trigger="manual")
    return JobRunResult(success=True, message=f"Expired {len(expired)} pre-assignment(s)")


async def _run_notify_unclosed_past_shows(db: Session) -> JobRunResult:
    count = ShowService.notify_unclosed_past_shows(db, trigger="manual")
    return JobRunResult(
        success=True,
        message=f"Notified KALX promotions reps for {count} unclosed past show(s)",
    )


async def _run_spinitron_schedule_sync(db: Session) -> JobRunResult:
    if not settings.spinitron_api_key:
        return JobRunResult(
            success=False,
            message="Spinitron not configured — set SPINITRON_API_KEY",
        )
    count = await SpinitronScheduleService.sync_schedule(db, trigger="manual")
    return JobRunResult(
        success=True, message=f"Cached {count} Spinitron show(s)/playlist(s)"
    )


async def _run_station_id_lookups(db: Session) -> JobRunResult:
    return await station_id_nightly.run(db, trigger="manual")


ADMIN_JOBS = [
    AdminJob(
        id="feature_bin_sync",
        name="Sync feature bin from Google Sheet",
        area=PASS_GIVEAWAY_AREA,
        run=_run_feature_bin_sync,
        expected=FeatureBinService.is_configured,
    ),
    AdminJob(
        id="kalx_live_sync",
        name="Sync KALX Live calendar",
        area=PASS_GIVEAWAY_AREA,
        run=_run_kalx_live_sync,
        expected=KalxLiveService.is_configured,
    ),
    AdminJob(
        id="expire_stale_dj_preassignments",
        name="Expire stale DJ pre-assignments",
        area=PASS_GIVEAWAY_AREA,
        run=_run_expire_stale_dj_preassignments,
    ),
    AdminJob(
        id="notify_unclosed_past_shows",
        name="Notify KALX promotions reps of unclosed past shows",
        area=PASS_GIVEAWAY_AREA,
        run=_run_notify_unclosed_past_shows,
    ),
    AdminJob(
        id="spinitron_schedule_sync",
        name="Sync Spinitron on-air schedule",
        area=PASS_GIVEAWAY_AREA,
        run=_run_spinitron_schedule_sync,
        expected=lambda: bool(settings.spinitron_api_key),
    ),
    AdminJob(
        id=station_id_nightly.JOB_ID,
        name="Look up new station ID names (only during KALX Overnights)",
        area=PASS_GIVEAWAY_AREA,
        run=_run_station_id_lookups,
        # Only logs a run when names are waiting and no DJ is on air
        expected=lambda: False,
    ),
]
