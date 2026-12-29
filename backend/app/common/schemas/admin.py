"""Schemas for the app-wide admin tools (KALX Staff Admin)."""

from typing import Any

from pydantic import BaseModel

from app.common.schemas.types import UtcDatetime


class JobStatus(BaseModel):
    id: str
    name: str
    # The part of the app the job belongs to, one of `app.common.areas`
    area: str
    # Whether the job can be run by hand (by site admins)
    can_run: bool
    # When it last ran without failing
    last_run_at: str | None
    next_run_at: str | None
    # Set while it's failing: since when, and the latest reason
    failing_since: UtcDatetime | None = None
    failure_reason: str | None = None
    # Whether it should have succeeded again by now
    overdue: bool = False


class JobRunResult(BaseModel):
    success: bool
    message: str


class ImpersonateRequest(BaseModel):
    email: str | None = None
    is_dj_network: bool = False
    is_station_office_network: bool = False


class UserListItem(BaseModel):
    email: str
    name: str
    role: str  # "promotions" or "staff"
    # Whether they're a Recruit (in their first 3 months, not yet a Staffer)
    is_recruit: bool = False


class AuditLogItem(BaseModel):
    id: int
    occurred_at: UtcDatetime
    event_type: str
    # The part of the app the event belongs to, one of `app.common.areas`
    area: str
    actor_email: str | None
    actor_role: str | None
    entity_type: str | None
    entity_id: int | None
    details: Any | None


class AuditLogFilterOptions(BaseModel):
    """The values the audit log's filters can autocomplete to."""

    # Every event type in the entries the admin can see, alphabetical
    event_types: list[str]
    # Every actor email in those entries, alphabetical
    actor_emails: list[str]
    # Every actor role in those entries, alphabetical
    actor_roles: list[str]
