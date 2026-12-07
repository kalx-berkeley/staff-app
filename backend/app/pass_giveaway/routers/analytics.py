"""
Tracking endpoints for KALX Staff Analytics, called by the pass giveaway's
DJ view and station office pages.

These are open to DJ studio and station office guests on purpose (see
SECURITY.md, "Guest Access From Trusted Networks"), because that's who they
track. They only record events: they take a few short fields and return
nothing.
"""

from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import check_dj_access
from app.common.services import tracking_service
from app.database import get_db
from app.pass_giveaway.guest_redaction import GuestRedactingRoute
from app.pass_giveaway.services.on_air_identity import OnAirIdentity, dj_identity
from app.pass_giveaway.services import studio_calls, tracking
from app.pass_giveaway.services.on_air_identity import credit
from app.rate_limiter import create_rate_limit_dependency

router = APIRouter(
    prefix="/api/pass-giveaway/analytics",
    tags=["pass-giveaway-analytics"],
    route_class=GuestRedactingRoute,
)

_tracking_rate_limit = create_rate_limit_dependency(
    max_requests=120, window_seconds=60, scope="pass_giveaway_tracking"
)

_ID_PATTERN = r"^[A-Za-z0-9_-]{8,64}$"


class GuestSessionRequest(BaseModel):
    session_id: str = Field(..., pattern=_ID_PATTERN)


class StudioCallRequest(BaseModel):
    """A call to the studio's phone lines that stopped ringing (caller ID)."""

    # The studio agent's call ID
    call_id: str = Field(..., pattern=_ID_PATTERN)
    line: Optional[int] = Field(None, ge=1, le=9)
    started_at: datetime
    number: str = Field("", max_length=20)
    number_status: Literal["known", "private", "unavailable", "none"]


class GiveawayVisitRequest(BaseModel):
    # Who the visit is by comes from the Spinitron schedule
    visit_id: str = Field(..., pattern=_ID_PATTERN)
    show_id: int


@router.post("/session", status_code=status.HTTP_204_NO_CONTENT)
def record_guest_session(
    body: GuestSessionRequest,
    x_forwarded_user: Optional[str] = Header(None, alias="X-Forwarded-User"),
    x_forwarded_for: Optional[str] = Header(None, alias="X-Forwarded-For"),
    x_dj_network: Optional[str] = Header(None, alias="X-DJ-Network"),
    x_station_office_network: Optional[str] = Header(
        None, alias="X-Station-Office-Network"
    ),
    _rate_limit: None = Depends(_tracking_rate_limit),
    db: Session = Depends(get_db),
) -> None:
    """
    Record a DJ studio or station office guest session.

    The page starts a session per tab, and a new one after 30 minutes idle.
    Signed-in users are counted by their active days instead, so this does
    nothing for them.
    """
    if x_forwarded_user:
        return
    network = tracking_service.request_network(
        x_dj_network, x_station_office_network, x_forwarded_for
    )
    if network:
        tracking.record_guest_session(db, network, body.session_id)


@router.post("/giveaway-visits", status_code=status.HTTP_204_NO_CONTENT)
def record_giveaway_visit(
    body: GiveawayVisitRequest,
    dj_access: bool = Depends(check_dj_access),
    dj: Optional[tracking.DjTracking] = Depends(tracking.dj_tracking),
    identity: Optional[OnAirIdentity] = Depends(dj_identity),
    _rate_limit: None = Depends(_tracking_rate_limit),
    db: Session = Depends(get_db),
) -> None:
    """
    Record a visit to a show's "I'm off the mic" page by who is on air, or
    continue it after a reload.
    """
    if dj is not None:
        tracking.start_visit(db, dj, body.visit_id, body.show_id, identity)


@router.put("/giveaway-visits/{visit_id}/dj", status_code=status.HTTP_204_NO_CONTENT)
def set_giveaway_visit_dj(
    visit_id: str,
    dj_access: bool = Depends(check_dj_access),
    dj: Optional[tracking.DjTracking] = Depends(tracking.dj_tracking),
    identity: Optional[OnAirIdentity] = Depends(dj_identity),
    _rate_limit: None = Depends(_tracking_rate_limit),
    db: Session = Depends(get_db),
) -> None:
    """
    Move the visit to who is on air now (the page calls this after switching
    early).
    """
    if dj is not None and len(visit_id) <= 64:
        tracking.set_visit_dj(db, visit_id, identity)


@router.post("/studio-calls", status_code=status.HTTP_204_NO_CONTENT)
def record_studio_call(
    body: StudioCallRequest,
    dj_access: bool = Depends(check_dj_access),
    dj: Optional[tracking.DjTracking] = Depends(tracking.dj_tracking),
    identity: Optional[OnAirIdentity] = Depends(dj_identity),
    _rate_limit: None = Depends(_tracking_rate_limit),
    db: Session = Depends(get_db),
) -> None:
    """
    Record a call to the studio's phone lines once it stops ringing, for the
    call log and KALX Staff Analytics (caller ID decisions 3 and 20). Every
    open DJ window reports it; it's stored once.
    """
    if dj is None or dj.network != tracking_service.DJ_STUDIO_NETWORK:
        return
    persona_id, specialty_show_id = credit(identity)
    studio_calls.record_call(
        db,
        studio_calls.ReportedCall(
            call_id=body.call_id,
            line=body.line,
            started_at=body.started_at,
            number=body.number,
            number_status=body.number_status,
        ),
        persona_id=persona_id,
        specialty_show_id=specialty_show_id,
    )
