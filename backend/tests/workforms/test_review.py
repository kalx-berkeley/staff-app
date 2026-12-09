"""Tests for the KALX Workforms review API for department heads."""

import asyncio
from datetime import date
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.models.audit_log import AuditLog
from app.models.impersonation_session import ImpersonationSession
from app.workforms.services import review_service
from app.workforms.services.months import format_month, open_months, previous_month
from app.workforms.services.records import refresh_all
from tests.workforms.conftest import as_user, make_staff

MONTH = date(2026, 9, 1)
PATH = format_month(MONTH)


@pytest.fixture
def people(db: Session, departments):
    """Mel heads Music, Ola heads Operations, Pat heads Promotions; Sam is staff."""
    return {
        "mel": make_staff(
            db, "mel@example.com", "Mel", "recMEL00000000000", heads=("Music",)
        ),
        "ola": make_staff(
            db, "ola@example.com", "Ola", "recOLA00000000000", heads=("Operations",)
        ),
        "pat": make_staff(
            db, "pat@example.com", "Pat", "recPAT00000000000", heads=("Promotions",)
        ),
        "sam": make_staff(db, "sam@example.com", "Sam", "recSAM00000000000"),
    }


def _submission(airtable, record_id, **departments):
    fields = {"Name": [record_id], "Month": MONTH.isoformat()}
    for department, hours in departments.items():
        department = department.replace("_", " ")
        fields[f"{department} : Hours"] = hours
        fields[f"{department} : Description"] = f"({hours}h): work"
    return airtable.add(fields)


def _queue(client, who, department):
    return client.get(f"/api/workforms/review/{PATH}/{department}", headers=as_user(who))


def test_non_heads_cant_review(client: TestClient, people, airtable):
    assert (
        client.get("/api/workforms/review", headers=as_user("sam@example.com")).status_code
        == 403
    )


def test_head_sees_their_departments_submissions(client: TestClient, people, airtable):
    _submission(airtable, "recSAM00000000000", Music=2, Promotions=3)
    _submission(airtable, "recPAT00000000000", Promotions=1)

    overview = client.get(
        "/api/workforms/review", headers=as_user("mel@example.com")
    ).json()
    assert overview["own_departments"] == ["Music"]
    assert overview["fallback_departments"] == []
    assert overview["is_operations_head"] is False

    body = _queue(client, "mel@example.com", "Music").json()
    assert [i["staff_name"] for i in body["items"]] == ["Sam"]
    assert body["items"][0]["hours"] == 2
    assert body["items"][0]["edited_in_airtable"] is True  # not submitted by the app
    assert (body["total"], body["reviewed"], body["remaining"]) == (1, 0, 1)

    assert _queue(client, "mel@example.com", "Promotions").status_code == 403


def test_heads_own_hours_go_to_operations(client: TestClient, people, airtable):
    _submission(airtable, "recPAT00000000000", Promotions=1)
    assert _queue(client, "pat@example.com", "Promotions").json()["items"] == []
    items = _queue(client, "ola@example.com", "Promotions").json()["items"]
    assert [i["staff_name"] for i in items] == ["Pat"]


def test_operations_head_departments(client: TestClient, people, airtable):
    overview = client.get(
        "/api/workforms/review", headers=as_user("ola@example.com")
    ).json()
    assert overview["is_operations_head"] is True
    # Special Events has no head, so it's one of Ola's own
    assert overview["own_departments"] == ["Operations", "Special Events"]
    assert overview["fallback_departments"] == ["Music", "Promotions"]


def test_operations_head_can_review_own_operations_hours(
    client: TestClient, db, people, airtable
):
    record = _submission(airtable, "recOLA00000000000", Operations=2)
    items = _queue(client, "ola@example.com", "Operations").json()["items"]
    assert [i["staff_name"] for i in items] == ["Ola"]
    response = client.put(
        f"/api/workforms/review/decisions/{record['id']}/Operations",
        json={"decision": "Approved"},
        headers=as_user("ola@example.com"),
    )
    assert response.status_code == 200
    log = db.query(AuditLog).filter(AuditLog.event_type == "workform_decision").one()
    assert log.details["self_review"] is True


def test_approve_deny_and_clear(client: TestClient, db, people, airtable):
    record = _submission(airtable, "recSAM00000000000", Music=2)
    url = f"/api/workforms/review/decisions/{record['id']}/Music"
    mel = as_user("mel@example.com")

    response = client.put(url, json={"decision": "Approved"}, headers=mel)
    assert response.status_code == 200
    assert response.json()["decision"] == "Approved"
    assert airtable.records[record["id"]]["fields"]["Music : Approved"] == ["Approved"]
    body = _queue(client, "mel@example.com", "Music").json()
    assert (body["reviewed"], body["remaining"]) == (1, 0)

    client.put(url, json={"decision": "Denied"}, headers=mel)
    assert airtable.records[record["id"]]["fields"]["Music : Approved"] == ["Denied"]

    client.put(url, json={"decision": None}, headers=mel)
    assert "Music : Approved" not in airtable.records[record["id"]]["fields"]

    logs = db.query(AuditLog).filter(AuditLog.event_type == "workform_decision").all()
    assert [(log.details["before"], log.details["after"]) for log in logs] == [
        (None, "Approved"),
        ("Approved", "Denied"),
        ("Denied", None),
    ]
    assert logs[0].actor_email == "mel@example.com"


def test_cant_decide_on_other_departments_or_own_hours(
    client: TestClient, people, airtable
):
    record = _submission(airtable, "recMEL00000000000", Music=2, Promotions=1)
    mel = as_user("mel@example.com")
    for department in ("Music", "Promotions"):
        response = client.put(
            f"/api/workforms/review/decisions/{record['id']}/{department}",
            json={"decision": "Approved"},
            headers=mel,
        )
        assert response.status_code == 403
    response = client.put(
        f"/api/workforms/review/decisions/{record['id']}/Special Events",
        json={"decision": "Approved"},
        headers=as_user("ola@example.com"),
    )
    assert response.status_code == 404  # no Special Events hours


def test_review_shows_submitted_entries_late_and_loa(
    client: TestClient, db, people, airtable
):
    # Submit through the app, in an open month, as someone with a leave
    month = open_months()[0]
    lou = make_staff(
        db,
        "lou@example.com",
        "Lou",
        "recLOU00000000000",
        loa_start=month.replace(day=10),
        loa_end=month.replace(day=20),
    )
    headers = as_user(lou.email)
    path = f"/api/workforms/me/{format_month(month)}"
    client.post(
        f"{path}/entries",
        headers=headers,
        json={
            "department": "Music",
            "hours": 2,
            "description": "Filing",
            "work_date": month.replace(day=12).isoformat(),
        },
    )
    client.post(
        f"{path}/entries",
        headers=headers,
        json={
            "department": "Music",
            "hours": 1,
            "description": "Sorting",
        },
    )
    airtable.created_time = "2099-01-01T00:00:00.000Z"
    assert client.post(f"{path}/submit", headers=headers).status_code == 200

    body = client.get(
        f"/api/workforms/review/{format_month(month)}/Music",
        headers=as_user("mel@example.com"),
    ).json()
    (item,) = body["items"]
    assert item["hours"] == 3
    assert item["edited_in_airtable"] is False
    assert item["is_late"] is True
    assert item["loa_overlaps_month"] is True
    assert [e["loa_flag"] for e in item["entries"]] == ["inside", "may_overlap"]

    # A hand edit of the hours in Airtable
    (record,) = airtable.records.values()
    record["fields"]["Music : Hours"] = 5
    asyncio.run(refresh_all(db))
    review_service._reset_for_testing()
    item = client.get(
        f"/api/workforms/review/{format_month(month)}/Music",
        headers=as_user("mel@example.com"),
    ).json()["items"][0]
    assert item["hours"] == 5
    assert item["edited_in_airtable"] is True
    assert sum(e["hours"] for e in item["entries"]) == 3


def test_default_month_is_latest_with_pending(client: TestClient, people, airtable):
    _submission(airtable, "recSAM00000000000", Music=2)
    client.get(f"/api/workforms/review/{PATH}/pending", headers=as_user("mel@example.com"))
    overview = client.get(
        "/api/workforms/review", headers=as_user("mel@example.com")
    ).json()
    assert overview["default_month"] == PATH
    assert overview["default_department"] == "Music"
    pending = client.get(
        f"/api/workforms/review/{PATH}/pending", headers=as_user("mel@example.com")
    ).json()
    assert pending["pending"] == {"Music": 1}


def test_impersonating_a_head_can_decide(
    client: TestClient, db, people, airtable, monkeypatch
):
    monkeypatch.setattr(settings, "environment", "staging")
    record = _submission(airtable, "recSAM00000000000", Music=2)
    db.add(
        ImpersonationSession(
            real_email="sam@example.com", impersonated_email="mel@example.com"
        )
    )
    db.commit()
    response = client.put(
        f"/api/workforms/review/decisions/{record['id']}/Music",
        json={"decision": "Approved"},
        headers=as_user("sam@example.com"),
    )
    assert response.status_code == 200


def test_users_me_reports_department_heads(client: TestClient, people):
    me = client.get("/api/users/me", headers=as_user("mel@example.com")).json()
    assert me["is_department_head"] is True
    me = client.get("/api/users/me", headers=as_user("sam@example.com")).json()
    assert me["is_department_head"] is False


def _people(client, who, department, **params):
    return client.get(
        f"/api/workforms/review/people/{department}", params=params, headers=as_user(who)
    )


def test_department_people(client: TestClient, db, people, airtable):
    last = open_months()[1]
    window = [last]
    for _ in range(3):
        window.insert(0, previous_month(window[0]))
    make_staff(db, "lee@example.com", "Lee", "recLEE00000000000", lifecycle=None)

    def add(record_id, month, **departments):
        fields = {"Name": [record_id], "Month": month.isoformat()}
        for department, hours in departments.items():
            fields[f"{department} : Hours"] = hours
        airtable.add(fields)

    # Sam: Music in the last two months; Pat: Music once; Lee (no longer
    # staff): Music twice, but once outside the last three months
    add("recSAM00000000000", window[-1], Music=2, Promotions=1)
    add("recSAM00000000000", window[-2], Music=3)
    add("recPAT00000000000", window[-1], Music=1)
    add("recLEE00000000000", window[-1], Music=4)
    add("recLEE00000000000", window[0], Music=5)
    # The current month doesn't count
    add("recPAT00000000000", open_months()[0], Music=1)
    asyncio.run(refresh_all(db))

    body = _people(client, "mel@example.com", "Music").json()
    assert body["months"] == [format_month(m) for m in window[1:]]
    assert body["min_months"] == 2
    assert [p["staff_name"] for p in body["people"]] == ["Sam"]
    (sam,) = body["people"]
    assert sam["months_reported"] == 2
    assert sam["total_hours"] == 5
    assert sam["hours"] == {format_month(window[-1]): 2, format_month(window[-2]): 3}

    body = _people(client, "mel@example.com", "Music", months=4, min_months=2).json()
    assert [(p["staff_name"], p["is_current_staff"]) for p in body["people"]] == [
        ("Lee", False),
        ("Sam", True),
    ]

    body = _people(client, "mel@example.com", "Music", months=1, min_months=1).json()
    assert [p["staff_name"] for p in body["people"]] == ["Lee", "Pat", "Sam"]


def test_department_people_permissions_and_limits(client: TestClient, people, airtable):
    assert _people(client, "sam@example.com", "Music").status_code == 403
    assert _people(client, "mel@example.com", "Promotions").status_code == 403
    # Operations heads can see any department
    assert _people(client, "ola@example.com", "Promotions").status_code == 200
    assert (
        _people(client, "mel@example.com", "Music", months=2, min_months=3).status_code
        == 422
    )
    assert _people(client, "mel@example.com", "Music", months=13).status_code == 422


def test_department_people_shows_department_membership(
    client: TestClient, db, people, airtable
):
    make_staff(db, "kim@example.com", "Kim", "recKIM00000000000", departments=("Music",))
    _music_hours(db, airtable, "recSAM00000000000", "recKIM00000000000")

    body = _people(client, "mel@example.com", "Music", months=1, min_months=1).json()
    assert body["can_add_to_department"] is False
    assert [(p["staff_name"], p["in_department"]) for p in body["people"]] == [
        ("Kim", True),
        ("Sam", False),
    ]


@pytest.fixture
def adding(monkeypatch):
    """Adding people to departments is turned on, with Airtable mocked."""
    monkeypatch.setattr(settings, "airtable_staff_edit_enabled", True)
    staff_records = {
        "recSAM00000000000": {"Department": ["recSPECIAL0000000"]},
        "recKIM00000000000": {"Department": ["recMUSIC000000000"]},
    }

    async def get_staff_record(record_id):
        return {"id": record_id, "fields": staff_records[record_id]}

    with (
        patch(
            "app.common.services.user_service.UserService.fetch_department_names",
            new_callable=AsyncMock,
            return_value={
                "recMUSIC000000000": "Music",
                "recSPECIAL0000000": "Special Events",
            },
        ),
        patch(
            "app.common.services.staff_airtable.get_staff_record",
            side_effect=get_staff_record,
        ),
        patch(
            "app.common.services.staff_airtable.update_staff_record",
            new_callable=AsyncMock,
        ) as update,
        patch(
            "app.common.services.user_service.UserService.sync_one",
            new_callable=AsyncMock,
        ) as sync_one,
    ):
        yield {"update": update, "sync_one": sync_one, "records": staff_records}


def _add(client, who, department, staff_ids):
    return client.post(
        f"/api/workforms/review/people/{department}/members",
        json={"staff_ids": staff_ids},
        headers=as_user(who),
    )


def _music_hours(db, airtable, *record_ids):
    for record_id in record_ids:
        airtable.add({
            "Name": [record_id],
            "Month": open_months()[1].isoformat(),
            "Music : Hours": 2,
        })
    asyncio.run(refresh_all(db))


def test_adding_to_department_is_off_until_turned_on(
    client: TestClient, db, people, airtable
):
    _music_hours(db, airtable, "recSAM00000000000")
    response = _add(client, "mel@example.com", "Music", [people["sam"].id])
    assert response.status_code == 403
    assert response.json()["detail"] == "Adding people to departments isn't available yet"


def test_head_adds_people_to_their_department(
    client: TestClient, db, people, airtable, adding
):
    kim = make_staff(
        db, "kim@example.com", "Kim", "recKIM00000000000", departments=("Music",)
    )
    _music_hours(db, airtable, "recSAM00000000000", "recKIM00000000000")

    body = _people(client, "mel@example.com", "Music", months=1, min_months=1).json()
    assert body["can_add_to_department"] is True

    response = _add(client, "mel@example.com", "Music", [people["sam"].id, kim.id])
    assert response.status_code == 200, response.text
    # Kim is already in Music, so only Sam is added, keeping their other department
    assert response.json() == {"added": [people["sam"].id]}
    adding["update"].assert_awaited_once_with(
        "recSAM00000000000", {"Department": ["recSPECIAL0000000", "recMUSIC000000000"]}
    )
    adding["sync_one"].assert_awaited_once()
    entry = (
        db.query(AuditLog).filter(AuditLog.event_type == "staff_added_to_department").one()
    )
    assert entry.area == "KALX Workforms"
    assert entry.actor_email == "mel@example.com"
    assert entry.details == {"email": "sam@example.com", "department": "Music"}


def test_adding_to_department_only_adds_people_on_the_list(
    client: TestClient, db, people, airtable, adding
):
    lee = make_staff(db, "lee@example.com", "Lee", "recLEE00000000000", lifecycle=None)
    _music_hours(db, airtable, "recSAM00000000000", "recLEE00000000000")

    # Pat reported no Music hours, and Lee isn't current staff
    for staff in (people["pat"], lee):
        assert _add(client, "mel@example.com", "Music", [staff.id]).status_code == 422
    assert _add(client, "mel@example.com", "Music", [999999]).status_code == 404
    # Mel doesn't head Promotions, and Sam isn't a head
    assert (
        _add(client, "mel@example.com", "Promotions", [people["sam"].id]).status_code == 403
    )
    assert _add(client, "sam@example.com", "Music", [people["sam"].id]).status_code == 403
    assert _add(client, "mel@example.com", "Music", []).status_code == 422
    adding["update"].assert_not_awaited()


def test_adding_to_department_refuses_a_department_field_of_names(
    client: TestClient, db, people, airtable, adding
):
    adding["records"]["recSAM00000000000"]["Department"] = ["Special Events"]
    _music_hours(db, airtable, "recSAM00000000000")
    response = _add(client, "mel@example.com", "Music", [people["sam"].id])
    assert response.status_code == 502
    adding["update"].assert_not_awaited()
