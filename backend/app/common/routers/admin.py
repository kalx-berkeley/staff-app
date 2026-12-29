"""
App-wide admin API endpoints (KALX Staff Admin): scheduled jobs, the audit
log and staging user impersonation.

Site admins (`get_site_admin`) can use all of it. Promotions admins can also
see the scheduled jobs, without running them, and the pass giveaway's audit
log entries (`get_site_or_promotions_admin`).
"""

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth import (
    RECRUIT,
    _is_promotions_staff,
    current_staff_filter,
    get_site_admin,
    get_site_or_promotions_admin,
    is_site_admin,
    require_authentication,
)
from app.common.areas import PASS_GIVEAWAY_AREA
from app.common.schemas.admin import (
    AuditLogFilterOptions,
    AuditLogItem,
    ImpersonateRequest,
    JobRunResult,
    JobStatus,
    UserListItem,
)
from app.common.pacific_time import as_utc
from app.common.services import job_health
from app.common.services.job_registry import get_job, registered_jobs
from app.config import settings
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.impersonation_session import ImpersonationSession
from app.models.problem import Problem
from app.models.staff import Staff
from app.scheduler import scheduler

router = APIRouter(prefix="/api/admin", tags=["admin"])

_LA = ZoneInfo("America/Los_Angeles")


def _require_staging():
    if settings.environment != "staging":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint is only available in the staging environment",
        )


@router.get("/users", response_model=list[UserListItem])
def list_all_users(
    admin: Staff = Depends(get_site_admin),
    db: Session = Depends(get_db),
) -> list[UserListItem]:
    """
    List all current (Recruit or Staffer) users, promotions staff first, for the
    impersonation UI.
    """
    _require_staging()

    current_staff = (
        db.query(Staff).filter(current_staff_filter()).order_by(Staff.name).all()
    )
    promotions = [s for s in current_staff if _is_promotions_staff(s)]
    staff = [s for s in current_staff if not _is_promotions_staff(s)]
    return [
        UserListItem(
            email=s.email,
            name=s.name,
            role=role,
            is_recruit=s.lifecycle == RECRUIT,
        )
        for role, members in (("promotions", promotions), ("staff", staff))
        for s in members
    ]


@router.get("/job-statuses", response_model=list[JobStatus])
def get_job_statuses(
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> list[JobStatus]:
    """
    Return last-run and next-scheduled times for every registered job, and
    whether it's failing or overdue. Failures take up to 5 minutes to show.
    """
    failures = {
        problem.job_id: problem
        for problem in db.query(Problem).filter(
            Problem.job_id.isnot(None),
            Problem.resolved_at.is_(None),
            Problem.overdue.is_(False),
        )
    }
    statuses = []
    for job in registered_jobs():
        last_run = job_health.last_success(db, job.id)
        last_run_at = last_run.isoformat() if last_run else None
        failure = failures.get(job.id)
        if failure and last_run and last_run > as_utc(failure.last_seen_at):
            failure = None  # It has succeeded since

        next_run_at = None
        try:
            scheduled = scheduler.get_job(job.id)
            if scheduled and scheduled.next_run_time:
                next_run_at = scheduled.next_run_time.isoformat()
        except Exception:
            pass

        statuses.append(
            JobStatus(
                id=job.id,
                name=job.name,
                area=job.area,
                can_run=job.run is not None,
                last_run_at=last_run_at,
                next_run_at=next_run_at,
                failing_since=failure.first_seen_at if failure else None,
                failure_reason=failure.message if failure else None,
                overdue=job_health.is_overdue(job, last_run),
            )
        )
    return statuses


@router.post("/jobs/{job_id}/run", response_model=JobRunResult)
async def run_job(
    job_id: str,
    admin: Staff = Depends(get_site_admin),
    db: Session = Depends(get_db),
) -> JobRunResult:
    """Run a registered job now."""
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Unknown job: {job_id}")
    if job.run is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{job.name} can't be run by hand",
        )
    return await job.run(db)


@router.post("/impersonate")
def start_impersonation(
    request: ImpersonateRequest,
    admin: Staff = Depends(get_site_admin),
    db: Session = Depends(get_db),
):
    """Begin impersonating another user (staging only)."""
    _require_staging()

    # Remove any existing impersonation session for this user
    db.query(ImpersonationSession).filter(
        ImpersonationSession.real_email == admin.email
    ).delete()

    session = ImpersonationSession(
        real_email=admin.email,
        impersonated_email=request.email,
        impersonate_dj_network=request.is_dj_network,
        impersonate_station_office_network=request.is_station_office_network,
    )
    db.add(session)
    db.commit()
    return {
        "status": "ok",
        "impersonating": request.email,
        "is_dj_network": request.is_dj_network,
        "is_station_office_network": request.is_station_office_network,
    }


@router.delete("/impersonate")
def end_impersonation(
    email: str = Depends(require_authentication),
    db: Session = Depends(get_db),
):
    """
    End impersonation and return to own identity (staging only).

    Anyone signed in may end their own impersonation, so it can always be
    ended, even by someone who has stopped being an admin.
    """
    _require_staging()
    db.query(ImpersonationSession).filter(ImpersonationSession.real_email == email).delete()
    db.commit()
    return {"status": "ok"}


def _visible_audit_log(db: Session, admin: Staff):
    """The audit log entries *admin* may see: everything for site admins, only
    the pass giveaway's for promotions admins."""
    query = db.query(AuditLog)
    if not is_site_admin(db, admin):
        query = query.filter(AuditLog.area == PASS_GIVEAWAY_AREA)
    return query


@router.get("/audit-log/filter-options", response_model=AuditLogFilterOptions)
def get_audit_log_filter_options(
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
) -> AuditLogFilterOptions:
    """
    The event types, actor emails and actor roles in the audit log entries the
    admin can see, for the filters' autocomplete and role menu.
    """
    visible = _visible_audit_log(db, admin)

    def distinct(column) -> list[str]:
        rows = visible.with_entities(column).filter(column.isnot(None)).distinct()
        return sorted(value for (value,) in rows if value)

    return AuditLogFilterOptions(
        event_types=distinct(AuditLog.event_type),
        actor_emails=distinct(AuditLog.actor_email),
        actor_roles=distinct(AuditLog.actor_role),
    )


@router.get("/audit-log", response_model=list[AuditLogItem])
def get_audit_log(
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
    event_type: str | None = Query(None),
    area: str | None = Query(None),
    actor_email: str | None = Query(None),
    actor_role: str | None = Query(None),
    entity_type: str | None = Query(None),
    entity_id: int | None = Query(None),
    since: date | None = Query(None),
    until: date | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> list[AuditLogItem]:
    """
    Query the audit log.

    Supports filtering by event_type, area, actor_email, actor_role,
    entity_type/id, and date range.
    since/until are interpreted as Pacific-time calendar dates (inclusive on both ends).
    Returns entries newest-first. Promotions admins who aren't site admins only
    get the pass giveaway's entries.
    """
    query = _visible_audit_log(db, admin)
    if event_type:
        query = query.filter(AuditLog.event_type == event_type)
    if area:
        query = query.filter(AuditLog.area == area)
    if actor_email:
        query = query.filter(AuditLog.actor_email == actor_email)
    if actor_role:
        query = query.filter(AuditLog.actor_role == actor_role)
    if entity_type:
        query = query.filter(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        query = query.filter(AuditLog.entity_id == entity_id)
    if since:
        since_utc = (
            datetime.combine(since, time.min, tzinfo=_LA)
            .astimezone(timezone.utc)
            .replace(tzinfo=None)
        )
        query = query.filter(AuditLog.occurred_at >= since_utc)
    if until:
        until_utc = (
            datetime.combine(until, time.max, tzinfo=_LA)
            .astimezone(timezone.utc)
            .replace(tzinfo=None)
        )
        query = query.filter(AuditLog.occurred_at <= until_utc)
    rows = query.order_by(AuditLog.occurred_at.desc()).offset(offset).limit(limit).all()
    return [
        AuditLogItem(
            id=r.id,
            occurred_at=r.occurred_at,
            event_type=r.event_type,
            area=r.area,
            actor_email=r.actor_email,
            actor_role=r.actor_role,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            details=r.details,
        )
        for r in rows
    ]
