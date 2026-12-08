"""Tests for user profile management."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.staff import Staff
from app.models.staff_department import StaffDepartment
from app.models.staff_status import StaffStatus
from app.models.notification_preferences import NotificationPreferences
from app.models.staff_genre_preference import StaffGenrePreference
from app.models.audit_log import AuditLog


def _make_promotions_staff(db: Session, email: str, name: str, phone: str) -> Staff:
    """Create a staff member with Promotions department and Active status."""
    staff = Staff(email=email, name=name, phone=phone)
    db.add(staff)
    db.flush()
    db.add(StaffDepartment(staff_id=staff.id, department="Promotions"))
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    db.commit()
    return staff


def _airtable_records(fields_list: list[dict]) -> list[dict]:
    """Wrap Airtable field dicts as the records fetch_airtable_records returns,
    with a record ID derived from each email."""
    return [
        {"id": f"rec-{fields.get('Email address')}", "fields": fields}
        for fields in fields_list
    ]


def _make_active_staff(db: Session, email: str, name: str, phone: str) -> Staff:
    """Create a staff member with Active status but no Promotions department."""
    staff = Staff(email=email, name=name, phone=phone)
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    db.commit()
    return staff


def _make_new_staff(
    db: Session, email: str, name: str, phone: str, department: str | None = None
) -> Staff:
    """Create a staff member with the "🆕" status (a new student, not yet Active)."""
    staff = Staff(email=email, name=name, phone=phone)
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="🆕"))
    if department:
        db.add(StaffDepartment(staff_id=staff.id, department=department))
    db.commit()
    return staff


def test_get_current_user_promotions_via_department(client: TestClient, db: Session):
    """Promotions department + Active status → role=promotions."""
    _make_promotions_staff(db, "promo@example.com", "Promo User", "555-1234")

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "promo@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "promo@example.com"
    assert data["role"] == "promotions"
    assert data["is_dj_network"] is False
    assert data["profile"]["name"] == "Promo User"
    assert data["profile"]["phone"] == "555-1234"


def test_get_current_user_promotions_who_is_also_sublist_dj(
    client: TestClient, db: Session
):
    """A promotions-role staff member who also holds Sublist DJ status must still
    see is_sublist_dj=True on their profile, even though role resolves to
    'promotions' rather than 'staff'."""
    staff = _make_promotions_staff(db, "promo-dj@example.com", "Promo DJ User", "555-1234")
    db.add(StaffStatus(staff_id=staff.id, status="Sublist DJ"))
    db.commit()

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "promo-dj@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "promotions"
    assert data["profile"]["is_sublist_dj"] is True


def test_get_current_user_dj_in_training_is_sublist_dj(client: TestClient, db: Session):
    """An Active "DJ in training" counts as a DJ, like a Sublist DJ."""
    staff = _make_active_staff(db, "trainee@example.com", "Trainee DJ", "555-1234")
    db.add(StaffStatus(staff_id=staff.id, status="DJ in training"))
    db.commit()

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "trainee@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "staff"
    assert data["profile"]["is_sublist_dj"] is True


def test_get_current_user_new_student_sublist_dj_is_not_dj(client: TestClient, db: Session):
    """A "🆕" (not yet Active) Sublist DJ doesn't get the DJ views."""
    staff = _make_new_staff(db, "new-dj@example.com", "New DJ", "555-1234")
    db.add(StaffStatus(staff_id=staff.id, status="Sublist DJ"))
    db.commit()

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "new-dj@example.com"}
    )

    assert response.status_code == 200
    assert response.json()["profile"]["is_sublist_dj"] is False


def test_get_current_user_promotions_via_paid_staff_status(client: TestClient, db: Session):
    """'Paid Staff' + 'Active' statuses → role=promotions, regardless of department."""
    staff = Staff(email="paid@example.com", name="Paid Staff User", phone="555-9999")
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Paid Staff"))
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    db.commit()

    response = client.get("/api/users/me", headers={"X-Forwarded-User": "paid@example.com"})

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "paid@example.com"
    assert data["role"] == "promotions"


def test_paid_staff_without_active_is_not_promotions(client: TestClient, db: Session):
    """'Paid Staff' status alone (without 'Active') does not grant promotions role."""
    staff = Staff(email="paid@example.com", name="Paid Staff User", phone="555-9999")
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Paid Staff"))
    db.commit()

    response = client.get("/api/users/me", headers={"X-Forwarded-User": "paid@example.com"})

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "unauthorized"


def test_promotions_department_without_active_is_not_promotions(
    client: TestClient, db: Session
):
    """Promotions department without 'Active' status does not grant promotions role."""
    staff = Staff(email="promo@example.com", name="Promo User", phone="555-1234")
    db.add(staff)
    db.flush()
    db.add(StaffDepartment(staff_id=staff.id, department="Promotions"))
    db.commit()

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "promo@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "unauthorized"


def test_get_current_user_staff(client: TestClient, db: Session):
    """Active status (no Promotions dept, no Paid Staff) → role=staff."""
    _make_active_staff(db, "staff@example.com", "Staff User", "555-5678")

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "staff@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "staff@example.com"
    assert data["role"] == "staff"
    assert data["is_dj_network"] is False
    assert data["profile"]["name"] == "Staff User"
    assert data["profile"]["phone"] == "555-5678"


def test_inactive_staff_is_unauthorized(client: TestClient, db: Session):
    """Staff member without 'Active' status is treated as unauthorized."""
    staff = Staff(email="inactive@example.com", name="Inactive User", phone="555-0000")
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Inactive"))
    db.commit()

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "inactive@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "unauthorized"


def test_get_current_user_google_not_in_staff_returns_unauthorized(client: TestClient):
    """Google-authenticated user not in the staff list gets role=unauthorized."""
    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "stranger@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "stranger@example.com"
    assert data["role"] == "unauthorized"
    assert data["is_dj_network"] is False
    assert data["profile"] is None


def test_get_current_user_google_not_in_staff_on_dj_network_returns_dj(client: TestClient):
    """Google-authenticated non-staff user on the DJ network still gets role=dj."""
    response = client.get(
        "/api/users/me",
        headers={
            "X-Forwarded-User": "stranger@example.com",
            "X-Forwarded-For": "192.168.1.5",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "stranger@example.com"
    assert data["role"] == "dj"
    assert data["is_dj_network"] is True
    assert data["profile"] is None


def test_get_current_user_no_auth(client: TestClient):
    """
    Request with no identity (no X-Forwarded-User, not DJ network) is rejected at auth
    layer.
    """
    response = client.get("/api/users/me")

    assert response.status_code == 400
    assert "authentication layer" in response.json()["detail"]


def test_get_current_user_dj_network_unauthenticated(client: TestClient):
    """Test unauthenticated request from DJ studio network returns DJ role."""
    response = client.get("/api/users/me", headers={"X-Forwarded-For": "192.168.1.5"})

    assert response.status_code == 200
    data = response.json()
    assert data["email"] is None
    assert data["role"] == "dj"
    assert data["is_dj_network"] is True
    assert data["profile"] is None


@pytest.mark.parametrize("enabled", [False, True])
def test_get_current_user_caller_id_enabled(client: TestClient, monkeypatch, enabled):
    """
    The DJ studio's guest pages and signed-in users both learn whether caller
    ID is on, so the DJ pages connect to the studio agent only when it is.
    """
    from app.config import settings

    monkeypatch.setattr(settings, "caller_id_enabled", enabled)
    guest = client.get("/api/users/me", headers={"X-Forwarded-For": "192.168.1.5"})
    signed_in = client.get(
        "/api/users/me",
        headers={
            "X-Forwarded-User": "stranger@example.com",
            "X-Forwarded-For": "192.168.1.5",
        },
    )

    assert guest.json()["caller_id_enabled"] is enabled
    assert signed_in.json()["caller_id_enabled"] is enabled


def test_get_current_user_outside_dj_network_unauthenticated(client: TestClient):
    """
    Signed out outside the trusted networks (an expired session): 401, so the
    frontend reloads the page and Apache asks for a Google login.
    """
    response = client.get("/api/users/me", headers={"X-Forwarded-For": "10.0.0.5"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Sign in required"


def test_get_current_user_impersonating_dj_network_only(
    client: TestClient, db: Session, monkeypatch
):
    """
    Staging: DJ-network impersonation with no email simulates unauthenticated DJ access.
    """
    from app import config
    from app.models.impersonation_session import ImpersonationSession

    monkeypatch.setattr(config.settings, "environment", "staging")
    monkeypatch.setattr(config.settings, "caller_id_enabled", True)

    _make_promotions_staff(db, "promo@example.com", "Promo User", "555-1234")
    db.add(
        ImpersonationSession(
            real_email="promo@example.com",
            impersonated_email=None,
            impersonate_dj_network=True,
        )
    )
    db.commit()

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "promo@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] is None
    assert data["role"] == "dj"
    assert data["is_dj_network"] is True
    assert data["real_email"] == "promo@example.com"
    assert data["is_impersonating_dj_network"] is True
    # So a site admin can try caller ID on staging
    assert data["caller_id_enabled"] is True


def test_get_profile_promotions(client: TestClient, db: Session):
    """Test getting promotions staff profile."""
    _make_promotions_staff(db, "promo@example.com", "Promo User", "555-1234")

    response = client.get(
        "/api/users/profile", headers={"X-Forwarded-User": "promo@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "promo@example.com"
    assert data["name"] == "Promo User"
    assert data["phone"] == "555-1234"


def test_get_profile_promotions_who_is_also_sublist_dj(client: TestClient, db: Session):
    """The /profile endpoint must also report is_sublist_dj for a promotions-role
    staff member who holds Sublist DJ status."""
    staff = _make_promotions_staff(db, "promo-dj@example.com", "Promo DJ User", "555-1234")
    db.add(StaffStatus(staff_id=staff.id, status="Sublist DJ"))
    db.commit()

    response = client.get(
        "/api/users/profile", headers={"X-Forwarded-User": "promo-dj@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["is_sublist_dj"] is True


def test_get_profile_staff(client: TestClient, db: Session):
    """Test getting staff member profile."""
    _make_active_staff(db, "staff@example.com", "Staff User", "555-5678")

    response = client.get(
        "/api/users/profile", headers={"X-Forwarded-User": "staff@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "staff@example.com"
    assert data["name"] == "Staff User"
    assert data["phone"] == "555-5678"


def test_get_profile_creates_if_not_exists(client: TestClient, db: Session):
    """Test that getting profile returns existing empty profile for active staff."""
    _make_active_staff(db, "newstaff@example.com", "", "")

    response = client.get(
        "/api/users/profile", headers={"X-Forwarded-User": "newstaff@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "newstaff@example.com"
    assert data["name"] == ""
    assert data["phone"] == ""


def test_get_profile_dj_forbidden(client: TestClient):
    """Test that DJs cannot get profiles."""
    response = client.get(
        "/api/users/profile", headers={"X-Forwarded-User": "dj@example.com"}
    )

    assert response.status_code == 403
    assert "DJs do not have profiles" in response.json()["detail"]


# --- Airtable sync tests ---


def test_sync_requires_promotions_staff(client: TestClient):
    """Test that sync endpoint requires promotions staff role."""
    response = client.post(
        "/api/users/sync", headers={"X-Forwarded-User": "random@example.com"}
    )
    assert response.status_code == 403


def test_sync_requires_authentication(client: TestClient):
    """Sync endpoint with no identity is rejected at the auth layer."""
    response = client.post("/api/users/sync")
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_sync_populates_promotions_from_airtable(client: TestClient, db: Session):
    """
    Test sync upserts Promotions department users into staff and staff_departments tables.
    """
    from unittest.mock import patch, AsyncMock

    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")

    airtable_records = [
        # admin@example.com is included so the account triggering the sync
        # isn't itself deactivated for being "missing" from Airtable.
        {
            "Email address": "admin@example.com",
            "Department": ["Promotions"],
            "Status": ["Active"],
        },
        {
            "Email address": "promouser@example.com",
            "Department": ["Promotions"],
            "Status": ["Active"],
        },
        {
            "Email address": "staffuser@example.com",
            "Department": ["Music", "Operations"],
            "Status": ["Active"],
        },
    ]

    with patch(
        "app.common.services.user_service.UserService.fetch_airtable_records",
        new_callable=AsyncMock,
        return_value=_airtable_records(airtable_records),
    ):
        response = client.post(
            "/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"}
        )

    assert response.status_code == 200
    data = response.json()
    assert "promouser@example.com" in data["promotions_upserted"]
    assert "promouser@example.com" in data["staff_upserted"]
    assert "staffuser@example.com" in data["staff_upserted"]
    assert data["errors"] == []

    # Promotions users have a Promotions department entry
    promo_user = db.query(Staff).filter_by(email="promouser@example.com").first()
    assert promo_user is not None
    assert (
        db.query(StaffDepartment)
        .filter_by(staff_id=promo_user.id, department="Promotions")
        .first()
        is not None
    )
    assert (
        db.query(StaffStatus).filter_by(staff_id=promo_user.id, status="Active").first()
        is not None
    )
    # Non-promotions users are in staff only, not Promotions department
    other_user = db.query(Staff).filter_by(email="staffuser@example.com").first()
    assert other_user is not None
    assert (
        db.query(StaffDepartment)
        .filter_by(staff_id=other_user.id, department="Promotions")
        .first()
        is None
    )


@pytest.mark.asyncio
async def test_sync_looks_up_dj_names_for_each_persona(
    client: TestClient, db: Session, monkeypatch
):
    """Test sync stores each Spinitron persona's name alongside its ID."""
    from unittest.mock import patch, AsyncMock

    from app import config

    monkeypatch.setattr(config.settings, "spinitron_api_key", "test-key")
    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")

    airtable_records = [
        {
            "Email address": "admin@example.com",
            "Department": ["Promotions"],
            "Status": ["Active"],
        },
        {
            "Email address": "dj@example.com",
            "Status": ["Active"],
            "DJ Name": (
                "[DJ Zed](https://spinitron.com/KALX/dj/111/), "
                "[Gone](https://spinitron.com/KALX/dj/999/), "
                "[Zed, Esq.](https://spinitron.com/KALX/dj/222/)"
            ),
        },
    ]

    with (
        patch(
            "app.common.services.user_service.UserService.fetch_airtable_records",
            new_callable=AsyncMock,
            return_value=_airtable_records(airtable_records),
        ),
        patch(
            "app.common.services.spinitron_service.SpinitronService.fetch_all_personas",
            new_callable=AsyncMock,
            return_value={111: "DJ Zed", 222: "Zed, Esq."},
        ),
    ):
        response = client.post(
            "/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"}
        )

    assert response.json()["errors"] == []
    dj = db.query(Staff).filter_by(email="dj@example.com").first()
    db.refresh(dj)
    assert dj.spinitron_ids == [111, 999, 222]
    assert dj.dj_name == "DJ Zed, Zed, Esq."
    assert dj.dj_personas == [
        {"id": 111, "name": "DJ Zed"},
        {"id": 222, "name": "Zed, Esq."},
    ]


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("[Big Bird](https://widgets.spinitron.com/KALX/dj/180642)\n", [180642]),
        ("[Big Bird](https://widgets.spinitron.com/KALX/dj/180642/Big-Bird)", [180642]),
        ("[DJ Zed](https://spinitron.com/KALX/dj/111/)", [111]),
        ("[DJ Zed](http://spinitron.com/KALX/dj/111?x=1)", [111]),
        (
            "[A](https://spinitron.com/KALX/dj/1), [B](https://spinitron.com/KALX/dj/2/B)",
            [1, 2],
        ),
        ("https://spinitron.com/KALX/dj/111abc", []),
        ("[Other](https://example.com/KALX/dj/111/)", []),
        ("DJ Zed", []),
    ],
)
def test_extract_spinitron_ids(raw: str, expected: list[int]):
    """Persona IDs are found whether or not anything follows the ID in the URL."""
    from app.common.services.user_service import _extract_spinitron_ids

    assert _extract_spinitron_ids(raw) == expected


@pytest.mark.asyncio
async def test_sync_paid_staff_gets_promotions_role(client: TestClient, db: Session):
    """Sync: user with 'Paid Staff' + 'Active' statuses gets promotions role after sync."""
    from unittest.mock import patch, AsyncMock

    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")

    airtable_records = [
        # admin@example.com is included so the account triggering the sync
        # isn't itself deactivated for being "missing" from Airtable.
        {
            "Email address": "admin@example.com",
            "Department": ["Promotions"],
            "Status": ["Active"],
        },
        {
            "Email address": "paidstaff@example.com",
            "Department": ["Music"],
            "Status": ["Paid Staff", "Active"],
        },
    ]

    with patch(
        "app.common.services.user_service.UserService.fetch_airtable_records",
        new_callable=AsyncMock,
        return_value=_airtable_records(airtable_records),
    ):
        client.post("/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"})

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "paidstaff@example.com"}
    )
    assert response.status_code == 200
    assert response.json()["role"] == "promotions"


@pytest.mark.asyncio
async def test_sync_idempotent(client: TestClient, db: Session):
    """Test that running sync twice does not duplicate records."""
    from unittest.mock import patch, AsyncMock

    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")

    airtable_records = [
        # admin@example.com is included so the account triggering the sync
        # isn't itself deactivated for being "missing" from Airtable.
        {
            "Email address": "admin@example.com",
            "Department": ["Promotions"],
            "Status": ["Active"],
        },
        {
            "Email address": "user@example.com",
            "Department": ["Library"],
            "Status": ["Active"],
        },
    ]

    with patch(
        "app.common.services.user_service.UserService.fetch_airtable_records",
        new_callable=AsyncMock,
        return_value=_airtable_records(airtable_records),
    ):
        client.post("/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"})
        client.post("/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"})

    assert db.query(Staff).filter_by(email="user@example.com").count() == 1
    assert db.query(StaffStatus).filter_by(status="Active").count() >= 1


PROMOTIONS_REC = "recPromotions0001"
MUSIC_REC = "recMusic000000001"


@pytest.mark.asyncio
async def test_sync_resolves_linked_department_record_ids(client: TestClient, db: Session):
    """Linked "Department" record IDs are stored as department names."""
    from unittest.mock import patch, AsyncMock

    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")

    airtable_records = [
        {
            "Email address": "admin@example.com",
            "Department": [PROMOTIONS_REC],
            "Status": ["Active"],
        },
        {
            "Email address": "user@example.com",
            "Department": [PROMOTIONS_REC, MUSIC_REC],
            "Status": ["Active"],
        },
    ]

    with (
        patch(
            "app.common.services.user_service.UserService.fetch_airtable_records",
            new_callable=AsyncMock,
            return_value=_airtable_records(airtable_records),
        ),
        patch(
            "app.common.services.user_service.UserService.fetch_department_names",
            new_callable=AsyncMock,
            return_value={PROMOTIONS_REC: "Promotions", MUSIC_REC: "Music"},
        ),
    ):
        response = client.post(
            "/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"}
        )

    assert response.status_code == 200
    data = response.json()
    assert data["errors"] == []
    assert "user@example.com" in data["promotions_upserted"]
    user = db.query(Staff).filter_by(email="user@example.com").one()
    assert {d.department for d in user.departments} == {"Promotions", "Music"}
    admin = db.query(Staff).filter_by(email="admin@example.com").one()
    assert {d.department for d in admin.departments} == {"Promotions"}


@pytest.mark.asyncio
async def test_sync_keeps_departments_when_record_ids_unresolved(
    client: TestClient, db: Session
):
    """If department record IDs can't be resolved (e.g. the departments table
    can't be fetched), departments are left as they were, not replaced with
    record IDs, and the sync reports an error."""
    from unittest.mock import patch, AsyncMock
    from fastapi import HTTPException

    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")

    airtable_records = [
        {
            "Email address": "admin@example.com",
            "Department": [PROMOTIONS_REC],
            "Status": ["Active"],
        },
    ]

    with (
        patch(
            "app.common.services.user_service.UserService.fetch_airtable_records",
            new_callable=AsyncMock,
            return_value=_airtable_records(airtable_records),
        ),
        patch(
            "app.common.services.user_service.UserService.fetch_department_names",
            new_callable=AsyncMock,
            side_effect=HTTPException(status_code=503, detail="departments down"),
        ),
    ):
        response = client.post(
            "/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"}
        )

    assert response.status_code == 200
    data = response.json()
    assert "departments down" in data["errors"]
    assert any(PROMOTIONS_REC in e for e in data["errors"])
    assert "admin@example.com" in data["promotions_upserted"]
    admin = db.query(Staff).filter_by(email="admin@example.com").one()
    assert {d.department for d in admin.departments} == {"Promotions"}


@pytest.mark.asyncio
async def test_fetch_department_names_maps_record_ids_to_names():
    """fetch_department_names reads the departments table's "Department" field."""
    from unittest.mock import patch, AsyncMock
    from app.common.services.user_service import UserService

    with patch(
        "app.common.services.user_service.UserService.fetch_airtable_records",
        new_callable=AsyncMock,
        return_value=[
            {"id": PROMOTIONS_REC, "fields": {"Department": "Promotions "}},
            {"id": MUSIC_REC, "fields": {}},
        ],
    ) as fetch:
        names = await UserService.fetch_department_names()

    fetch.assert_awaited_once_with("Department Heads")
    assert names == {PROMOTIONS_REC: "Promotions"}


@pytest.mark.asyncio
async def test_sync_deactivates_staff_missing_from_airtable(
    client: TestClient, db: Session
):
    """Sync removes 'Active' status (only) for staff no longer present in Airtable,
    but leaves their Staff row and other departments/statuses in place."""
    from unittest.mock import patch, AsyncMock

    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")
    gone = _make_promotions_staff(db, "gone@example.com", "Gone User", "555-1111")
    db.add(StaffStatus(staff_id=gone.id, status="Sublist DJ"))
    db.commit()

    # Neither gone@example.com nor its removal is mentioned — it has simply
    # stopped appearing in the Airtable export, same as if the row were
    # deleted there.
    airtable_records = [
        {
            "Email address": "admin@example.com",
            "Department": ["Promotions"],
            "Status": ["Active"],
        },
    ]

    with patch(
        "app.common.services.user_service.UserService.fetch_airtable_records",
        new_callable=AsyncMock,
        return_value=_airtable_records(airtable_records),
    ):
        response = client.post(
            "/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"}
        )

    assert response.status_code == 200
    data = response.json()
    assert data["deactivated"] == ["gone@example.com"]
    assert data["errors"] == []

    # Staff row and non-Active data survive.
    still_there = db.query(Staff).filter_by(email="gone@example.com").first()
    assert still_there is not None
    assert (
        db.query(StaffDepartment)
        .filter_by(staff_id=still_there.id, department="Promotions")
        .first()
        is not None
    )
    assert (
        db.query(StaffStatus)
        .filter_by(staff_id=still_there.id, status="Sublist DJ")
        .first()
        is not None
    )
    # Only "Active" is gone.
    assert (
        db.query(StaffStatus).filter_by(staff_id=still_there.id, status="Active").first()
        is None
    )

    # Locked out of promotions/staff access as a result (a Google-authenticated
    # user off the DJ network with no "Active" status is "unauthorized", not
    # "dj" — see get_current_user()).
    me_response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "gone@example.com"}
    )
    assert me_response.json()["role"] == "unauthorized"

    audit_row = db.query(AuditLog).filter_by(event_type="airtable_sync_deactivated").first()
    assert audit_row is not None
    assert audit_row.details["email"] == "gone@example.com"


@pytest.mark.asyncio
async def test_sync_imports_active_and_new_records_only(client: TestClient, db: Session):
    """Sync imports records whose Status includes 'Active' or '🆕' (a new
    student, not yet Active), and skips the rest as if absent."""
    from unittest.mock import patch, AsyncMock

    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")

    airtable_records = [
        {
            "Email address": "admin@example.com",
            "Department": ["Promotions"],
            "Status": ["Active"],
        },
        {"Email address": "new@example.com", "Department": ["Music"], "Status": ["🆕"]},
        {
            "Email address": "alum@example.com",
            "Department": ["Music"],
            "Status": ["Alumni"],
        },
        {"Email address": "nostatus@example.com", "Department": ["Music"]},
    ]

    with patch(
        "app.common.services.user_service.UserService.fetch_airtable_records",
        new_callable=AsyncMock,
        return_value=_airtable_records(airtable_records),
    ):
        response = client.post(
            "/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"}
        )

    assert response.status_code == 200
    data = response.json()
    assert sorted(data["staff_upserted"]) == ["admin@example.com", "new@example.com"]
    assert data["errors"] == []
    new = db.query(Staff).filter_by(email="new@example.com").first()
    assert {s.status for s in new.statuses} == {"🆕"}
    assert db.query(Staff).filter_by(email="alum@example.com").first() is None
    assert db.query(Staff).filter_by(email="nostatus@example.com").first() is None


@pytest.mark.asyncio
async def test_sync_deactivates_staff_no_longer_active_or_new_in_airtable(
    client: TestClient, db: Session
):
    """Sync removes the 'Active' and '🆕' statuses of staff still listed in
    Airtable but with neither status there, the same as if they'd left the
    table, and leaves their record otherwise untouched."""
    from unittest.mock import patch, AsyncMock

    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")
    _make_active_staff(db, "lapsed@example.com", "Lapsed User", "555-1111")
    _make_new_staff(db, "gone@example.com", "Gone Trainee", "555-2222")

    airtable_records = [
        {
            "Email address": "admin@example.com",
            "Department": ["Promotions"],
            "Status": ["Active"],
        },
        {
            "Email address": "lapsed@example.com",
            "Name": "Renamed, Someone",
            "Status": ["Alumni"],
        },
    ]

    with patch(
        "app.common.services.user_service.UserService.fetch_airtable_records",
        new_callable=AsyncMock,
        return_value=_airtable_records(airtable_records),
    ):
        response = client.post(
            "/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"}
        )

    assert response.status_code == 200
    assert sorted(response.json()["deactivated"]) == [
        "gone@example.com",
        "lapsed@example.com",
    ]

    lapsed = db.query(Staff).filter_by(email="lapsed@example.com").first()
    assert lapsed.name == "Lapsed User"
    assert {s.status for s in lapsed.statuses} == set()
    gone = db.query(Staff).filter_by(email="gone@example.com").first()
    assert {s.status for s in gone.statuses} == set()


@pytest.mark.asyncio
async def test_sync_moves_new_staff_to_active(client: TestClient, db: Session):
    """A '🆕' staff member who becomes Active in Airtable loses '🆕' and gains
    'Active', and isn't reported as deactivated."""
    from unittest.mock import patch, AsyncMock

    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")
    _make_new_staff(db, "trainee@example.com", "Trainee", "555-3333")

    airtable_records = [
        {
            "Email address": "admin@example.com",
            "Department": ["Promotions"],
            "Status": ["Active"],
        },
        {"Email address": "trainee@example.com", "Status": ["Active"]},
    ]

    with patch(
        "app.common.services.user_service.UserService.fetch_airtable_records",
        new_callable=AsyncMock,
        return_value=_airtable_records(airtable_records),
    ):
        response = client.post(
            "/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"}
        )

    assert response.status_code == 200
    assert response.json()["deactivated"] == []
    trainee = db.query(Staff).filter_by(email="trainee@example.com").first()
    assert {s.status for s in trainee.statuses} == {"Active"}


@pytest.mark.asyncio
async def test_sync_skips_deactivation_when_airtable_returns_empty(
    client: TestClient, db: Session
):
    """Sync never deactivates anyone if Airtable returns no records at all
    (e.g. misconfigured credentials) — that would otherwise deactivate the
    entire directory rather than the handful of people actually removed."""
    from unittest.mock import patch, AsyncMock

    _make_promotions_staff(db, "admin@example.com", "Admin", "555-0000")

    with patch(
        "app.common.services.user_service.UserService.fetch_airtable_records",
        new_callable=AsyncMock,
        return_value=[],
    ):
        response = client.post(
            "/api/users/sync", headers={"X-Forwarded-User": "admin@example.com"}
        )

    assert response.status_code == 200
    assert response.json()["deactivated"] == []

    admin = db.query(Staff).filter_by(email="admin@example.com").first()
    assert (
        db.query(StaffStatus).filter_by(staff_id=admin.id, status="Active").first()
        is not None
    )


# --- Notification preferences tests ---


def test_get_notification_preferences_creates_defaults(client: TestClient, db: Session):
    """GET notification-preferences creates and returns defaults when none exist."""
    _make_active_staff(db, "staff@example.com", "Staff User", "555-5678")

    response = client.get(
        "/api/users/notification-preferences",
        headers={"X-Forwarded-User": "staff@example.com"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email_enabled"] is True


def test_get_notification_preferences_returns_existing(client: TestClient, db: Session):
    """GET notification-preferences returns stored value when a row already exists."""
    staff = Staff(email="staff@example.com", name="Staff User", phone="555-5678")
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    db.add(NotificationPreferences(staff_id=staff.id, email_enabled=False))
    db.commit()

    response = client.get(
        "/api/users/notification-preferences",
        headers={"X-Forwarded-User": "staff@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["email_enabled"] is False


def test_update_notification_preferences(client: TestClient, db: Session):
    """PUT notification-preferences persists the new value."""
    _make_active_staff(db, "staff@example.com", "Staff User", "555-5678")
    staff = db.query(Staff).filter_by(email="staff@example.com").first()

    response = client.put(
        "/api/users/notification-preferences",
        json={"email_enabled": False},
        headers={"X-Forwarded-User": "staff@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["email_enabled"] is False

    # Verify persisted
    prefs = db.query(NotificationPreferences).filter_by(staff_id=staff.id).first()
    assert prefs is not None
    assert prefs.email_enabled is False


def test_notification_preferences_promotions_staff(client: TestClient, db: Session):
    """Promotions staff can also get and update notification preferences."""
    _make_promotions_staff(db, "promo@example.com", "Promo User", "555-1234")

    response = client.get(
        "/api/users/notification-preferences",
        headers={"X-Forwarded-User": "promo@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["email_enabled"] is True


def test_notification_preferences_requires_authentication(client: TestClient):
    """
    Notification preferences endpoints with no identity are rejected at the auth layer.
    """
    assert client.get("/api/users/notification-preferences").status_code == 400
    assert (
        client.put(
            "/api/users/notification-preferences", json={"email_enabled": False}
        ).status_code
        == 400
    )


def test_notification_preferences_dj_forbidden(client: TestClient):
    """DJs (authenticated but no staff record) get 403 for notification preferences."""
    response = client.get(
        "/api/users/notification-preferences",
        headers={"X-Forwarded-User": "dj@example.com"},
    )
    assert response.status_code == 403


# --- Genre preferences tests ---


def test_get_genre_preferences_creates_defaults(client: TestClient, db: Session):
    """GET genre-preferences creates and returns an empty list when none exist."""
    _make_active_staff(db, "staff@example.com", "Staff User", "555-5678")

    response = client.get(
        "/api/users/genre-preferences",
        headers={"X-Forwarded-User": "staff@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["genres"] == []


def test_get_genre_preferences_returns_existing(client: TestClient, db: Session):
    """GET genre-preferences returns stored value when a row already exists."""
    staff = Staff(email="staff@example.com", name="Staff User", phone="555-5678")
    db.add(staff)
    db.flush()
    db.add(StaffStatus(staff_id=staff.id, status="Active"))
    db.add(StaffGenrePreference(staff_id=staff.id, genres=["rock", "jazz"]))
    db.commit()

    response = client.get(
        "/api/users/genre-preferences",
        headers={"X-Forwarded-User": "staff@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["genres"] == ["rock", "jazz"]


def test_update_genre_preferences_normalizes_and_persists(client: TestClient, db: Session):
    """PUT genre-preferences trims, lowercases, dedupes, and sorts the genres."""
    _make_active_staff(db, "staff@example.com", "Staff User", "555-5678")
    staff = db.query(Staff).filter_by(email="staff@example.com").first()

    response = client.put(
        "/api/users/genre-preferences",
        json={"genres": [" Rock ", "Jazz", "rock", ""]},
        headers={"X-Forwarded-User": "staff@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["genres"] == ["jazz", "rock"]

    prefs = db.query(StaffGenrePreference).filter_by(staff_id=staff.id).first()
    assert prefs is not None
    assert prefs.genres == ["jazz", "rock"]


def test_genre_preferences_promotions_staff(client: TestClient, db: Session):
    """Promotions staff can also get and update genre preferences."""
    _make_promotions_staff(db, "promo@example.com", "Promo User", "555-1234")

    response = client.get(
        "/api/users/genre-preferences",
        headers={"X-Forwarded-User": "promo@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["genres"] == []


def test_genre_preferences_requires_authentication(client: TestClient):
    """Genre preferences endpoints with no identity are rejected at the auth layer."""
    assert client.get("/api/users/genre-preferences").status_code == 400
    assert (
        client.put("/api/users/genre-preferences", json={"genres": []}).status_code == 400
    )


def test_genre_preferences_dj_forbidden(client: TestClient):
    """DJs (authenticated but no staff record) get 403 for genre preferences."""
    response = client.get(
        "/api/users/genre-preferences",
        headers={"X-Forwarded-User": "dj@example.com"},
    )
    assert response.status_code == 403


def test_genre_preferences_use_impersonated_identity(
    client: TestClient, db: Session, monkeypatch
):
    """Staging: impersonating another staff member reads/writes their genre
    preferences, not the impersonator's own."""
    from app import config
    from app.models.impersonation_session import ImpersonationSession

    monkeypatch.setattr(config.settings, "environment", "staging")

    promo = _make_promotions_staff(db, "promo@example.com", "Promo User", "555-1234")
    target = _make_active_staff(db, "staff@example.com", "Staff User", "555-5678")
    db.add(StaffGenrePreference(staff_id=promo.id, genres=["metal"]))
    db.add(StaffGenrePreference(staff_id=target.id, genres=["jazz"]))
    db.add(
        ImpersonationSession(
            real_email="promo@example.com", impersonated_email="staff@example.com"
        )
    )
    db.commit()

    response = client.get(
        "/api/users/genre-preferences",
        headers={"X-Forwarded-User": "promo@example.com"},
    )
    assert response.status_code == 200
    assert response.json()["genres"] == ["jazz"]

    response = client.put(
        "/api/users/genre-preferences",
        json={"genres": ["blues"]},
        headers={"X-Forwarded-User": "promo@example.com"},
    )
    assert response.status_code == 200
    assert response.json()["genres"] == ["blues"]

    db.refresh(promo)
    assert db.query(StaffGenrePreference).filter_by(staff_id=promo.id).first().genres == [
        "metal"
    ]
    assert db.query(StaffGenrePreference).filter_by(staff_id=target.id).first().genres == [
        "blues"
    ]


def test_notification_preferences_use_impersonated_identity(
    client: TestClient, db: Session, monkeypatch
):
    """Staging: impersonating another staff member reads/writes their
    notification preferences, not the impersonator's own."""
    from app import config
    from app.models.impersonation_session import ImpersonationSession

    monkeypatch.setattr(config.settings, "environment", "staging")

    promo = _make_promotions_staff(db, "promo@example.com", "Promo User", "555-1234")
    target = _make_active_staff(db, "staff@example.com", "Staff User", "555-5678")
    db.add(NotificationPreferences(staff_id=promo.id, email_enabled=False))
    db.add(NotificationPreferences(staff_id=target.id, email_enabled=False))
    db.add(
        ImpersonationSession(
            real_email="promo@example.com", impersonated_email="staff@example.com"
        )
    )
    db.commit()

    response = client.get(
        "/api/users/notification-preferences",
        headers={"X-Forwarded-User": "promo@example.com"},
    )
    assert response.status_code == 200
    assert response.json()["email_enabled"] is False

    response = client.put(
        "/api/users/notification-preferences",
        json={"email_enabled": True},
        headers={"X-Forwarded-User": "promo@example.com"},
    )
    assert response.status_code == 200

    assert (
        db.query(NotificationPreferences).filter_by(staff_id=promo.id).first().email_enabled
        is False
    )
    assert (
        db.query(NotificationPreferences)
        .filter_by(staff_id=target.id)
        .first()
        .email_enabled
        is True
    )


def test_get_current_user_new_staff(client: TestClient, db: Session):
    """'🆕' status → role=staff, but no staff pass claims."""
    _make_new_staff(db, "trainee@example.com", "Trainee", "555-3333")

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "trainee@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "staff"
    assert data["can_claim_staff_passes"] is False
    assert data["profile"]["name"] == "Trainee"
    assert data["is_site_admin"] is False
    assert data["is_promotions_admin"] is False


def test_get_current_user_new_promotions_member(client: TestClient, db: Session):
    """'🆕' Promotions member → role=promotions and promotions admin, but no
    staff pass claims and not a site admin."""
    _make_new_staff(db, "newpromo@example.com", "New Promo", "555-4444", "Promotions")

    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "newpromo@example.com"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "promotions"
    assert data["can_claim_staff_passes"] is False
    assert data["is_promotions_admin"] is True
    assert data["is_site_admin"] is False


def test_get_current_user_active_staff_can_claim_staff_passes(
    client: TestClient, db: Session
):
    """Active staff and promotions staff can claim staff passes."""
    _make_active_staff(db, "staff@example.com", "Staff", "555-5555")
    _make_promotions_staff(db, "promo@example.com", "Promo", "555-6666")

    for email in ("staff@example.com", "promo@example.com"):
        response = client.get("/api/users/me", headers={"X-Forwarded-User": email})
        assert response.json()["can_claim_staff_passes"] is True


def test_get_current_user_can_claim_tabler_passes(client: TestClient, db: Session):
    """Only current staff in the Publicity department can claim tabler passes."""
    from app.models.staff_department import StaffDepartment

    pub = _make_active_staff(db, "pub@example.com", "Pub", "555-7777")
    db.add(StaffDepartment(staff_id=pub.id, department="Publicity"))
    db.commit()
    _make_active_staff(db, "staff@example.com", "Staff", "555-5555")

    response = client.get("/api/users/me", headers={"X-Forwarded-User": "pub@example.com"})
    assert response.json()["can_claim_tabler_passes"] is True
    response = client.get(
        "/api/users/me", headers={"X-Forwarded-User": "staff@example.com"}
    )
    assert response.json()["can_claim_tabler_passes"] is False


def test_new_staff_is_not_site_admin_even_as_paid_staff(db: Session):
    """Site admin stays Active-only, whatever else a '🆕' person has."""
    from app.auth import is_site_admin

    trainee = _make_new_staff(db, "trainee@example.com", "Trainee", "555-3333")
    db.add(StaffStatus(staff_id=trainee.id, status="Paid Staff"))
    db.commit()
    db.refresh(trainee)

    assert is_site_admin(db, trainee) is False
