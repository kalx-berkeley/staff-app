"""
KALX Staff Analytics' Calls tab: calls to the DJ studio's phone lines, from
the caller ID call log (`services/studio_calls.py`), and abusive callers'
calls (docs/pass-giveaway/specs/caller-id/plan.md, decision 20). `main.py`
registers `METRIC_GROUPS`.

Raw numbers appear only in the abusive callers table.
"""

from collections import Counter, defaultdict
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.common.services import tracking_service
from app.common.services.analytics_metrics import (
    TOP_ROWS,
    column,
    explanation,
    heatmap,
    ratio,
    series,
    stat,
    table,
)
from app.common.services.analytics_registry import MetricGroup, Params
from app.common.services.analytics_window import Window
from app.models.on_air_winner import OnAirWinner
from app.models.prohibited_caller import ProhibitedCaller
from app.pass_giveaway.services.studio_calls import (
    PROHIBITED_ENTITY,
    STUDIO_CALL,
    parse_dimension,
)

_WHEN = "When the call started ringing"
_INCLUDES = (
    "Calls to the studio's phone lines while a DJ page was open on the studio"
    " computer, each counted once however many windows were open."
)
_EXCLUDES = "Calls while no DJ page was open, which caller ID doesn't record."

_CALL_TIME_COLUMNS = [
    column("called_at", "Called", "datetime", help="When the call started ringing."),
]


def _line_label(line) -> str:
    return f"Line {line}" if line is not None else "Line ?"


def build_calls(db: Session, window: Window, params: Params) -> list[dict]:
    counts = tracking_service.event_counts(db, [STUDIO_CALL], window.start, window.end)
    since = tracking_service.data_since(db, [STUDIO_CALL])

    total = 0
    abusive = 0
    hidden = 0
    by_day: dict[date, Counter] = defaultdict(Counter)
    lines: set[str] = set()
    cells: Counter = Counter()
    per_caller: Counter = Counter()
    call_times: dict[int, list[datetime]] = defaultdict(list)
    for c in counts:
        line, number_status = parse_dimension(c.dimension)
        label = _line_label(line)
        lines.add(label)
        total += c.count
        by_day[c.day][label] += c.count
        if number_status in ("private", "unavailable"):
            hidden += c.count
        if c.entity_type == PROHIBITED_ENTITY and c.entity_id is not None:
            abusive += c.count
            per_caller[c.entity_id] += c.count
            if c.occurred_at is not None:
                call_times[c.entity_id].append(c.occurred_at)
        if c.occurred_at is not None:
            local = c.occurred_at.astimezone(tracking_service.PACIFIC)
            cells[(local.weekday(), local.hour)] += c.count

    winners = [
        w
        for w in db.query(OnAirWinner).filter(
            OnAirWinner.created_at >= window.start_utc,
            OnAirWinner.created_at < window.end_utc,
        )
    ]
    filled = sum(1 for w in winners if w.filled_from_caller_id)

    numbers = dict(
        db.query(ProhibitedCaller.id, ProhibitedCaller.number).filter(
            ProhibitedCaller.id.in_(list(per_caller))
        )
    )
    abusive_rows = []
    for caller_id, n in per_caller.most_common():
        times = sorted(call_times[caller_id], reverse=True)
        row = {
            "number": numbers.get(caller_id, ""),
            "calls": n,
            "last_call": times[0].isoformat() if times else None,
        }
        if times:
            row["_details"] = {
                "columns": _CALL_TIME_COLUMNS,
                "rows": [{"called_at": t.isoformat()} for t in times],
            }
        abusive_rows.append(row)
    line_labels = sorted(lines)

    return [
        stat(
            "calls",
            "Calls",
            total,
            "number",
            explanation(
                "Calls to the studio's two phone lines.",
                _WHEN,
                includes=_INCLUDES,
                excludes=_EXCLUDES,
                data_since=since,
            ),
        ),
        stat(
            "abusive_calls",
            "Calls from abusive callers",
            abusive,
            "number",
            explanation(
                "Calls from numbers that were on the abusive callers list when they"
                " called, which the DJ pages warned the DJ about.",
                _WHEN,
                includes=_INCLUDES,
                excludes=_EXCLUDES
                + " Calls from a number before it was added to the list.",
                data_since=since,
            ),
        ),
        stat(
            "hidden_numbers",
            "Private or unavailable numbers",
            ratio(hidden, total),
            "percent",
            explanation(
                "Calls whose caller ID said the number was private or unavailable, out of"
                " every call.",
                _WHEN,
                includes=_INCLUDES,
                excludes=_EXCLUDES,
                data_since=since,
            ),
            note=f"{hidden} of {total} calls",
        ),
        stat(
            "filled_from_recent_calls",
            "Winners filled in from Recent calls",
            ratio(filled, len(winners)),
            "percent",
            explanation(
                "On-air winners whose phone number the DJ filled in by tapping their call"
                " in the giveaway page's Recent calls, out of every on-air winner.",
                "When the winner was recorded",
                includes="Every on-air winner, including those recorded before caller ID.",
                excludes="Staff passes.",
            ),
            note=f"{filled} of {len(winners)} winners",
        ),
        series(
            "calls_per_day",
            "Calls per day, by line",
            column("day", "Day", "date"),
            [column(label, label, "number") for label in line_labels],
            [
                {"day": d.isoformat(), **{label: by_day[d][label] for label in line_labels}}
                for d in sorted(by_day)
            ],
            explanation(
                "Calls each day on each phone line. Line ? is a modem the studio agent"
                " hasn't been calibrated for.",
                _WHEN,
                includes=_INCLUDES,
                excludes=_EXCLUDES,
                data_since=since,
            ),
            chart="bar",
        ),
        heatmap(
            "calls_heatmap",
            "Calls by hour of the week",
            [{"weekday": w, "hour": h, "value": n} for (w, h), n in cells.items()],
            explanation(
                "Calls by the Pacific day and hour they started ringing.",
                _WHEN,
                includes=_INCLUDES,
                excludes=_EXCLUDES
                + " Calls older than 13 months, which are only kept as daily counts.",
                data_since=since,
            ),
        ),
        table(
            "abusive_callers",
            "Abusive callers",
            [
                column("number", "Number", "phone", expands=True),
                column(
                    "calls",
                    "Calls",
                    "number",
                    help="Calls from this number while it was on the list.",
                ),
                column(
                    "last_call",
                    "Last call",
                    "datetime",
                    help="When its latest call in this window started ringing.",
                ),
            ],
            abusive_rows,
            explanation(
                "Each number on the abusive callers list that called, with its calls and"
                " when the latest one started ringing. Click a number to see when each"
                " of its calls started ringing.",
                _WHEN,
                includes=_INCLUDES,
                excludes=_EXCLUDES
                + " Calls older than 13 months are counted, but their times aren't shown,"
                " because they're only kept as daily counts.",
                data_since=since,
            ),
            top=TOP_ROWS,
        ),
    ]


METRIC_GROUPS = [MetricGroup(id="pass_giveaway_calls", tab="calls", build=build_calls)]
