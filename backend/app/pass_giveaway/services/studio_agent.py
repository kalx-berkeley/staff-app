"""
Whether caller ID works in the DJ studio (docs/pass-giveaway/specs/caller-id/plan.md,
decisions 14, 22, 23 and 29).

The studio agent on the DJ studio Mac holds no credential, so the DJ pages
report its state: whether they reach it, whether its modems are connected,
and whether it's too old for them. When a state lasts 5 minutes (so reboots
and Safari restarts don't count), the change is audit-logged and, on
production, emailed to the webmaster, once; and once again when it changes
back. With no DJ page open nothing is reported, which is fine: then nobody
needs caller ID.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.common.areas import PASS_GIVEAWAY_AREA
from app.common.pacific_time import format_pacific_datetime
from app.common.services import audit_service, notification_service
from app.config import settings
from app.models.studio_agent_status import StudioAgentStatus

logger = logging.getLogger(__name__)

# The studio agent release the web app expects. Keep it in step with
# Version in studio-agent/version.go (tests/pass_giveaway/test_studio_agent.py
# checks): KALX Staff Admin says when the studio Mac's agent is older.
STUDIO_AGENT_VERSION = "0.1.0"

# How long a state must last before anyone is told
ALERT_AFTER = timedelta(minutes=5)

OK = "ok"
STATES = {
    OK: "Caller ID is working",
    "agent_unreachable": "The DJ pages can't reach the studio agent",
    "modem_disconnected": "A phone line's modem is disconnected",
    "agent_too_old": "The studio agent is too old for the DJ pages",
}

# What to check, for the email
_ADVICE = {
    "agent_unreachable": (
        "Caller ID is off on the DJ pages. Check that someone is logged in to the"
        " studio Mac and that the agent is running:\n"
        "  launchctl print gui/$(id -u)/edu.berkeley.kalx.studio-agent\n"
        "Its log is ~/Library/Logs/KALX Studio Agent.log. If Safari shows a"
        " certificate warning at https://localhost:8765/, run the agent's"
        " install with --trust-ca."
    ),
    "modem_disconnected": (
        "Calls on that line won't show on the DJ pages. Check the modem's USB cable"
        " and phone line. If a modem was moved to another USB port, run"
        " `studio-agent calibrate`."
    ),
    "agent_too_old": (
        "Caller ID is off on the DJ pages until the studio agent is updated: run the"
        " install command again on the studio Mac."
    ),
    OK: "Nothing to do.",
}

HOW_TO = "How to install, calibrate and troubleshoot it: docs/pass-giveaway/studio-agent.md"


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _row(db: Session) -> StudioAgentStatus:
    row = db.get(StudioAgentStatus, 1)
    if row is None:
        row = StudioAgentStatus(id=1, reported_state=OK, notified_state=OK)
        db.add(row)
    return row


def report(
    db: Session,
    state: str,
    detail: Optional[str] = None,
    agent_version: Optional[str] = None,
    now: Optional[datetime] = None,
) -> StudioAgentStatus:
    """
    Record what a DJ page reports, and tell the webmaster about a change that
    has lasted 5 minutes. Pages report on every change and once a minute.
    """
    if state not in STATES:
        raise ValueError(f"Unknown studio agent state {state!r}")
    now = now or _now()
    row = _row(db)
    if row.reported_state != state or row.reported_since is None:
        row.reported_state = state
        row.reported_since = now
    row.detail = (detail or "").strip()[:200] or None
    if agent_version:
        row.agent_version = agent_version[:20]
    row.last_report_at = now
    changed_from = None
    if row.reported_state != row.notified_state and now - row.reported_since >= ALERT_AFTER:
        changed_from = row.notified_state
        row.notified_state = row.reported_state
    db.commit()
    if changed_from is not None:
        _announce(db, row, changed_from)
    return row


def _announce(db: Session, row: StudioAgentStatus, changed_from: str) -> None:
    since = row.reported_since.replace(tzinfo=timezone.utc)
    audit_service.log_event(
        db,
        event_type="studio_agent_status_changed",
        area=PASS_GIVEAWAY_AREA,
        actor_role="system",
        details={
            "from": changed_from,
            "to": row.notified_state,
            "detail": row.detail,
            "since": since.isoformat(),
            "agent_version": row.agent_version,
        },
    )
    # Staging's studio visits are testing: the audit log is enough there
    if settings.environment == "staging" or not settings.webmaster_email:
        return
    state = row.notified_state
    headline = STATES[state] + (f": {row.detail}" if row.detail and state != OK else "")
    body = "\n\n".join([
        f"{headline}, since {format_pacific_datetime(since)}.",
        _ADVICE[state],
        (
            f"Studio agent version: {row.agent_version or 'unknown'}"
            f" (the web app expects {STUDIO_AGENT_VERSION})."
        ),
        HOW_TO,
    ])
    try:
        notification_service.send_email(
            settings.webmaster_email,
            f"KALX studio caller ID: {headline}",
            body,
            db=db,
            area=PASS_GIVEAWAY_AREA,
        )
    except Exception:
        logger.error("Failed to email the studio agent status", exc_info=True)


def current(db: Session) -> dict:
    """The state for KALX Staff Admin."""
    row = db.get(StudioAgentStatus, 1)
    state = row.reported_state if row else None
    return {
        "state": state,
        "state_label": STATES.get(state, "No DJ page has reported yet") if state else None,
        "detail": row.detail if row else None,
        "since": row.reported_since if row else None,
        "last_report_at": row.last_report_at if row else None,
        "agent_version": row.agent_version if row else None,
        "expected_version": STUDIO_AGENT_VERSION,
        "update_available": bool(
            row and row.agent_version and _older(row.agent_version, STUDIO_AGENT_VERSION)
        ),
    }


def _older(version: str, than: str) -> bool:
    def parts(v: str) -> tuple[int, ...]:
        return tuple(int(p) if p.isdigit() else 0 for p in v.split("."))

    return parts(version) < parts(than)
