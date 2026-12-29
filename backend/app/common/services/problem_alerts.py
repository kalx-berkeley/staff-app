"""
Emails the webmaster when something starts going wrong on the site, daily
while it keeps happening, and when it stops
(docs/common/specs/problem-alerts/plan.md).

`ProblemHandler` counts the errors the app logs, in memory. `process`, run
every few minutes by the scheduler, saves them to the `problems` table, checks
for overdue jobs, and sends at most one email.

Nothing has to report a problem: logging an error is enough. A scheduled job
adds ``extra={"job_id": ...}`` so its failures are shown with the job.
"""

import logging
import os
import re
import sys
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, NamedTuple, Optional

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.common.areas import COMMON_AREA
from app.common.pacific_time import as_utc, format_pacific_datetime
from app.common.services import job_health, notification_service
from app.common.services.job_registry import get_job, registered_jobs
from app.config import settings
from app.models.problem import Problem

logger = logging.getLogger(__name__)

APP_DIR = str(Path(__file__).resolve().parents[2]) + os.sep

# Kinds of problem kept in memory between runs of `process`
MAX_PENDING = 200
# Problems of each sort listed in one email
MAX_LISTED = 20
MAX_MESSAGE_LENGTH = 300

REMIND_AFTER = timedelta(hours=24)
# Longer than a day, so a nightly failure isn't "fixed" between nights
QUIET_AFTER = timedelta(hours=26)
KEEP_RESOLVED = timedelta(days=90)
DATABASE_ALERT_EVERY = timedelta(hours=12)


class Patience(NamedTuple):
    """How much of a problem there has to be before it's emailed."""

    min_count: int
    min_duration: timedelta
    # Before it's emailed, a gap this long starts the count again
    forget_after: timedelta


# An hour, less a little so that two runs of an hourly job are far enough apart
_AN_HOUR = timedelta(minutes=55)
PATIENCE = {
    "none": Patience(1, timedelta(0), QUIET_AFTER),
    # An outside service is failing...
    "job": Patience(2, _AN_HOUR, timedelta(hours=3)),
    "service": Patience(3, _AN_HOUR, QUIET_AFTER),
    # ...but the site carried on without it
    "service_warning": Patience(5, _AN_HOUR, timedelta(minutes=90)),
}

# Libraries that talk to other servers. Their exceptions mean an outside
# service (or the network) is failing, not that the app has a bug.
_OUTSIDE_LIBRARIES = {
    "httpx",
    "httpx2",
    "httpcore",
    "httpcore2",
    "requests",
    "urllib",
    "urllib3",
    "musicbrainzngs",
    "smtplib",
}


@dataclass
class _Occurrences:
    """One kind of problem, counted since `process` last ran."""

    message: str
    job_id: Optional[str]
    patience: str
    count: int
    first_at: datetime
    last_at: datetime


_lock = threading.Lock()
_pending: dict[str, _Occurrences] = {}
_database_alert_at: Optional[datetime] = None


def _now() -> datetime:
    """The time now in UTC, naive like the database's."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ── Catching problems ─────────────────────────────────────────────────────────


def _chain(exc: Optional[BaseException]) -> Iterator[BaseException]:
    """An exception and the ones that led to it."""
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        yield exc
        exc = exc.__cause__ or exc.__context__


def _outside_error(exc: Optional[BaseException]) -> Optional[BaseException]:
    """The outside service's or network's error behind *exc*, if there's one."""
    for error in _chain(exc):
        library = type(error).__module__.partition(".")[0]
        if library in _OUTSIDE_LIBRARIES or isinstance(
            error, (ConnectionError, TimeoutError)
        ):
            return error
    return None


def _is_not_found(error: BaseException) -> bool:
    """Whether a service answered that a request was wrong, such as "not found"."""
    status = getattr(getattr(error, "response", None), "status_code", None)
    if status is None:
        status = getattr(error, "code", None)
    return isinstance(status, int) and 400 <= status < 500 and status not in (401, 403, 429)


def _raised_at(exc: BaseException) -> Optional[str]:
    """The file and function in the app that *exc* came from."""
    place = None
    tb = exc.__traceback__
    while tb is not None:
        code = tb.tb_frame.f_code
        if code.co_filename.startswith(APP_DIR):
            place = f"{code.co_filename.removeprefix(APP_DIR)}:{code.co_name}"
        tb = tb.tb_next
    return place


def clean_message(text: str) -> str:
    """The first line of *text*, shortened and without personal details."""
    line = (text.strip().splitlines() or [""])[0]
    line = re.sub(r"(https?://[^\s?'\"]+)\?[^\s'\"]*?(?=:?(?:[\s'\"]|$))", r"\1", line)
    line = re.sub(r"[^\s@=<>'\"(]+@[\w-]+(\.[\w-]+)+", "[email]", line)
    line = re.sub(
        r"(?<![\w.-])(\+?1[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?![\w-])",
        "[phone]",
        line,
    )
    if len(line) > MAX_MESSAGE_LENGTH:
        line = line[: MAX_MESSAGE_LENGTH - 1] + "…"
    return line


def describe(record: logging.LogRecord) -> Optional[tuple[str, _Occurrences]]:
    """
    What problem a log record is about: its key and one occurrence.

    :param record: A record of WARNING or above.
    :returns: None if it isn't a problem, or was already counted.
    """
    # Many places log an error without exc_info while handling an exception
    exc = record.exc_info[1] if record.exc_info else sys.exc_info()[1]
    outside = _outside_error(exc)
    if record.levelno < logging.ERROR and (outside is None or _is_not_found(outside)):
        return None

    message = clean_message(record.getMessage())
    job_id = getattr(record, "job_id", None)
    # An error can be logged where it happens and again further up
    counted_as = next(
        (e._problem_key for e in _chain(exc) if hasattr(e, "_problem_key")), None
    )
    if counted_as is not None:
        if job_id is None:
            return None
        _uncount(counted_as)

    place = _raised_at(exc) if exc is not None else None
    if job_id is not None:
        key = f"job:{job_id}"
    elif exc is not None and place is not None:
        key = f"{place}:{type(exc).__name__}"
    else:
        # Up to the first part that varies
        fixed = re.split(r"[:({\[\"'\d]", message)[0].strip()
        key = f"{record.name}:{record.funcName}:{fixed}"

    if exc is not None:
        try:
            exc._problem_key = key  # type: ignore[attr-defined]
        except AttributeError:
            pass  # Some built-in exceptions can't be marked

    if outside is None:
        patience = "none"
    elif record.levelno < logging.ERROR:
        patience = "service_warning"
    else:
        patience = "service"
    at = datetime.fromtimestamp(record.created, timezone.utc).replace(tzinfo=None)
    return key, _Occurrences(message, job_id, patience, 1, at, at)


def _uncount(key: str) -> None:
    """Take back one occurrence, now counted as part of a job's failure."""
    with _lock:
        counted = _pending.get(key)
        if counted is None:
            return
        counted.count -= 1
        if counted.count == 0:
            del _pending[key]


def _count(key: str, new: _Occurrences) -> None:
    """Add occurrences to the ones waiting for `process`."""
    with _lock:
        counted = _pending.get(key)
        if counted is None:
            if len(_pending) < MAX_PENDING:
                _pending[key] = new
            return
        counted.count += new.count
        counted.first_at = min(counted.first_at, new.first_at)
        if new.last_at >= counted.last_at:
            counted.last_at = new.last_at
            counted.message = new.message
            counted.patience = new.patience


class ProblemHandler(logging.Handler):
    """Counts the problems in the app's log lines, for `process` to save."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)

    def emit(self, record: logging.LogRecord) -> None:
        """Count *record*. Never touches the database: a request may be using it."""
        try:
            found = describe(record)
            if found is not None:
                _count(*found)
        except Exception:
            self.handleError(record)


def install() -> None:
    """Start counting the errors the app logs. Does nothing in tests."""
    if os.getenv("TESTING") == "1":
        return
    root = logging.getLogger()
    if not any(isinstance(h, ProblemHandler) for h in root.handlers):
        root.addHandler(ProblemHandler())


# ── Saving them and emailing ──────────────────────────────────────────────────


def _save(db: Session, key: str, new: _Occurrences) -> None:
    """Add occurrences to the problem's row, starting it again if it was over."""
    patience = new.patience
    if new.job_id is not None and patience != "none":
        # A nightly job's failure matters the first time: the next try is a
        # day away
        every = job_health.interval(new.job_id)
        patience = "job" if every and every <= timedelta(hours=2) else "none"

    row = db.query(Problem).filter(Problem.key == key).first()
    if row is None:
        row = Problem(key=key, job_id=new.job_id)
        db.add(row)
        starts_again = True
    else:
        gap = new.first_at - row.last_seen_at
        starts_again = row.resolved_at is not None or (
            row.emailed_at is None and gap > PATIENCE[patience].forget_after
        )
    if starts_again:
        row.first_seen_at = new.first_at
        row.count = 0
        row.emailed_at = None
        row.resolved_at = None
    row.count += new.count
    row.last_seen_at = new.last_at
    row.message = new.message
    row.patience = patience
    row.overdue = False


def _add_overdue_jobs(db: Session, now: datetime) -> None:
    """Add a problem for each overdue job that doesn't have one."""
    for job in registered_jobs():
        last = job_health.last_success(db, job.id)
        if not job_health.is_overdue(job, last):
            continue
        key = f"job:{job.id}"
        row = db.query(Problem).filter(Problem.key == key).first()
        if row is not None and row.resolved_at is None:
            continue
        when = f"since {format_pacific_datetime(last)}" if last else "yet"
        _save(db, key, _Occurrences(f"It hasn't run {when}.", job.id, "none", 1, now, now))
        db.flush()
        row = db.query(Problem).filter(Problem.key == key).one()
        row.overdue = True


def _is_over(db: Session, row: Problem, now: datetime) -> bool:
    """Whether a problem has stopped."""
    if row.job_id is not None:
        if get_job(row.job_id) is None:
            return True
        last = job_health.last_success(db, row.job_id)
        return last is not None and last > as_utc(row.last_seen_at)
    return now - row.last_seen_at > QUIET_AFTER


def _is_worth_emailing(row: Problem) -> bool:
    """Whether a problem has gone on long enough for its first email."""
    patience = PATIENCE[row.patience]
    return (
        row.count >= patience.min_count
        and row.last_seen_at - row.first_seen_at >= patience.min_duration
    )


def process(db: Session) -> None:
    """
    Save the problems counted since the last run, and email the webmaster
    about new, continuing and fixed ones.

    :param db: Database session.
    """
    with _lock:
        counted = dict(_pending)
        _pending.clear()
    now = _now()
    try:
        for key, occurrences in counted.items():
            _save(db, key, occurrences)
        db.flush()
        _add_overdue_jobs(db, now)
        db.query(Problem).filter(Problem.resolved_at < now - KEEP_RESOLVED).delete()
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        for key, occurrences in counted.items():
            _count(key, occurrences)
        raise

    new: list[Problem] = []
    continuing: list[Problem] = []
    fixed: list[Problem] = []
    rows = db.query(Problem).filter(Problem.resolved_at.is_(None))
    for row in rows.order_by(Problem.first_seen_at).all():
        if _is_over(db, row, now):
            if row.emailed_at is None:
                row.resolved_at = now
            else:
                fixed.append(row)
        elif row.emailed_at is None:
            if _is_worth_emailing(row):
                new.append(row)
        elif row.last_seen_at > row.emailed_at or row.job_id is not None:
            continuing.append(row)
    db.commit()

    if not any(row.emailed_at <= now - REMIND_AFTER for row in continuing):
        continuing = []
    if not (new or continuing or fixed):
        return
    if settings.webmaster_email and not notification_service.send_email(
        to_email=settings.webmaster_email,
        subject=_subject(new, continuing, fixed),
        body_text=_body(new, continuing, fixed),
        area=COMMON_AREA,
    ):
        return  # Tried again next time
    for row in new + continuing:
        row.emailed_at = now
    for row in fixed:
        row.resolved_at = now
    db.commit()


def _title(row: Problem) -> str:
    """One line saying what's wrong."""
    if row.job_id is None:
        return row.message
    job = get_job(row.job_id)
    name = job.name if job else row.job_id
    return f"{name}: {'overdue' if row.overdue else 'failed'}"


def _subject(new: list[Problem], continuing: list[Problem], fixed: list[Problem]) -> str:
    """The email's subject, about the most pressing of the problems in it."""
    for label, rows in (
        ("Problem", new),
        ("Still happening", continuing),
        ("Fixed", fixed),
    ):
        if rows:
            title = _title(rows[0])
            if len(title) > 100:
                title = title[:99] + "…"
            more = f" (and {len(rows) - 1} more)" if len(rows) > 1 else ""
            return f"{label}: {title}{more}"
    raise ValueError("an email needs a problem")


def _details(row: Problem) -> str:
    """A problem's paragraph in the email."""
    lines = [f"* {_title(row)}"]
    if row.job_id is not None:
        lines.append(f"  {row.message}")
    if not row.overdue:
        first = format_pacific_datetime(row.first_seen_at)
        if row.count == 1:
            lines.append(f"  Happened once, on {first}.")
        else:
            last = format_pacific_datetime(row.last_seen_at)
            lines.append(f"  Happened {row.count} times since {first}. Last: {last}.")
    if row.patience != "none":
        lines.append("  An outside service seems to be failing, not the site itself.")
    return "\n".join(lines)


def _body(new: list[Problem], continuing: list[Problem], fixed: list[Problem]) -> str:
    """The email's text."""
    parts = []
    for heading, rows in (
        ("New problems", new),
        ("Still happening", continuing),
        ("Fixed (or hasn't happened for a day)", fixed),
    ):
        if not rows:
            continue
        section = [f"{heading}:"] + [_details(row) for row in rows[:MAX_LISTED]]
        if len(rows) > MAX_LISTED:
            section.append(f"* ...and {len(rows) - MAX_LISTED} more")
        parts.append("\n\n".join(section))
    environment = settings.environment
    parts.append(
        "The backend's log has the details, around the times above:\n"
        f"journalctl --user -u staff-app-backend-{environment}\n\n"
        f"Scheduled jobs: {settings.frontend_base_url}/admin/\n\n"
        "You'll get one reminder a day while a problem keeps happening."
    )
    return "\n\n\n".join(parts) + "\n"


def run_scheduled() -> None:
    """
    The scheduled check, every 5 minutes.

    A plain function, so the scheduler runs it in a worker thread and a slow
    mail server doesn't hold up the site.
    """
    global _database_alert_at
    from app.database import SessionLocal

    job_health.check_ran()
    db = SessionLocal()
    try:
        process(db)
    except SQLAlchemyError as e:
        logger.error("Saving problems for the alert emails failed", exc_info=True)
        now = _now()
        if settings.webmaster_email and (
            _database_alert_at is None or now - _database_alert_at > DATABASE_ALERT_EVERY
        ):
            if notification_service.send_email(
                to_email=settings.webmaster_email,
                subject="Problem: the staff app's database isn't working",
                body_text=(
                    "Checking for problems failed because of a database error:"
                    f" {clean_message(str(e))}\n\nThe site probably isn't working."
                    " The backend's log has the details:\n"
                    f"journalctl --user -u staff-app-backend-{settings.environment}\n"
                ),
                area=COMMON_AREA,
            ):
                _database_alert_at = now
    except Exception:
        logger.exception("Checking for problems to email about failed")
    finally:
        db.close()
