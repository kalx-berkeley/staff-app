"""
Caller ID status (docs/pass-giveaway/specs/caller-id/plan.md, decisions 14
and 22): the DJ pages report whether the studio agent works, and KALX Staff
Admin shows it, with whether the agent needs updating.
"""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import check_dj_access, get_site_or_promotions_admin
from app.common.schemas.types import UtcDatetime
from app.database import get_db
from app.models.staff import Staff
from app.pass_giveaway.guest_redaction import GuestRedactingRoute
from app.pass_giveaway.services import studio_agent, tracking

dj_router = APIRouter(prefix="/api/dj", tags=["dj"], route_class=GuestRedactingRoute)
admin_router = APIRouter(
    prefix="/api/pass-giveaway/admin",
    tags=["pass-giveaway-admin"],
    route_class=GuestRedactingRoute,
)


class StatusReport(BaseModel):
    state: Literal["ok", "agent_unreachable", "modem_disconnected", "agent_too_old"]
    # Such as "Line 2 modem disconnected"
    detail: Optional[str] = Field(None, max_length=200)
    agent_version: Optional[str] = Field(None, max_length=20)


class StudioAgentStatusResponse(BaseModel):
    # Null until a DJ page has reported
    state: Optional[str] = None
    state_label: Optional[str] = None
    detail: Optional[str] = None
    since: Optional[UtcDatetime] = None
    last_report_at: Optional[UtcDatetime] = None
    agent_version: Optional[str] = None
    expected_version: str
    update_available: bool


@dj_router.post("/caller-id-status", status_code=status.HTTP_204_NO_CONTENT)
def report_caller_id_status(
    body: StatusReport,
    dj_access: bool = Depends(check_dj_access),
    dj: Optional[tracking.DjTracking] = Depends(tracking.dj_tracking),
    db: Session = Depends(get_db),
) -> None:
    """
    A DJ page in the studio says whether caller ID works, on every change and
    once a minute. Only the studio's own pages count.
    """
    if dj is None or dj.network is None:
        return
    studio_agent.report(db, body.state, body.detail, body.agent_version)


@admin_router.get("/studio-agent", response_model=StudioAgentStatusResponse)
def get_studio_agent_status(
    admin: Staff = Depends(get_site_or_promotions_admin), db: Session = Depends(get_db)
):
    """Caller ID's state in the studio, for KALX Staff Admin."""
    return studio_agent.current(db)
