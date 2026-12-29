"""Whether the scheduled jobs are succeeding as often as they should."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.common.pacific_time import as_utc
from app.common.services.job_registry import AdminJob
from app.models.job_log import JobLog

# How long after a job should have succeeded again it's overdue
OVERDUE_GRACE = timedelta(hours=2)

# When this process started its scheduler. A job that has never run is
# overdue counting from here.
_started_at: Optional[datetime] = None

# When the scheduler last ran the problem check, which is every 5 minutes
_checked_at: Optional[datetime] = None
# How long without one means the scheduler has stopped
CHECK_OVERDUE_AFTER = timedelta(minutes=15)


def scheduler_started() -> None:
    """Note that the scheduler is running from now on."""
    global _started_at
    _started_at = datetime.now(timezone.utc)


def check_ran() -> None:
    """Note that the scheduler is running the problem check now."""
    global _checked_at
    _checked_at = datetime.now(timezone.utc)


def scheduler_is_running() -> bool:
    """Whether the scheduler started, and has run a job recently."""
    latest = _checked_at or _started_at
    return latest is not None and (
        datetime.now(timezone.utc) - latest < CHECK_OVERDUE_AFTER
    )


def last_success(db: Session, job_id: str) -> Optional[datetime]:
    """When the job last ran without failing, or None if it never has."""
    ran_at = (
        db.query(JobLog.ran_at)
        .filter(JobLog.job_id == job_id)
        .order_by(JobLog.ran_at.desc())
        .limit(1)
        .scalar()
    )
    return as_utc(ran_at) if ran_at else None


def interval(job_id: str) -> Optional[timedelta]:
    """The time between a job's scheduled runs, or None if it isn't scheduled."""
    from app.scheduler import scheduler

    scheduled = scheduler.get_job(job_id)
    if scheduled is None:
        return None
    first = scheduled.trigger.get_next_fire_time(None, datetime.now(timezone.utc))
    if first is None:
        return None
    second = scheduled.trigger.get_next_fire_time(first, first + timedelta(microseconds=1))
    if second is None:
        return None
    # Subtracted in UTC: two times in the same zone ignore a clock change
    return second.astimezone(timezone.utc) - first.astimezone(timezone.utc)


def is_overdue(job: AdminJob, last: Optional[datetime]) -> bool:
    """
    Whether *job* should have succeeded again by now.

    :param job: The job.
    :param last: When it last succeeded (`last_success`).
    """
    since = last or _started_at
    if since is None or not job.expected():
        return False
    every = interval(job.id)
    if every is None:
        return False
    return datetime.now(timezone.utc) - since > every + OVERDUE_GRACE
