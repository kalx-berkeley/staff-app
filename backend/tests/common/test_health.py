"""Tests for the public health check."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.common.services import job_health, problem_alerts
from app.database import get_db
from app.main import app

# Someone on the internet, as Apache passes them on
OUTSIDE = {"X-Forwarded-For": "203.0.113.9"}


def _ago(**kwargs) -> datetime:
    return datetime.now(timezone.utc) - timedelta(**kwargs)


@pytest.fixture(autouse=True)
def running(monkeypatch):
    """A scheduler that started long ago and ran a check just now."""
    monkeypatch.setattr(job_health, "_started_at", _ago(days=1))
    monkeypatch.setattr(job_health, "_checked_at", _ago(minutes=4))


def test_ok_without_signing_in(client: TestClient):
    response = client.get("/api/health", headers=OUTSIDE)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["Cache-Control"] == "no-store"
    assert client.head("/api/health", headers=OUTSIDE).status_code == 200


@pytest.mark.parametrize(
    "started, checked, code",
    [
        (None, None, 503),
        (_ago(minutes=2), None, 200),
        (_ago(minutes=20), None, 503),
        (_ago(days=1), _ago(minutes=20), 503),
    ],
    ids=["never-started", "just-started", "no-check-yet", "stopped"],
)
def test_fails_when_the_scheduler_is_not_running_jobs(
    client: TestClient, monkeypatch, started, checked, code
):
    monkeypatch.setattr(job_health, "_started_at", started)
    monkeypatch.setattr(job_health, "_checked_at", checked)

    assert client.get("/api/health", headers=OUTSIDE).status_code == code


def test_fails_without_details_when_the_database_is_broken(client: TestClient):
    class BrokenSession:
        def query(self, *args):
            raise OperationalError("SELECT", {}, Exception("disk I/O error"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()

    response = client.get("/api/health", headers=OUTSIDE)

    assert response.status_code == 503
    assert response.json() == {"status": "failing"}


def test_the_scheduled_check_counts_even_when_it_fails(monkeypatch):
    monkeypatch.setattr(job_health, "_checked_at", None)

    def fail(db):
        raise ValueError("a bug in the check")

    monkeypatch.setattr(problem_alerts, "process", fail)
    problem_alerts.run_scheduled()

    assert job_health.scheduler_is_running()
