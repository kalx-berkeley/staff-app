"""Tests for the migration that replaces the "Active" and "🆕" statuses with lifecycles."""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.config import settings

BACKEND = Path(__file__).resolve().parents[2]
BEFORE = "e5b9d3f7a1c2"
MIGRATION = "f6c1a8d4e2b7"
NOW = "2026-12-01 12:00:00"

STATUSES = {
    1: ["Active", "Paid Staff"],
    2: ["🆕", "DJ in training"],
    3: ["Active", "🆕"],
    4: ["Sublist DJ"],
    5: [],
}


@pytest.fixture
def database(tmp_path, monkeypatch):
    """A database with staff, migrated to just before the lifecycle migration."""
    path = tmp_path / "staff-app.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{path}")
    # No config file, so Alembic leaves the app's logging alone
    config = Config()
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(config, BEFORE)
    conn = sqlite3.connect(path)
    for staff_id, statuses in STATUSES.items():
        conn.execute(
            "INSERT INTO staff (id, email, name, phone, created_at, updated_at)"
            " VALUES (?, ?, 'Someone', '', ?, ?)",
            (staff_id, f"{staff_id}@example.com", NOW, NOW),
        )
        conn.executemany(
            "INSERT INTO staff_statuses (staff_id, status) VALUES (?, ?)",
            [(staff_id, status) for status in statuses],
        )
    conn.commit()
    yield conn, config
    conn.close()


def _statuses(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    return sorted(conn.execute("SELECT staff_id, status FROM staff_statuses"))


def test_upgrade_turns_statuses_into_lifecycles(database):
    conn, config = database
    command.upgrade(config, MIGRATION)
    assert dict(conn.execute("SELECT id, lifecycle FROM staff")) == {
        1: "Staffer",
        2: "Recruit",
        # Both statuses: a Staffer
        3: "Staffer",
        4: None,
        5: None,
    }
    assert _statuses(conn) == [(1, "Paid Staff"), (2, "DJ in training"), (4, "Sublist DJ")]


def test_downgrade_turns_lifecycles_back_into_statuses(database):
    conn, config = database
    command.upgrade(config, MIGRATION)
    command.downgrade(config, BEFORE)
    assert _statuses(conn) == [
        (1, "Active"),
        (1, "Paid Staff"),
        (2, "DJ in training"),
        (2, "🆕"),
        (3, "Active"),
        (4, "Sublist DJ"),
    ]
