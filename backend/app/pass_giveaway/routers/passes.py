"""Pass API endpoints."""

import logging
from datetime import date as date_type
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Header, Query, status
from sqlalchemy.orm import Session

from app.common.areas import PASS_GIVEAWAY_AREA
from app.database import get_db
from app.pass_giveaway.schemas.pass_schema import (
    ClaimData,
    GuestAddData,
    GuestNameData,
    DjLeave,
    DjSuggestion,
    GiveawayData,
    Identity,
    IdentitySchedule,
    MyIdentity,
    PreassignmentData,
    SelfPreassignmentData,
    PassResponse,
    TablerAssignData,
    WinnerReleaseData,
    WinnerUpdateData,
)
from app.pass_giveaway.services.alternate_service import AlternateService
from app.common.services.spinitron_personas import staff_persona_ids
from app.pass_giveaway.services.identities import (
    current_show,
    my_identities,
    promotions_identities,
    resolve_reservation,
    staff_persona_identities,
    staff_persona_name,
)
from app.pass_giveaway.services import tabler_service
from app.pass_giveaway.services import age_check
from app.pass_giveaway.services.specialty_show_membership import (
    is_member as is_show_member,
    member_show_ids,
)
from app.pass_giveaway.services.on_air_identity import (
    OnAirIdentity,
    credit,
    dj_identity,
    identity_label,
)
from app.pass_giveaway.services.pass_service import (
    PassService,
    normalize_phone,
    format_phone,
)
from app.common.services import audit_service, tracking_service
from app.pass_giveaway.services.spinitron_upcoming_schedule_service import (
    SpinitronUpcomingScheduleService,
)
from app.auth import (
    require_promotions_or_staff,
    require_staff_pass_claimant,
    resolve_effective_email,
    get_promotions_staff,
    get_staff_member,
    check_dj_access,
    check_dj_giveaway_access,
    check_station_office_access,
    is_ip_in_network,
    is_current_staff,
    is_site_admin,
    require_authentication,
    _is_promotions_staff,
)
from app.config import settings
from app.rate_limiter import create_rate_limit_dependency
from app.pass_giveaway.services.tracking import (
    DjTracking,
    dj_tracking,
    record_giveaway_after_suggestion,
    record_visit_outcome,
)
from app.models.staff import Staff
from app.models.on_air_winner import OnAirWinner
from app.models.pass_model import Pass
from app.models.show import Show
from app.models.venue import Venue
from app.models.specialty_show import SpecialtyShow
from app.pass_giveaway.guest_redaction import (
    GuestRedactingRoute,
    keeps_winner_contact,
    keeps_winner_email,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["passes"], route_class=GuestRedactingRoute)


def _dj_details(identity: OnAirIdentity | None) -> dict:
    """Who was on air, for an audit log entry's details."""
    persona_id, specialty_show_id = credit(identity)
    return {
        "dj": identity_label(identity) or None,
        "persona_id": persona_id,
        "specialty_show_id": specialty_show_id,
    }


def _preassigned_to(pass_item: Pass, identity: OnAirIdentity | None) -> bool:
    """Whether *pass_item* is pre-assigned to *identity* (its show, or its persona)."""
    if identity is None:
        return False
    if identity.specialty_show_id is not None:
        if pass_item.preassigned_specialty_show_id == identity.specialty_show_id:
            return True
        if identity.kind == "talk":
            return False
    return (
        identity.persona_id is not None
        and pass_item.preassigned_specialty_show_id is None
        and pass_item.preassigned_persona_id == identity.persona_id
    )


# 60 requests per 60 s per IP: allows normal office use while blocking automated scanning
_phone_search_rate_limit = create_rate_limit_dependency(max_requests=60, window_seconds=60)


def _notify_venue_owners_of_winner_release(
    db,
    show,
    winner_name: str,
    winner_phone: str,
    actor_name: str,
    actor_email: str,
    reason: str,
) -> None:
    from datetime import datetime, timezone
    from app.common.pacific_time import format_pacific_datetime
    from app.common.services import notification_service
    from app.models.notification_preferences import NotificationPreferences

    released_at = format_pacific_datetime(datetime.now(timezone.utc))
    body = "\n".join([
        (
            f'Passes for "{show.event_name}" at {show.venue.name} on {show.show_date} have'
            " been released."
        ),
        "",
        f"Released at: {released_at}",
        f"Released by: {actor_name} <{actor_email}>",
        f"Reason: {reason}",
        "",
        f"Pass winner removed: {winner_name} ({format_phone(winner_phone)})",
        "",
        "The passes are now available to be given away again.",
    ])
    subject = f"Pass winner released: {show.event_name}"

    for owner in show.venue.owners:
        if not owner.staff:
            continue
        prefs = (
            db.query(NotificationPreferences)
            .filter(NotificationPreferences.staff_id == owner.staff.id)
            .first()
        )
        email_enabled = prefs.email_enabled if prefs else True
        if email_enabled:
            notification_service.send_email(
                to_email=owner.staff.email,
                subject=subject,
                body_text=body,
                db=db,
                area=PASS_GIVEAWAY_AREA,
            )


@router.get("/shows/{show_id}/passes", response_model=list[PassResponse])
def get_show_passes(
    show_id: int,
    db: Session = Depends(get_db),
):
    """
    Get all passes for a show.

    Security enforced by check_apache_auth_layer (applied to all API routes).

    Args:
        show_id: Show ID

    Returns:
        List of passes for the show
    """
    from app.models.pass_model import Pass

    passes = db.query(Pass).filter(Pass.show_id == show_id).all()
    return [PassResponse.model_validate(pass_item) for pass_item in passes]


@router.post("/passes/{pass_id}/giveaway", response_model=PassResponse)
def give_away_pass(
    pass_id: int,
    giveaway_data: GiveawayData,
    dj_access: bool = Depends(check_dj_giveaway_access),
    dj: DjTracking | None = Depends(dj_tracking),
    identity: OnAirIdentity | None = Depends(dj_identity),
    db: Session = Depends(get_db),
):
    """
    Give away a pass pair, credited to who the schedule says is on air.

    Requires DJ studio network access (or, in staging, Sublist DJ staff or
    impersonating the DJ studio network). Promotions staff elsewhere see the
    DJ giveaway page view only and cannot record a real giveaway. With no
    one on air (a placeholder persona, a gap) the giveaway is unattributed.

    Args:
        pass_id: Pass ID
        giveaway_data: Giveaway data with recipient info
        dj_access: DJ access validation
        identity: Who is on air

    Returns:
        Updated pass_item
    """
    # Check winner eligibility before the giveaway to detect overrides.
    override_details: dict | None = None
    pre_pass = db.query(Pass).filter(Pass.id == pass_id).first()
    if pre_pass and pre_pass.show:
        override_details = PassService.find_win_frequency_conflict(
            db, pre_pass.show, giveaway_data.recipient_phone
        )

    pass_item = PassService.give_away_pass_pair(db, pass_id, giveaway_data, identity)
    dj_details = _dj_details(identity)

    audit_service.log_event(
        db,
        event_type="pass_given_away",
        area=PASS_GIVEAWAY_AREA,
        actor_role="dj",
        entity_type="pass",
        entity_id=pass_item.id,
        details={
            **dj_details,
            "recipient_name": giveaway_data.recipient_name,
            "recipient_phone": giveaway_data.recipient_phone,
            "show_id": pass_item.show_id,
        },
    )

    if override_details:
        audit_service.log_event(
            db,
            event_type="venue_frequency_override",
            area=PASS_GIVEAWAY_AREA,
            actor_role="dj",
            entity_type="pass",
            entity_id=pass_item.id,
            details={**override_details, **dj_details},
        )

    record_visit_outcome(
        db, dj, giveaway_data.visit_id, pass_item.show_id, "given_away", identity
    )
    record_giveaway_after_suggestion(db, dj, pass_item.show_id, pass_item.id)

    return PassResponse.model_validate(pass_item)


@router.get("/passes/{pass_id}/winner", response_model=PassResponse)
@keeps_winner_email
def get_winner_for_edit(
    pass_id: int,
    dj_access: bool = Depends(check_dj_giveaway_access),
    identity: OnAirIdentity | None = Depends(dj_identity),
    db: Session = Depends(get_db),
):
    """
    Get a pass pair's on-air winner, including their email, for the DJ to correct.

    Requires DJ studio network access (or, in staging, Sublist DJ staff), the
    passes to have been credited to who is on air now, less than 4 hours since
    the giveaway, and a show that isn't closed. Unlike other guest responses,
    this one keeps the winner's email, so the edit form can show what was typed.

    Args:
        pass_id: Pass ID
        dj_access: DJ giveaway access validation
        identity: Who is on air

    Returns:
        The pass, with the winner's details
    """
    pass_item = PassService.get_winner_for_dj_edit(db, pass_id, identity)
    return PassResponse.model_validate(pass_item)


@router.patch("/passes/{pass_id}/winner", response_model=PassResponse)
def update_winner(
    pass_id: int,
    update_data: WinnerUpdateData,
    dj_access: bool = Depends(check_dj_giveaway_access),
    identity: OnAirIdentity | None = Depends(dj_identity),
    db: Session = Depends(get_db),
):
    """
    Correct a pass pair's on-air winner (for example, a typo in their name).

    Has the same requirements as get_winner_for_edit. Clearing the email is
    refused when the venue
    requires one. A new phone number is checked against the venue's
    win-frequency limit and an override is audit-logged, as for a giveaway.

    Args:
        pass_id: Pass ID
        update_data: The corrected details
        dj_access: DJ giveaway access validation
        identity: Who is on air

    Returns:
        The updated pass
    """
    pass_item = PassService.get_winner_for_dj_edit(db, pass_id, identity)
    dj_details = _dj_details(identity)

    override_details = None
    if normalize_phone(update_data.recipient_phone) != pass_item.recipient_phone:
        override_details = PassService.find_win_frequency_conflict(
            db, pass_item.show, update_data.recipient_phone, exclude_pass_id=pass_item.id
        )

    before, after = PassService.update_on_air_winner(db, pass_item, update_data)

    audit_service.log_event(
        db,
        event_type="on_air_winner_updated",
        area=PASS_GIVEAWAY_AREA,
        actor_role="dj",
        entity_type="pass",
        entity_id=pass_item.id,
        details={
            **dj_details,
            "show_id": pass_item.show_id,
            "before": before,
            "after": after,
        },
    )

    if override_details:
        audit_service.log_event(
            db,
            event_type="venue_frequency_override",
            area=PASS_GIVEAWAY_AREA,
            actor_role="dj",
            entity_type="pass",
            entity_id=pass_item.id,
            details={**override_details, **dj_details, "winner_edit": True},
        )

    return PassResponse.model_validate(pass_item)


@router.post("/passes/{pass_id}/claim", response_model=PassResponse)
def claim_pass(
    pass_id: int,
    claim_data: ClaimData = ClaimData(),
    user_info: tuple = Depends(require_staff_pass_claimant),
    db: Session = Depends(get_db),
):
    """
    Claim a staff pass, optionally with a +1 guest reservation.

    Requires staff member or promotions staff authentication.
    Staff members are recorded as the claimant; promotions staff may claim
    without a staff record (staff_id will be null).

    When ``has_guest=True`` in the request body, a second available staff pass
    is atomically reserved as a guest hold.  If the target pass is currently a
    guest hold, the existing reservation is displaced and the original staff
    member is notified.

    Args:
        pass_id: Pass ID
        claim_data: Optional guest-claim fields
        user_info: Tuple of (role, user) from authentication
        db: Database session

    Returns:
        Updated pass_item
    """
    role, user = user_info
    if role == "staff":
        staff_id = user.id
    else:
        # Promotions staff are also in the staff table; look up by email so
        # their name is recorded on the claimed pass.
        staff_member = db.query(Staff).filter(Staff.email == user.email).first()
        staff_id = staff_member.id if staff_member else None

    # Block direct claims while lottery is active; direct claimants must enter via lottery
    target_pass = db.query(Pass).filter(Pass.id == pass_id).first()
    if target_pass:
        show = db.query(Show).filter(Show.id == target_pass.show_id).first()
        if show:
            from app.pass_giveaway.services.lottery_service import LotteryService

            if LotteryService.is_lottery_active(show):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "This show has an active lottery window. Use the lottery entry"
                        " endpoint instead of claiming a pass directly."
                    ),
                )

    pass_item = PassService.claim_staff_pass(
        db,
        pass_id,
        staff_id,
        has_guest=claim_data.has_guest,
        guest_name=claim_data.guest_name,
        guest_fallback=claim_data.guest_fallback,
    )

    audit_service.log_event(
        db,
        event_type="pass_claimed",
        area=PASS_GIVEAWAY_AREA,
        actor_email=user.email,
        actor_role=role,
        entity_type="pass",
        entity_id=pass_item.id,
        details={
            "staff_id": staff_id,
            "show_id": pass_item.show_id,
            "has_guest": claim_data.has_guest,
            "guest_fallback": claim_data.guest_fallback,
        },
    )

    return PassResponse.model_validate(pass_item)


@router.delete("/passes/{pass_id}/claim", response_model=PassResponse)
def release_claim(
    pass_id: int,
    user_info: tuple = Depends(require_promotions_or_staff),
    real_email: str = Depends(require_authentication),
    db: Session = Depends(get_db),
):
    """
    Release a claimed staff or tabler pass.

    Requires staff member or promotions staff authentication. Staff members
    may only release their own claim; promotions staff may release any claim,
    and site admins (checked against the real signed-in user) may release
    anyone's tabler pass. Show must not be closed. When a tabler releases
    their own tabler pass, the Publicity department heads are emailed.

    Args:
        pass_id: Pass ID
        user_info: Tuple of (role, user) from authentication
        real_email: The signed-in user's email, ignoring impersonation
        db: Database session

    Returns:
        Updated pass
    """
    role, user = user_info
    actor = user
    # Snapshot the claimant before releasing
    pre_pass = db.query(Pass).filter(Pass.id == pass_id).first()
    prior_staff_id = pre_pass.staff_id if pre_pass else None

    # Staff may only release their own claim; promotions staff may release
    # any claim on someone's behalf, and site admins anyone's tabler pass.
    if role == "staff" and pre_pass and pre_pass.staff_id != user.id:
        real_staff = db.query(Staff).filter(Staff.email == real_email).first()
        if pre_pass.pass_type != "tabler" or not is_site_admin(db, real_staff):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only release your own staff pass",
            )
        role, actor = "site_admin", real_staff

    prior_staff = pre_pass.staff if pre_pass else None
    pass_item = PassService.release_claim(db, pass_id, actor_email=actor.email)

    audit_service.log_event(
        db,
        event_type="pass_released",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor.email,
        actor_role=role,
        entity_type="pass",
        entity_id=pass_item.id,
        details={
            "released_staff_id": prior_staff_id,
            "released_staff_email": prior_staff.email if prior_staff else None,
            "show_id": pass_item.show_id,
            "pass_type": pass_item.pass_type,
        },
    )
    # The Publicity heads hear when a tabler releases their own pass, and a
    # tabler hears about it when someone else releases it.
    if (
        pass_item.pass_type == "tabler"
        and prior_staff is not None
        and prior_staff.id == user.id
    ):
        tabler_service.email_publicity_heads(db, prior_staff, pass_item.show, claimed=False)
    if (
        pass_item.pass_type == "tabler"
        and prior_staff is not None
        and prior_staff.id != user.id
    ):
        tabler_service.email_released_by_other(
            db,
            prior_staff,
            pass_item.show,
            by=(
                "KALX Promotions"
                if role == "promotions"
                else actor.name or "A KALX site admin"
            ),
        )

    return PassResponse.model_validate(pass_item)


def _get_show_or_404(db: Session, show_id: int) -> Show:
    show = db.query(Show).filter(Show.id == show_id).first()
    if not show or show.status == "deleted":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Show {show_id} not found"
        )
    return show


def _tabler_claim_refusal(show: Show, user: Staff) -> str:
    """Why *user* can't claim one of the show's tabler passes."""
    from app.common.pacific_time import format_pacific_datetime

    if not tabler_service.student_allowed(show, user):
        return tabler_service.STUDENTS_ONLY

    opens = tabler_service.open_to_all_at(show)
    if opens is not None and not tabler_service.is_open_to_all(show):
        return (
            "Only Publicity members can claim tabler passes until"
            f" {format_pacific_datetime(opens)}, when they open to all Staffers"
        )
    if opens is not None:
        return "Only Staffers can claim tabler passes"
    return "Only Publicity members can claim tabler passes"


@router.post("/shows/{show_id}/tabler-passes/claim", response_model=PassResponse)
def claim_tabler_pass(
    show_id: int,
    user_info: tuple = Depends(require_promotions_or_staff),
    db: Session = Depends(get_db),
):
    """
    Claim one of a co-announce show's tabler passes for the KALX Co-Announce Table.

    Current staff (Recruit or Staffer) in the Publicity department can at any time,
    and other Staffers once the tabler passes are open to all
    (``Show.tabler_open_days`` before the planned close). First come, first
    served, even on lottery shows, and never with a +1 guest. The Publicity
    department heads are emailed.
    """
    role, user = user_info
    show = _get_show_or_404(db, show_id)
    if not tabler_service.can_claim(show, user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=_tabler_claim_refusal(show, user),
        )
    pass_item = tabler_service.claim(db, show, user, by_self=True)
    audit_service.log_event(
        db,
        event_type="pass_claimed",
        area=PASS_GIVEAWAY_AREA,
        actor_email=user.email,
        actor_role=role,
        entity_type="pass",
        entity_id=pass_item.id,
        details={"staff_id": user.id, "show_id": show.id, "pass_type": "tabler"},
    )
    tabler_service.email_publicity_heads(db, user, show, claimed=True)
    return PassResponse.model_validate(pass_item)


@router.post("/shows/{show_id}/tabler-passes/assign", response_model=PassResponse)
def assign_tabler_pass(
    show_id: int,
    data: TablerAssignData,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """
    Give any current staff member (Recruit or Staffer) one of a show's tabler passes.

    Promotions staff only. The staff member is emailed.
    """
    show = _get_show_or_404(db, show_id)
    staff = db.query(Staff).filter(Staff.id == data.staff_id).first()
    if not staff:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Staff member {data.staff_id} not found",
        )
    pass_item = tabler_service.claim(db, show, staff, by_self=staff.id == promotions.id)
    audit_service.log_event(
        db,
        event_type="tabler_pass_assigned_by_promotions",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="pass",
        entity_id=pass_item.id,
        details={"staff_id": staff.id, "show_id": show.id, "pass_type": "tabler"},
    )
    if staff.id != promotions.id:
        tabler_service.email_assigned(db, staff, show)
    response = PassResponse.model_validate(pass_item)
    response.staff_age_check = age_check.check(show, staff)
    return response


def _require_own_pass(pass_item: Pass, user, message: str) -> None:
    if pass_item.staff_email is None or pass_item.staff_email.lower() != user.email.lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)


@router.post("/passes/{pass_id}/guest", response_model=PassResponse)
def add_guest(
    pass_id: int,
    guest_data: GuestAddData,
    user_info: tuple = Depends(require_staff_pass_claimant),
    db: Session = Depends(get_db),
):
    """Add a +1 guest to your own staff pass, seated or waiting on the alternate list."""
    role, user = user_info
    pass_item = PassService.get_guest_host_pass(db, pass_id)
    _require_own_pass(pass_item, user, "You can only add a guest to your own staff pass")
    pass_item = PassService.add_guest(
        db, pass_item, guest_data.guest_name, guest_data.guest_fallback
    )
    audit_service.log_event(
        db,
        event_type="guest_added",
        area=PASS_GIVEAWAY_AREA,
        actor_email=user.email,
        actor_role=role,
        entity_type="pass",
        entity_id=pass_item.id,
        details={
            "show_id": pass_item.show_id,
            "guest_name": pass_item.guest_name,
            "guest_fallback": pass_item.guest_fallback,
            "guest_waiting": pass_item.guest_waiting,
        },
    )
    return PassResponse.model_validate(pass_item)


@router.patch("/passes/{pass_id}/guest", response_model=PassResponse)
def update_guest_name(
    pass_id: int,
    guest_data: GuestNameData,
    user_info: tuple = Depends(require_promotions_or_staff),
    db: Session = Depends(get_db),
):
    """Correct the name of the +1 guest on your own staff pass."""
    role, user = user_info
    pass_item = PassService.get_guest_host_pass(db, pass_id)
    _require_own_pass(
        pass_item, user, "You can only change the guest on your own staff pass"
    )
    previous_name = pass_item.guest_name
    pass_item = PassService.update_guest_name(db, pass_item, guest_data.guest_name)
    audit_service.log_event(
        db,
        event_type="guest_name_changed",
        area=PASS_GIVEAWAY_AREA,
        actor_email=user.email,
        actor_role=role,
        entity_type="pass",
        entity_id=pass_item.id,
        details={
            "show_id": pass_item.show_id,
            "previous_name": previous_name,
            "guest_name": pass_item.guest_name,
        },
    )
    return PassResponse.model_validate(pass_item)


@router.delete("/passes/{pass_id}/guest", response_model=PassResponse)
def remove_guest(
    pass_id: int,
    user_info: tuple = Depends(require_promotions_or_staff),
    db: Session = Depends(get_db),
):
    """
    Remove the +1 guest from a staff pass, whether seated or waiting.

    Staff members may only remove their own guest; promotions staff may remove any.
    The host is emailed when someone else removes their guest.
    """
    role, user = user_info
    pass_item = PassService.get_guest_host_pass(db, pass_id)
    if role == "staff":
        _require_own_pass(pass_item, user, "You can only remove your own guest")
    guest_name = pass_item.guest_name
    was_waiting = pass_item.guest_waiting
    someone_else = (pass_item.staff_email or "").lower() != user.email.lower()
    pass_item = PassService.remove_guest(db, pass_item, actor_email=user.email)
    if someone_else:
        AlternateService.email_guest_removed(db, pass_item, guest_name, user)
    audit_service.log_event(
        db,
        event_type="guest_removed",
        area=PASS_GIVEAWAY_AREA,
        actor_email=user.email,
        actor_role=role,
        entity_type="pass",
        entity_id=pass_item.id,
        details={
            "show_id": pass_item.show_id,
            "staff_id": pass_item.staff_id,
            "guest_name": guest_name,
            "was_waiting": was_waiting,
        },
    )
    return PassResponse.model_validate(pass_item)


@router.get("/passes/staff/my-giveaways", response_model=list[PassResponse])
def get_staff_my_giveaways(
    user_info: tuple = Depends(require_promotions_or_staff),
    db: Session = Depends(get_db),
):
    """
    The signed-in staff member's on-air giveaway history and pre-assigned
    passes, across every persona of theirs and every Specialty Music Show and
    Talk & Info Show they belong to (decision 27). Empty for someone with
    neither.
    """
    _, staff = user_info
    passes = PassService.get_identities_history(
        db, staff_persona_ids(staff), member_show_ids(db, staff)
    )
    return [PassResponse.model_validate(p) for p in passes]


@router.get("/passes/staff/my-claims", response_model=list[PassResponse])
def get_staff_my_claims(
    user_info: tuple = Depends(require_promotions_or_staff),
    db: Session = Depends(get_db),
):
    """
    Get the current staff member's currently claimed staff passes, across all shows.

    Available to any staff member or promotions staff (not limited to Sublist DJs).

    Returns:
        List of staff passes claimed by the authenticated staff member
    """
    _, staff = user_info
    passes = PassService.get_staff_claims(db, staff.id)
    return [PassResponse.model_validate(p) for p in passes]


@router.get("/passes/my-giveaways", response_model=list[PassResponse])
def get_my_giveaways(
    dj_access: bool = Depends(check_dj_access),
    identity: OnAirIdentity | None = Depends(dj_identity),
    db: Session = Depends(get_db),
):
    """
    The on-air identity's giveaways and pre-assigned passes (decisions 19 and
    27): the next identity's after an early switch, and none when no one is
    on air.

    Requires DJ access (DJ studio IP or promotions staff authentication).

    Args:
        dj_access: DJ access validation
        identity: Who is on air

    Returns:
        The passes
    """
    passes = PassService.get_identity_history(db, identity)
    return [PassResponse.model_validate(pass_item) for pass_item in passes]


@router.get("/passes/search-by-phone", response_model=list[PassResponse])
@keeps_winner_contact
def search_passes_by_phone(
    phone: str,
    station_office_access: bool = Depends(check_station_office_access),
    _rate_limit: None = Depends(_phone_search_rate_limit),
    db: Session = Depends(get_db),
):
    """
    Search for on-air winners by phone number.

    Returns all pass pairs won by callers with that phone number.
    Requires station office network access or promotions staff authentication.

    Args:
        phone: Phone number to search for
        dj_access: DJ access validation

    Returns:
        List of passes where the given phone number won
    """
    winners = (
        db.query(OnAirWinner)
        .filter(OnAirWinner.recipient_phone == normalize_phone(phone))
        .all()
    )
    if not winners:
        return []
    pass_ids = [w.pass_id for w in winners]
    passes = db.query(Pass).filter(Pass.id.in_(pass_ids)).all()
    return [PassResponse.model_validate(p) for p in passes]


@router.post("/passes/{pass_id}/release-winner", response_model=PassResponse)
@keeps_winner_contact
def release_winner(
    pass_id: int,
    release_data: WinnerReleaseData,
    x_forwarded_user: str | None = Header(None, alias="X-Forwarded-User"),
    station_office_access: bool = Depends(check_station_office_access),
    db: Session = Depends(get_db),
):
    """
    Release a pass winner, making the passes available for re-giveaway.

    Requires station office network access or promotions staff authentication.
    The show must not be closed. Notifies venue owners via email.

    When the caller is not authenticated via Google, releasing_name and
    releasing_email must be provided in the request body.

    Args:
        pass_id: Pass ID
        release_data: Release data with reason and optional identity fields
        x_forwarded_user: Authenticated user email (set by Apache mod_auth_openidc)
        dj_access: DJ access validation

    Returns:
        Updated pass (now available)
    """
    pass_item = db.query(Pass).filter(Pass.id == pass_id).first()
    if not pass_item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pass not found")
    if pass_item.pass_type != "pair":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pair passes can have winners released",
        )
    if pass_item.status != "given_away" or not pass_item.on_air_winner:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pass does not have a winner assigned",
        )

    show = db.query(Show).filter(Show.id == pass_item.show_id).first()
    if show and show.status == "closed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot release winner for a closed show",
        )

    if x_forwarded_user:
        staff_record = db.query(Staff).filter(Staff.email == x_forwarded_user).first()
        actor_name = staff_record.name if staff_record else x_forwarded_user
        actor_email = x_forwarded_user
    else:
        if not release_data.releasing_name or not release_data.releasing_email:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    "releasing_name and releasing_email are required when not authenticated"
                    " via Google"
                ),
            )
        actor_name = release_data.releasing_name
        actor_email = release_data.releasing_email

    winner = pass_item.on_air_winner
    winner_name = winner.recipient_name
    winner_phone = winner.recipient_phone

    PassService.release_on_air_winner(
        db, pass_item, release_data.reason, actor_name, actor_email, show
    )

    _notify_venue_owners_of_winner_release(
        db, show, winner_name, winner_phone, actor_name, actor_email, release_data.reason
    )

    db.refresh(pass_item)
    return PassResponse.model_validate(pass_item)


@router.get("/passes/preassign/identities", response_model=list[Identity])
def list_preassign_identities(
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """
    What promotions can pre-assign a pass pair to: the personas of current
    staff (leaving out inactive ones), then the current Specialty Music Shows
    and Talk & Info Shows.
    """
    return promotions_identities(db)


@router.get("/passes/preassign/my-identities", response_model=list[MyIdentity])
async def list_my_preassign_identities(
    with_schedule: bool = Query(True),
    staff: Staff = Depends(get_staff_member),
    db: Session = Depends(get_db),
):
    """
    What the signed-in staff member can reserve on-air pass pairs for (or enter
    the DJ lottery as): their own personas when they're a Sublist DJ, and the
    shows they're a member of, each with the days it's on the schedule.

    The schedule can need a slow request to Spinitron, so pass
    `with_schedule=false` when only the identities matter. They're returned
    without it (`schedule_known` false) when Spinitron is down too.
    """
    found = []
    for identity in my_identities(db, staff):
        schedule = None
        if with_schedule:
            try:
                schedule = await SpinitronUpcomingScheduleService.get_identity_schedule(
                    db, identity.persona_id, identity.specialty_show_id
                )
            except RuntimeError as e:
                # Only the first line: the rest can be a whole HTML error page
                reason = (str(e).splitlines() or [""])[0]
                logger.error("No on-air schedule for reservations: %s", reason)
                # Don't wait for Spinitron again for each of the others
                with_schedule = False
        found.append(
            MyIdentity(
                **identity.model_dump(), **(schedule or {}), schedule_known=bool(schedule)
            )
        )
    return found


@router.get("/passes/preassign/schedule", response_model=IdentitySchedule)
async def get_preassign_schedule(
    persona_id: int | None = Query(None),
    specialty_show_id: int | None = Query(None),
    role_and_staff: tuple = Depends(require_promotions_or_staff),
    db: Session = Depends(get_db),
):
    """
    The upcoming dates (next ~8 weeks) a persona or a show is on the schedule,
    and for a persona the dates it hosts a Talk & Info Show instead. Used to
    narrow the date picker, and to warn about a date it isn't on air, when
    pre-assigning a pass pair.
    """
    if (persona_id is None) == (specialty_show_id is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Give a persona_id or a specialty_show_id",
        )
    return await SpinitronUpcomingScheduleService.get_identity_schedule(
        db, persona_id, specialty_show_id
    )


@router.get("/passes/preassign/leave", response_model=DjLeave | None)
def get_preassign_leave(
    persona_id: int = Query(...),
    role_and_staff: tuple = Depends(require_promotions_or_staff),
    db: Session = Depends(get_db),
):
    """
    Return the current or upcoming leave of absence of the staff member who
    holds *persona_id*, if any.

    Used alongside `/passes/preassign/schedule` to warn when a pass pair is
    pre-assigned to a persona for a date during its holder's leave. Null for
    a persona no current staff member holds, or one with no leave on record.
    """
    staff = PassService.find_dj_leave(db, persona_id)
    if staff is None:
        return None
    return DjLeave(loa_start=staff.loa_start, loa_end=staff.loa_end)


@router.get("/passes/preassign/suggest-by-date", response_model=list[DjSuggestion])
async def suggest_preassign_by_date(
    date: date_type = Query(...),
    role_and_staff: tuple = Depends(require_promotions_or_staff),
    db: Session = Depends(get_db),
):
    """
    Suggest the staff personas and specialty shows on the schedule on *date*,
    for the "Suggest DJs by date" pre-assignment flow.

    Backed by the same cached Spinitron schedule as `/passes/preassign/schedule`,
    read in the opposite direction (date -> identities instead of identity ->
    dates). Personas no current staff member holds are left out, since passes
    can't be pre-assigned to them.
    """
    scheduled = await SpinitronUpcomingScheduleService.get_identities_for_date(
        db, date.isoformat()
    )
    offered = {(i.persona_id, i.specialty_show_id): i for i in promotions_identities(db)}
    # A persona hidden as inactive is still offered when it's on the schedule
    scheduled_personas = {s["persona_id"] for s in scheduled if s["persona_id"]}
    for identity in staff_persona_identities(db, scheduled_personas):
        offered.setdefault((identity.persona_id, None), identity)
    suggestions = []
    for entry in scheduled:
        identity = offered.get((entry["persona_id"], entry["specialty_show_id"]))
        if identity is None:
            continue
        suggestions.append(
            DjSuggestion(
                name=identity.name,
                persona_id=identity.persona_id,
                specialty_show_id=identity.specialty_show_id,
                is_specialty=identity.specialty_show_id is not None,
                specialty_category=(
                    identity.kind if identity.specialty_show_id is not None else None
                ),
            )
        )
    return sorted(suggestions, key=lambda s: s.name.lower())


@router.get("/passes/preassign/suggest-by-genre", response_model=list[DjSuggestion])
def suggest_preassign_by_genre(
    show_id: int = Query(...),
    role_and_staff: tuple = Depends(require_promotions_or_staff),
    db: Session = Depends(get_db),
):
    """
    Suggest active Sublist DJs' personas (and their specialty shows) whose genre
    preferences overlap *show_id*'s genres, for the "Suggest DJs by genre"
    pre-assignment flow.
    """
    show = db.query(Show).filter(Show.id == show_id).first()
    if not show:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Show not found")
    return PassService.suggest_djs_by_genre(db, show)


@router.post("/passes/{pass_id}/preassign", response_model=PassResponse)
def set_preassignment(
    pass_id: int,
    preassignment_data: PreassignmentData,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """
    Pre-assign a pass pair to a persona linked to a current staff member, or
    to a current Specialty Music Show or Talk & Info Show.

    Requires promotions staff authentication.

    Args:
        pass_id: Pass ID
        preassignment_data: The persona or show, and the date
        promotions: Authenticated promotions staff member

    Returns:
        Updated pass_item
    """
    show_id = preassignment_data.specialty_show_id
    if show_id is not None:
        specialty_show = current_show(db, show_id)
        name = specialty_show.name
    else:
        name = staff_persona_name(db, preassignment_data.persona_id)
    pass_item = PassService.set_preassignment(
        db,
        pass_id,
        preassignment_data.assignment_date,
        preassigned_by_staff_id=promotions.id,
        preassigned_specialty_show_id=show_id,
        preassigned_persona_id=preassignment_data.persona_id,
    )

    audit_service.log_event(
        db,
        event_type="pass_preassigned",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="pass",
        entity_id=pass_item.id,
        details={
            "dj": name,
            "persona_id": preassignment_data.persona_id,
            "specialty_show_id": show_id,
            "assignment_date": str(preassignment_data.assignment_date),
            "show_id": pass_item.show_id,
            "preassigned_by_staff_id": promotions.id,
        },
    )

    return PassResponse.model_validate(pass_item)


@router.post("/passes/{pass_id}/preassign/self", response_model=PassResponse)
def set_self_preassignment(
    pass_id: int,
    data: SelfPreassignmentData,
    staff: Staff = Depends(get_staff_member),
    db: Session = Depends(get_db),
):
    """
    Pre-assign a pass pair to one of the signed-in staff member's own personas,
    or to a Specialty Music Show or Talk & Info Show they are a member of.

    Reserving for your own persona or a music show needs Sublist DJ status;
    reserving for a talk show needs only current staff status. Without a
    persona or show, it's your first persona.

    Args:
        pass_id: Pass ID
        data: The date, and optionally a persona or show
        staff: Signed-in staff member

    Returns:
        Updated pass_item
    """
    reservation = resolve_reservation(db, staff, data.persona_id, data.specialty_show_id)
    specialty_show = reservation.show

    # Block direct reservations while lottery is active; check prohibition window
    target_pass = db.query(Pass).filter(Pass.id == pass_id).first()
    if target_pass:
        show = db.query(Show).filter(Show.id == target_pass.show_id).first()
        if show:
            from app.pass_giveaway.services.lottery_service import LotteryService
            from datetime import date as date_type

            if LotteryService.is_lottery_active(show):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "This show has an active lottery window. Use the lottery entry"
                        " endpoint instead of reserving a pass directly."
                    ),
                )

            if (
                show.dj_preassign_prohibition_days is not None
                and show.planned_close_date is not None
            ):
                assignment = data.assignment_date
                if isinstance(assignment, str):
                    assignment = date_type.fromisoformat(assignment)
                close = show.planned_close_date
                if hasattr(close, "date"):
                    close = close.date()
                days_before_close = (close - assignment).days
                if days_before_close < show.dj_preassign_prohibition_days:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            "Reservations are not allowed within"
                            f" {show.dj_preassign_prohibition_days} day(s) of the planned"
                            f" close date ({show.planned_close_date}). Your selected date"
                            f" ({assignment}) is only {max(days_before_close, 0)} day(s)"
                            " before the close date."
                        ),
                    )

    pass_item = PassService.set_preassignment(
        db,
        pass_id,
        data.assignment_date,
        preassigned_by_staff_id=staff.id,
        preassigned_specialty_show_id=specialty_show.id if specialty_show else None,
        preassigned_persona_id=None if specialty_show else reservation.persona_id,
    )

    audit_details: dict = {
        "dj": reservation.persona_name or reservation.name,
        "persona_id": reservation.persona_id,
        "assignment_date": str(data.assignment_date),
        "show_id": pass_item.show_id,
        "preassigned_by_staff_id": staff.id,
    }
    if specialty_show:
        audit_details["specialty_show_id"] = specialty_show.id
        audit_details["specialty_show_name"] = specialty_show.name

    audit_service.log_event(
        db,
        event_type="pass_preassigned",
        area=PASS_GIVEAWAY_AREA,
        actor_email=staff.email,
        actor_role="staff",
        entity_type="pass",
        entity_id=pass_item.id,
        details=audit_details,
    )

    return PassResponse.model_validate(pass_item)


@router.post("/shows/{show_id}/clothespin", response_model=PassResponse)
def clothespin_pass(
    show_id: int,
    dj_access: bool = Depends(check_dj_giveaway_access),
    identity: OnAirIdentity | None = Depends(dj_identity),
    db: Session = Depends(get_db),
):
    """
    Reserve one unclaimed pass pair of a show for who is on air, for today
    ("Clothespin").

    A shortcut from the DJ shows page for reserving a pair on the staff show
    page. Requires DJ studio network access (or, in staging, Sublist DJ staff),
    like recording a giveaway. Who it's for comes from the Spinitron schedule:
    the on-air show, or the on-air persona of a current staff member.

    Args:
        show_id: Show ID
        dj_access: DJ studio access validation
        identity: Who is on air

    Returns:
        The reserved pass pair
    """
    pass_item = PassService.clothespin(db, show_id, identity)

    audit_details: dict = {
        "dj": pass_item.preassigned_to,
        "assignment_date": str(pass_item.preassigned_date),
        "show_id": pass_item.show_id,
        "source": "clothespin",
    }
    if pass_item.preassigned_specialty_show_id:
        audit_details["specialty_show_id"] = pass_item.preassigned_specialty_show_id

    audit_service.log_event(
        db,
        event_type="pass_preassigned",
        area=PASS_GIVEAWAY_AREA,
        actor_role="dj",
        entity_type="pass",
        entity_id=pass_item.id,
        details=audit_details,
    )

    return PassResponse.model_validate(pass_item)


@router.get("/venues/{venue_id}/check-winner")
def check_winner_eligibility(
    venue_id: int,
    phone: str,
    show_id: int,
    exclude_pass_id: int | None = None,
    source: Literal["form", "caller_id"] = "form",
    dj_access: bool = Depends(check_dj_access),
    x_forwarded_user: str | None = Header(None, alias="X-Forwarded-User"),
    x_forwarded_for: str | None = Header(None, alias="X-Forwarded-For"),
    x_dj_network: str | None = Header(None, alias="X-DJ-Network"),
    x_station_office_network: str | None = Header(None, alias="X-Station-Office-Network"),
    db: Session = Depends(get_db),
):
    """
    Check if a phone number is eligible to win passes at this venue.

    A warning is logged with the request's network and signed-in user, so
    KALX Staff Analytics can tell DJ studio warnings from others.

    Returns eligibility status and, if ineligible, details about when and where
    the person last won at this venue or a venue sharing its win frequency
    limit. ``exclude_pass_id`` ignores that pass's own winner, for checking a
    corrected phone number.

    ``source="caller_id"`` checks a caller ringing the studio (the giveaway
    page's recent calls), before anyone has entered the number. It isn't
    logged, since KALX Staff Analytics counts each logged warning as a winner
    the form warned about.
    """
    venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if not venue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venue not found")

    current_show = db.query(Show).filter(Show.id == show_id).first()
    if not current_show:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Show not found")

    conflict = PassService.find_win_frequency_conflict(
        db, current_show, phone, exclude_pass_id=exclude_pass_id
    )
    if not conflict:
        return {"eligible": True, "reason": None}

    ineligible = {
        "eligible": False,
        "last_win_show": conflict["last_win_show"],
        "last_win_date": conflict["last_win_date"],
        "last_win_venue": conflict["last_win_venue"],
        "last_winner_name": conflict["last_winner_name"],
        "days_since": conflict["days_since_last_win"],
        "required_days": conflict["required_days"],
        # Never the other number itself: guests can reach this page
        "linked_number": conflict["linked_number"],
    }
    if source == "caller_id":
        return ineligible

    audit_service.log_event(
        db,
        event_type="winner_frequency_warning",
        area=PASS_GIVEAWAY_AREA,
        actor_email=x_forwarded_user,
        actor_role="dj",
        entity_type="venue",
        entity_id=venue_id,
        details={
            "recipient_phone": phone,
            "show_id": show_id,
            "days_since_last_win": conflict["days_since_last_win"],
            "required_days": conflict["required_days"],
            "last_win_show": conflict["last_win_show"],
            "last_win_date": conflict["last_win_date"],
            "last_win_venue_id": conflict["last_win_venue_id"],
            "last_win_venue": conflict["last_win_venue"],
            "matched_phone": conflict["matched_phone"],
            "linked_number": conflict["linked_number"],
            "network": tracking_service.request_network(
                x_dj_network, x_station_office_network, x_forwarded_for
            ),
        },
    )
    return ineligible


@router.delete("/passes/{pass_id}/preassign", response_model=PassResponse)
def remove_preassignment(
    pass_id: int,
    x_forwarded_user: str | None = Header(None, alias="X-Forwarded-User"),
    x_forwarded_for: str | None = Header(None, alias="X-Forwarded-For"),
    identity: OnAirIdentity | None = Depends(dj_identity),
    db: Session = Depends(get_db),
):
    """
    Remove pre-assignment from a pass pair.

    Access rules:
    - Promotions staff: may remove any pre-assignment.
    - Staffers: may remove only a pre-assignment to one of their personas,
      or to a show they're a member of.
    - DJ studio network (IP-based, no email auth): may remove only a
      pre-assignment to who is on air (its persona, or its show).

    In staging, resolves any active impersonation session first, so a
    promotions staff member impersonating a staff/DJ account is subject to
    that account's access rules (and any resulting audit entry attributes the
    removal to the impersonated identity) rather than their own.

    Args:
        pass_id: Pass ID
        x_forwarded_user: Authenticated user email (set by Apache mod_auth_openidc)
        x_forwarded_for: Client IP (set by proxy)
        identity: Who is on air, for the DJ studio network

    Returns:
        Updated pass_item
    """
    pass_pre = db.query(Pass).filter(Pass.id == pass_id).first()
    if not pass_pre:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pass not found")

    prior_dj = pass_pre.preassigned_to
    prior_date = pass_pre.preassigned_date
    actor_email: str | None = None
    actor_role: str = "dj"

    # Authenticated user path (email-based auth)
    if x_forwarded_user:
        effective_email = resolve_effective_email(x_forwarded_user, db)
        staff_record = db.query(Staff).filter(Staff.email == effective_email).first()
        if not is_current_staff(staff_record):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only promotions staff or staff members can perform this action",
            )

        if _is_promotions_staff(staff_record):
            actor_email = effective_email
            actor_role = "promotions"
        else:
            # Regular staff: the pass must be reserved for one of their
            # personas, or for a show they're a member of
            allowed = (
                pass_pre.preassigned_persona_id is not None
                and pass_pre.preassigned_persona_id in staff_persona_ids(staff_record)
            )
            if not allowed and pass_pre.preassigned_specialty_show_id:
                reserved_show = (
                    db.query(SpecialtyShow)
                    .filter(SpecialtyShow.id == pass_pre.preassigned_specialty_show_id)
                    .first()
                )
                allowed = reserved_show is not None and is_show_member(
                    db, reserved_show, staff_record
                )

            if not allowed:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only unassign your own pre-assigned passes",
                )
            actor_email = effective_email
            actor_role = "staff"

    # DJ studio network path (IP-based, no email auth)
    elif x_forwarded_for:
        client_ip = x_forwarded_for.split(",")[0].strip()
        if is_ip_in_network(client_ip, settings.dj_studio_network):
            if not _preassigned_to(pass_pre, identity):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only unassign your own pre-assigned passes",
                )
            actor_role = "dj"
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    pass_item = PassService.remove_preassignment(db, pass_pre.id)

    audit_service.log_event(
        db,
        event_type="pass_preassignment_removed",
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor_email,
        actor_role=actor_role,
        entity_type="pass",
        entity_id=pass_item.id,
        details={
            "prior_dj": prior_dj,
            "prior_date": str(prior_date) if prior_date else None,
            "show_id": pass_item.show_id,
            **(_dj_details(identity) if actor_role == "dj" else {}),
        },
    )

    return PassResponse.model_validate(pass_item)
