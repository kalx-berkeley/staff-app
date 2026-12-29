"""
Tests for caller ID's call log, Calls analytics and studio agent status
(docs/pass-giveaway/specs/caller-id/plan.md, slice 4).
"""

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.common.pacific_time import format_pacific_datetime
from app.config import settings
from app.models.analytics_event import AnalyticsDailyCount, AnalyticsEvent
from app.models.audit_log import AuditLog
from app.models.staff import Staff
from app.models.staff_department import StaffDepartment
from app.pass_giveaway.services import studio_agent

DJ_STUDIO = {"X-Forwarded-For": "192.168.1.100", "X-DJ-Network": "1"}
CALLS = "/api/pass-giveaway/analytics/studio-calls"
STATUS = "/api/dj/caller-id-status"


def _promo(db: Session) -> dict:
    staff = Staff(email="promo@test.com", name="Pat Promo", phone="5105550000")
    db.add(staff)
    db.flush()
    staff.lifecycle = "Staffer"
    db.add(StaffDepartment(staff_id=staff.id, department="Promotions"))
    db.commit()
    return {"X-Forwarded-User": staff.email}


def _call(client: TestClient, call_id="call-0001", **fields):
    body = {
        "call_id": call_id,
        "line": 1,
        "started_at": "2026-12-07T20:15:00Z",
        "number": "14155555555",
        "number_status": "known",
        **fields,
    }
    return client.post(CALLS, json=body, headers=DJ_STUDIO)


def _events(db: Session) -> list[AnalyticsEvent]:
    return db.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == "studio_call").all()


# ---------------------------------------------------------------------------
# The call log (decisions 3 and 20)


def test_a_call_is_stored_once_however_many_windows_report_it(
    client: TestClient, db: Session, on_air
):
    on_air(persona_id=7, name="DJ Foo")
    assert _call(client).status_code == 204
    assert _call(client).status_code == 204
    [event] = _events(db)
    assert event.ref == "call-0001"
    assert event.dimension == "1:known"
    assert event.details == {"number": "4155555555"}
    assert event.persona_id == 7
    assert event.network == "dj_studio"
    assert event.occurred_at == datetime(2026, 12, 7, 20, 15)
    assert event.entity_type is None


def test_numbers_are_kept_only_when_known(client: TestClient, db: Session, on_air):
    on_air(None)
    _call(client, "call-0002", line=None, number="", number_status="private")
    [event] = _events(db)
    assert event.dimension == "?:private"
    assert event.details is None


def test_calls_from_prohibited_numbers_point_at_their_entry(
    client: TestClient, db: Session, on_air, promo_headers
):
    on_air(persona_id=7, name="DJ Foo")
    created = client.post(
        "/api/dj/prohibited-callers",
        json={"number": "4155555555", "note": "Threatened the DJ"},
        headers=DJ_STUDIO,
    ).json()
    _call(client, "call-0003")
    _call(client, "call-0004", started_at="2026-12-07T21:00:00Z")
    # Two older calls, rolled up into a daily count
    db.add(
        AnalyticsDailyCount(
            day=datetime(2025, 1, 2).date(),
            event_type="studio_call",
            area="pass_giveaway",
            entity_type="prohibited_caller",
            entity_id=created["id"],
            dimension="2:known",
            count=2,
        )
    )
    db.commit()
    assert {e.entity_id for e in _events(db)} == {created["id"]}

    [entry] = client.get(
        "/api/pass-giveaway/admin/prohibited-callers", headers=promo_headers
    ).json()
    assert entry["call_count"] == 4
    assert entry["last_called_at"].startswith("2026-12-07T21:00:00")
    [dj_entry] = client.get("/api/dj/prohibited-callers", headers=DJ_STUDIO).json()
    assert dj_entry["call_count"] == 4


def test_calls_are_recorded_only_from_the_studio(
    client: TestClient, db: Session, promo_headers
):
    # Promotions staff previewing the DJ view aren't the studio
    response = client.post(
        CALLS,
        json={
            "call_id": "call-0005",
            "started_at": "2026-12-07T20:15:00Z",
            "number_status": "none",
        },
        headers={**promo_headers, "X-Forwarded-For": "203.0.113.5"},
    )
    assert response.status_code == 204
    assert _events(db) == []


@pytest.fixture
def promo_headers(db: Session) -> dict:
    return _promo(db)


# ---------------------------------------------------------------------------
# The Calls tab (decision 20)


def test_calls_tab(client: TestClient, db: Session, on_air, promo_headers):
    on_air(None)
    client.post(
        "/api/dj/prohibited-callers",
        json={"number": "4155555555", "note": "Threatened the DJ"},
        headers=DJ_STUDIO,
    )
    now = datetime.now(timezone.utc)
    earlier = now - timedelta(minutes=5)
    _call(client, "call-1000", started_at=earlier.isoformat())
    _call(client, "call-1001", started_at=now.isoformat())
    _call(
        client,
        "call-1002",
        line=2,
        number="",
        number_status="private",
        started_at=now.isoformat(),
    )
    _call(client, "call-1003", line=2, number="5105550000", started_at=now.isoformat())
    _call(
        client,
        "call-1004",
        line=2,
        number="",
        number_status="unavailable",
        started_at=now.isoformat(),
    )

    r = client.get("/api/analytics/tabs/calls?preset=all_time", headers=promo_headers)
    assert r.status_code == 200, r.text
    metrics = {m["id"]: m for m in r.json()["metrics"]}
    assert metrics["calls"]["value"] == 5
    assert metrics["abusive_calls"]["value"] == 2
    assert metrics["hidden_numbers"]["value"] == 0.4
    [row] = metrics["abusive_callers"]["rows"]
    assert row["number"] == "4155555555"
    assert row["calls"] == 2
    # Each call's time, newest first
    times = [datetime.fromisoformat(d["called_at"]) for d in row["_details"]["rows"]]
    assert times == [now, earlier]
    days = metrics["calls_per_day"]["rows"]
    assert sum(d["Line 1"] for d in days) == 2
    assert sum(d["Line 2"] for d in days) == 3
    assert sum(c["value"] for c in metrics["calls_heatmap"]["cells"]) == 5
    # No raw numbers anywhere else
    others = [m for i, m in metrics.items() if i != "abusive_callers"]
    assert "5105550000" not in str(others)


# ---------------------------------------------------------------------------
# Studio agent status (decisions 14, 22 and 29)


T0 = datetime(2026, 12, 7, 20, 0)


@pytest.fixture
def emails(monkeypatch):
    sent = []
    monkeypatch.setattr(
        studio_agent.notification_service,
        "send_email",
        lambda to, subject, body, **kw: sent.append((to, subject, body)),
    )
    monkeypatch.setattr(settings, "webmaster_email", "webmaster@test.com")
    monkeypatch.setattr(settings, "environment", "production")
    return sent


def _changes(db: Session) -> list[dict]:
    return [
        e.details
        for e in db.query(AuditLog).filter(
            AuditLog.event_type == "studio_agent_status_changed"
        )
    ]


def test_a_change_is_announced_once_after_five_minutes(db: Session, emails):
    studio_agent.report(
        db, "modem_disconnected", "Line 2 modem disconnected", "0.1.0", now=T0
    )
    studio_agent.report(
        db, "modem_disconnected", "Line 2 modem disconnected", now=T0 + timedelta(minutes=4)
    )
    assert emails == [] and _changes(db) == []

    studio_agent.report(
        db, "modem_disconnected", "Line 2 modem disconnected", now=T0 + timedelta(minutes=5)
    )
    studio_agent.report(
        db, "modem_disconnected", "Line 2 modem disconnected", now=T0 + timedelta(minutes=6)
    )
    [(to, subject, body)] = emails
    assert to == "webmaster@test.com"
    assert (
        subject
        == "KALX studio caller ID: A phone line's modem is disconnected: Line 2 modem"
        " disconnected"
    )
    assert f"since {format_pacific_datetime(T0.replace(tzinfo=timezone.utc))}." in body
    assert "studio-agent calibrate" in body
    [change] = _changes(db)
    assert (change["from"], change["to"]) == ("ok", "modem_disconnected")

    # And once when it's back
    studio_agent.report(db, "ok", now=T0 + timedelta(minutes=10))
    studio_agent.report(db, "ok", now=T0 + timedelta(minutes=15))
    assert len(emails) == 2
    assert emails[1][1] == "KALX studio caller ID: Caller ID is working"


def test_a_short_blip_is_never_announced(db: Session, emails):
    studio_agent.report(db, "agent_unreachable", now=T0)
    studio_agent.report(db, "ok", now=T0 + timedelta(minutes=3))
    studio_agent.report(db, "ok", now=T0 + timedelta(minutes=30))
    assert emails == [] and _changes(db) == []


def test_staging_only_writes_the_audit_log(db: Session, emails, monkeypatch):
    monkeypatch.setattr(settings, "environment", "staging")
    studio_agent.report(db, "agent_too_old", "Agent 0.0.9", now=T0)
    studio_agent.report(db, "agent_too_old", now=T0 + timedelta(minutes=5))
    assert emails == []
    assert len(_changes(db)) == 1


def test_status_route_and_staff_admin_view(client: TestClient, db: Session, promo_headers):
    assert (
        client.get("/api/pass-giveaway/admin/studio-agent", headers=promo_headers).json()[
            "state"
        ]
        is None
    )
    response = client.post(
        STATUS,
        json={"state": "agent_unreachable", "agent_version": "0.0.9"},
        headers=DJ_STUDIO,
    )
    assert response.status_code == 204
    status = client.get(
        "/api/pass-giveaway/admin/studio-agent", headers=promo_headers
    ).json()
    assert status["state"] == "agent_unreachable"
    assert status["state_label"] == "The DJ pages can't reach the studio agent"
    assert status["agent_version"] == "0.0.9"
    assert status["expected_version"] == studio_agent.STUDIO_AGENT_VERSION
    assert status["update_available"] is True
    assert (
        client.post(STATUS, json={"state": "on fire"}, headers=DJ_STUDIO).status_code == 422
    )
    # Only the studio's own pages count
    client.post(
        STATUS,
        json={"state": "ok"},
        headers={**promo_headers, "X-Forwarded-For": "203.0.113.5"},
    )
    assert (
        client.get("/api/pass-giveaway/admin/studio-agent", headers=promo_headers).json()[
            "state"
        ]
        == "agent_unreachable"
    )


def test_expected_version_matches_the_agent():
    version_go = Path(__file__).resolve().parents[3] / "studio-agent" / "version.go"
    match = re.search(r'const Version = "([^"]+)"', version_go.read_text())
    assert match and match.group(1) == studio_agent.STUDIO_AGENT_VERSION
