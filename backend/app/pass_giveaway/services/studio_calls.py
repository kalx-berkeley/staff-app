"""
The studio call log: every call to the DJ studio's phone lines that a DJ
page saw (docs/pass-giveaway/specs/caller-id/plan.md, decisions 3 and 20).

The DJ pages report each call once it stops ringing. Calls are KALX Staff
Analytics events (`studio_call`), so raw rows, with the caller's number, are
kept for 13 months and then only daily counts, like every other event:

- ``ref``: the studio agent's call ID, so the same call reported by several
  open DJ windows is stored once
- ``occurred_at``: when it started ringing
- ``dimension``: ``"<line>:<number status>"``, such as ``"2:known"`` (``"?"``
  for a modem that isn't calibrated), which the daily counts keep
- ``entity``: the prohibited caller it was, if any, also kept
- ``persona_id``/``specialty_show_id``: who was on air
- ``details``: the number (digits only), which the daily counts drop
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.common.areas import PASS_GIVEAWAY_AREA
from app.common.services.tracking_service import (
    DJ_STUDIO_NETWORK,
    normalize_phone,
    pacific_day_start_utc,
)
from app.models.analytics_event import AnalyticsDailyCount, AnalyticsEvent
from app.models.prohibited_caller import ProhibitedCaller

STUDIO_CALL = "studio_call"
PROHIBITED_ENTITY = "prohibited_caller"
NUMBER_STATUSES = ("known", "private", "unavailable", "none")


@dataclass(frozen=True)
class ReportedCall:
    call_id: str
    line: Optional[int]
    started_at: datetime
    number: str
    number_status: str


def dimension(line: Optional[int], number_status: str) -> str:
    return f"{line if line is not None else '?'}:{number_status}"


def parse_dimension(value: Optional[str]) -> tuple[Optional[int], str]:
    """A call's (line, number status) from its dimension."""
    line, _, status = (value or "?:none").partition(":")
    return (int(line) if line.isdigit() else None), status or "none"


def _utc_naive(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def record_call(
    db: Session,
    call: ReportedCall,
    persona_id: Optional[int] = None,
    specialty_show_id: Optional[int] = None,
) -> AnalyticsEvent:
    """
    Store a call that has stopped ringing, once per call ID: a report of a
    call already stored updates it. Whether it was a prohibited caller is
    decided here, from the list as it is now.
    """
    status = call.number_status if call.number_status in NUMBER_STATUSES else "none"
    number = normalize_phone(call.number) if status == "known" else ""
    if status == "known" and not number:
        status = "unavailable"
    prohibited = (
        db.query(ProhibitedCaller)
        .filter(ProhibitedCaller.number == number, ProhibitedCaller.removed_at.is_(None))
        .first()
        if number
        else None
    )
    event = (
        db.query(AnalyticsEvent)
        .filter(
            AnalyticsEvent.event_type == STUDIO_CALL, AnalyticsEvent.ref == call.call_id
        )
        .order_by(AnalyticsEvent.id)
        .first()
    )
    if event is None:
        event = AnalyticsEvent(
            event_type=STUDIO_CALL,
            area=PASS_GIVEAWAY_AREA,
            network=DJ_STUDIO_NETWORK,
            ref=call.call_id,
            persona_id=persona_id,
            specialty_show_id=specialty_show_id,
        )
        db.add(event)
    event.occurred_at = _utc_naive(call.started_at)
    event.dimension = dimension(call.line, status)
    event.entity_type = PROHIBITED_ENTITY if prohibited else None
    event.entity_id = prohibited.id if prohibited else None
    event.details = {"number": number} if number else None
    db.commit()
    # Two windows reporting at the same moment can both insert: keep the first
    duplicates = (
        db.query(AnalyticsEvent)
        .filter(
            AnalyticsEvent.event_type == STUDIO_CALL,
            AnalyticsEvent.ref == call.call_id,
            AnalyticsEvent.id != event.id,
        )
        .all()
    )
    if duplicates:
        keep = min([event, *duplicates], key=lambda e: e.id)
        for e in [event, *duplicates]:
            if e is not keep:
                db.delete(e)
        db.commit()
        event = keep
    return event


def prohibited_call_stats(db: Session) -> dict[int, tuple[int, Optional[datetime]]]:
    """
    Each prohibited caller's calls to the studio: (how many, when the latest
    started). Older calls are only daily counts, so the latest call of one
    with no recent calls is the start of its latest day.
    """
    stats: dict[int, tuple[int, Optional[datetime]]] = {}
    raw = (
        db.query(
            AnalyticsEvent.entity_id,
            func.count(AnalyticsEvent.id),
            func.max(AnalyticsEvent.occurred_at),
        )
        .filter(
            AnalyticsEvent.event_type == STUDIO_CALL,
            AnalyticsEvent.entity_type == PROHIBITED_ENTITY,
        )
        .group_by(AnalyticsEvent.entity_id)
    )
    for entity_id, count, latest in raw:
        stats[entity_id] = (count, latest)
    rolled = (
        db.query(
            AnalyticsDailyCount.entity_id,
            func.sum(AnalyticsDailyCount.count),
            func.max(AnalyticsDailyCount.day),
        )
        .filter(
            AnalyticsDailyCount.event_type == STUDIO_CALL,
            AnalyticsDailyCount.entity_type == PROHIBITED_ENTITY,
        )
        .group_by(AnalyticsDailyCount.entity_id)
    )
    for entity_id, count, day in rolled:
        raw_count, latest = stats.get(entity_id, (0, None))
        if latest is None and day is not None:
            latest = pacific_day_start_utc(day)
        stats[entity_id] = (raw_count + int(count or 0), latest)
    return stats
