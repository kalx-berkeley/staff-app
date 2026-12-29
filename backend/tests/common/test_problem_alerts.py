"""Tests for the webmaster's problem alerts and the jobs' health."""

import logging
from datetime import datetime, timedelta, timezone

import httpx2 as httpx
import pytest
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.common.services import job_health, notification_service, problem_alerts
from app.common.services.job_registry import get_job
from app.config import settings
from app.models.job_log import JobLog
from app.models.problem import Problem
from app.models.staff import Staff

START = datetime(2026, 12, 18, 12, 0)
HOURLY_JOB = "spinitron_schedule_sync"
NIGHTLY_JOB = "airtable_user_sync"

log = logging.getLogger("app.test_problem_alerts")


@pytest.fixture
def now(monkeypatch):
    """The time the alerts see. Set ``now.at`` to change it."""

    class Clock:
        at = START

    monkeypatch.setattr(problem_alerts, "_now", lambda: Clock.at)
    # Jobs aren't overdue unless a test says so
    monkeypatch.setattr(job_health, "is_overdue", lambda job, last: False)
    monkeypatch.setattr(
        job_health,
        "interval",
        lambda job_id: timedelta(hours=1 if job_id == HOURLY_JOB else 24),
    )
    return Clock


@pytest.fixture
def emails(monkeypatch):
    """The emails sent, as (subject, body). Set ``emails.working = False`` to break it."""

    class Outbox(list):
        working = True

    sent = Outbox()

    def send_email(to_email, subject, body_text, **kwargs):
        if not sent.working:
            return False
        assert to_email == "web@example.com"
        sent.append((subject, body_text))
        return True

    monkeypatch.setattr(settings, "webmaster_email", "web@example.com")
    monkeypatch.setattr(notification_service, "send_email", send_email)
    return sent


@pytest.fixture(autouse=True)
def handler():
    """Catch this test's log lines the way the running app does."""
    problem_alerts._pending.clear()
    handler = problem_alerts.ProblemHandler()
    logging.getLogger("app").addHandler(handler)
    yield handler
    logging.getLogger("app").removeHandler(handler)
    problem_alerts._pending.clear()


def _spinitron_error(status: int = 502) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "https://spinitron.com/api/shows")
    return httpx.HTTPStatusError(
        f"Server error '{status}'", request=request, response=httpx.Response(status)
    )


def _fail(error: Exception, message="It broke", level=logging.ERROR, job_id=None):
    """Log *error* as the app does when it catches one."""
    try:
        raise error
    except Exception as e:
        log.log(level, f"{message}: {e}", extra={"job_id": job_id} if job_id else None)


def _spinitron_down(**kwargs):
    """Fail as SpinitronService does: a RuntimeError caused by the HTTP error."""
    try:
        try:
            raise _spinitron_error()
        except httpx.HTTPStatusError as e:
            raise RuntimeError("Spinitron API error 502: <!DOCTYPE html>\n<html>") from e
    except RuntimeError as e:
        _fail(e, **kwargs)


@pytest.fixture
def happen(monkeypatch, now, db: Session):
    """Make something fail at a time, then run the check."""

    def happen(at: datetime, failure, *args, **kwargs):
        now.at = at
        failure(*args, **kwargs)
        for occurrences in problem_alerts._pending.values():
            occurrences.first_at = occurrences.last_at = at
        problem_alerts.process(db)

    return happen


def test_a_bug_is_emailed_once_then_daily_then_when_it_stops(
    db: Session, now, emails, happen
):
    happen(START, _fail, ValueError("bad"))
    assert [s for s, _ in emails] == ["Problem: It broke: bad"]
    assert "Happened once" in emails[0][1]

    for hour in range(1, 24):
        happen(START + timedelta(hours=hour), _fail, ValueError("bad"))
    assert len(emails) == 1

    happen(START + timedelta(hours=24), _fail, ValueError("bad"))
    assert emails[-1][0] == "Still happening: It broke: bad"
    assert "Happened 25 times since Fri, Dec 18, 2026" in emails[-1][1]

    now.at = START + timedelta(hours=49)
    problem_alerts.process(db)
    assert len(emails) == 2
    now.at = START + timedelta(hours=51)
    problem_alerts.process(db)
    assert emails[-1][0] == "Fixed: It broke: bad"

    now.at += timedelta(days=1)
    problem_alerts.process(db)
    assert len(emails) == 3

    # Back again: a new problem, counted from now
    happen(now.at, _fail, ValueError("bad"))
    assert emails[-1][0] == "Problem: It broke: bad"
    assert "Happened once" in emails[-1][1]


def test_many_new_problems_are_one_email(db: Session, now, emails):
    log.error("First thing broke")
    log.error("Second thing broke")
    problem_alerts.process(db)

    assert [s for s, _ in emails] == ["Problem: First thing broke (and 1 more)"]
    assert "Second thing broke" in emails[0][1]


def test_a_brief_outage_of_a_service_sends_nothing(emails, happen):
    for minute in range(0, 40, 5):
        happen(START + timedelta(minutes=minute), _spinitron_down)

    assert emails == []


def test_a_lasting_outage_of_a_service_is_emailed(emails, happen):
    for minute in (0, 30, 60):
        happen(START + timedelta(minutes=minute), _spinitron_down)

    assert [s for s, _ in emails] == [
        "Problem: It broke: Spinitron API error 502: <!DOCTYPE html>"
    ]
    assert "An outside service seems to be failing" in emails[0][1]


def test_an_outage_only_logged_as_a_warning_is_noticed_too(emails, happen):
    for minute in (0, 20, 40, 60):
        happen(START + timedelta(minutes=minute), _spinitron_down, level=logging.WARNING)
    assert emails == []
    happen(START + timedelta(minutes=80), _spinitron_down, level=logging.WARNING)

    assert len(emails) == 1


@pytest.mark.parametrize(
    "failure",
    [
        lambda: _fail(ValueError("odd"), level=logging.WARNING),
        lambda: _fail(_spinitron_error(404), level=logging.WARNING),
        lambda: log.warning("Something to know"),
    ],
    ids=["not-a-service", "not-found", "no-exception"],
)
def test_ordinary_warnings_are_not_problems(failure):
    failure()

    assert problem_alerts._pending == {}


def test_a_nightly_job_is_emailed_the_first_time_and_fixed_when_it_succeeds(
    db: Session, now, emails, happen
):
    happen(START, _spinitron_down, job_id=NIGHTLY_JOB)
    assert [s for s, _ in emails] == ["Problem: Sync users from Airtable: failed"]

    now.at = START + timedelta(hours=2)
    db.add(JobLog(job_id=NIGHTLY_JOB, trigger="manual", ran_at=now.at))
    db.commit()
    problem_alerts.process(db)

    assert emails[-1][0] == "Fixed: Sync users from Airtable: failed"


def test_an_hourly_job_is_emailed_on_its_second_failure_in_a_row(
    db: Session, now, emails, happen
):
    happen(START, _spinitron_down, job_id=HOURLY_JOB)
    db.add(
        JobLog(job_id=HOURLY_JOB, trigger="scheduled", ran_at=START + timedelta(hours=1))
    )
    db.commit()
    now.at = START + timedelta(hours=1, minutes=5)
    problem_alerts.process(db)
    happen(START + timedelta(hours=2), _spinitron_down, job_id=HOURLY_JOB)
    assert emails == []

    happen(START + timedelta(hours=3), _spinitron_down, job_id=HOURLY_JOB)
    assert [s for s, _ in emails] == ["Problem: Sync Spinitron on-air schedule: failed"]


def test_a_failure_logged_twice_on_its_way_up_counts_once():
    error = RuntimeError("no Airtable")
    _fail(error, message="Fetching records failed")
    _fail(error, message="Scheduled sync failed", job_id=NIGHTLY_JOB)
    _fail(error, message="And again")

    assert list(problem_alerts._pending) == [f"job:{NIGHTLY_JOB}"]
    assert problem_alerts._pending[f"job:{NIGHTLY_JOB}"].count == 1


def test_the_same_problem_with_different_details_is_grouped():
    log.error("Failed to close show 12: too late")
    log.error("Failed to close show 340: too early")

    [occurrences] = problem_alerts._pending.values()
    assert occurrences.count == 2


def test_an_email_that_cannot_be_sent_is_tried_again(db: Session, now, emails):
    emails.working = False
    log.error("It broke")
    problem_alerts.process(db)
    emails.working = True
    now.at += timedelta(minutes=5)
    problem_alerts.process(db)

    assert [s for s, _ in emails] == ["Problem: It broke"]


def test_messages_leave_out_personal_details():
    cleaned = problem_alerts.clean_message(
        "Unexpected error on http://staff.example.com/api/winners?phone=5105550123:"
        " to=sam@example.com (510) 555-0123, 510-555-0123\n[parameters: ('Sam',)]"
    )

    assert (
        cleaned
        == "Unexpected error on http://staff.example.com/api/winners:"
        " to=[email] [phone], [phone]"
    )


def test_a_broken_database_keeps_the_counts_and_is_emailed(
    db: Session, now, emails, monkeypatch
):
    monkeypatch.setattr("app.database.SessionLocal", lambda: db)
    monkeypatch.setattr(problem_alerts, "_database_alert_at", None)

    def broken(*args):
        raise OperationalError("INSERT", {}, Exception("disk is full"))

    log.error("It broke")
    with monkeypatch.context() as m:
        m.setattr(problem_alerts, "_save", broken)
        problem_alerts.run_scheduled()
        problem_alerts.run_scheduled()

    assert [s for s, _ in emails] == ["Problem: the staff app's database isn't working"]
    assert any(o.message == "It broke" for o in problem_alerts._pending.values())


# ── Overdue jobs ──────────────────────────────────────────────────────────────


@pytest.fixture
def schedule(monkeypatch):
    """A scheduler with the hourly job in it, and Spinitron set up."""
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        lambda: None,
        trigger=CronTrigger(minute=45, timezone="America/Los_Angeles"),
        id=HOURLY_JOB,
    )
    monkeypatch.setattr("app.scheduler.scheduler", scheduler)
    monkeypatch.setattr(settings, "spinitron_api_key", "key")
    monkeypatch.setattr(job_health, "_started_at", None)


def _ago(**kwargs) -> datetime:
    return datetime.now(timezone.utc) - timedelta(**kwargs)


def test_when_a_job_is_overdue(schedule, monkeypatch):
    job = get_job(HOURLY_JOB)

    assert job_health.interval(HOURLY_JOB) == timedelta(hours=1)
    assert not job_health.is_overdue(job, _ago(hours=2, minutes=50))
    assert job_health.is_overdue(job, _ago(hours=3, minutes=5))
    # Never run: counted from when the scheduler started
    assert not job_health.is_overdue(job, None)
    monkeypatch.setattr(job_health, "_started_at", _ago(hours=4))
    assert job_health.is_overdue(job, None)
    # Not set up here
    monkeypatch.setattr(settings, "spinitron_api_key", None)
    assert not job_health.is_overdue(job, _ago(days=9))


def test_an_overdue_job_is_emailed_until_it_runs(
    db: Session, schedule, emails, monkeypatch
):
    db.add(JobLog(job_id=HOURLY_JOB, trigger="scheduled", ran_at=_ago(hours=5)))
    db.commit()
    problem_alerts.process(db)
    problem_alerts.process(db)

    assert [s for s, _ in emails] == ["Problem: Sync Spinitron on-air schedule: overdue"]
    assert "It hasn't run since" in emails[0][1]

    db.add(JobLog(job_id=HOURLY_JOB, trigger="scheduled"))
    db.commit()
    problem_alerts.process(db)
    assert emails[-1][0] == "Fixed: Sync Spinitron on-air schedule: overdue"


def test_job_statuses_say_what_is_wrong(
    client: TestClient, db: Session, schedule, monkeypatch
):
    monkeypatch.setattr(settings, "site_admin_emails", "admin@example.com")
    db.add(Staff(email="admin@example.com", name="A", phone="", lifecycle="Staffer"))
    db.add(JobLog(job_id=HOURLY_JOB, trigger="scheduled", ran_at=_ago(days=10)))
    failed_at = _ago(minutes=30).replace(tzinfo=None)
    db.add(
        Problem(
            key=f"job:{HOURLY_JOB}",
            job_id=HOURLY_JOB,
            message="Spinitron API error 502",
            patience="job",
            first_seen_at=failed_at - timedelta(days=9),
            last_seen_at=failed_at,
        )
    )
    db.commit()

    def status() -> dict:
        response = client.get(
            "/api/admin/job-statuses", headers={"X-Forwarded-User": "admin@example.com"}
        )
        return next(job for job in response.json() if job["id"] == HOURLY_JOB)

    failing = status()
    assert failing["overdue"] is True
    assert failing["failure_reason"] == "Spinitron API error 502"
    assert failing["failing_since"].endswith("Z")

    # Fixed as soon as it succeeds, without waiting for the next check
    db.add(JobLog(job_id=HOURLY_JOB, trigger="manual"))
    db.commit()
    fixed = status()
    assert fixed["overdue"] is False
    assert fixed["failure_reason"] is None
    assert fixed["failing_since"] is None
