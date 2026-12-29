"""Show API endpoints."""

import logging
from datetime import date, time
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload
from pydantic import BaseModel, Field

from app.common.routers.users import determine_user_role
from app.common.areas import PASS_GIVEAWAY_AREA
from app.database import get_db
from app.pass_giveaway.schemas.show import (
    DescriptionAnalysisRequest,
    DescriptionAnalysisResponse,
    ShowBandCreate,
    ShowBandResponse,
    ShowCreate,
    ShowResponse,
    ShowSplitCreate,
    ShowSummary,
    ShowUpdate,
    ShowAttemptResponse,
    check_pass_counts,
)
from app.pass_giveaway.services.language_analysis_service import analyze_description
from app.pass_giveaway.services.show_service import ShowService
from app.pass_giveaway.services.on_air_identity import (
    OnAirIdentity,
    credit,
    dj_identity,
    identity_label,
)
from app.pass_giveaway.services.tracking import (
    DjTracking,
    dj_tracking,
    record_visit_outcome,
)
from app.pass_giveaway.services.pass_service import PassService
from app.pass_giveaway.services import artist_info_service
from app.pass_giveaway.services import tabler_service
from app.pass_giveaway.services import age_check
from app.pass_giveaway.services import entered_winners_service
from app.common.services.leave_service import today_pt
from app.pass_giveaway.services.lottery_service import LotteryService
from app.pass_giveaway.services.feature_bin_service import (
    FeatureBinService,
    FeatureBinIndex,
)
from app.pass_giveaway.services.kalx_live_service import KalxLiveService, KalxLiveIndex
from app.auth import (
    STAFFER,
    current_staff_filter,
    get_site_or_promotions_admin,
    get_user_role_or_dj,
    get_current_user_email,
    get_promotions_staff,
    check_dj_giveaway_access,
    _get_promotions_staff_by_email,
    get_staff_member,
    is_student,
)
from app.models.staff import Staff
from app.models.show import Show
from app.models.show_band import ShowBand
from app.models.venue_owner import VenueOwner
from app.models.promoter_owner import PromoterOwner
from app.config import settings
from app.common.services import audit_service
from app.scheduler import (
    schedule_auto_close_job,
    unschedule_auto_close_job,
    schedule_lottery_job,
    unschedule_lottery_job,
)
from app.pass_giveaway.services.close_digest import CloseDigest
from app.pass_giveaway.guest_redaction import GuestRedactingRoute

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/shows", tags=["shows"], route_class=GuestRedactingRoute)


class AttemptRequest(BaseModel):
    # Who was on air comes from the Spinitron schedule (`dj_identity`)
    # The giveaway page visit, for KALX Staff Analytics
    visit_id: str | None = Field(None, max_length=64)


def _passes_with_pending_guests(db, show) -> list:
    """Claimed staff passes whose +1 guest isn't confirmed until the show closes."""
    from app.models.pass_model import Pass

    return (
        db.query(Pass)
        .filter(
            Pass.show_id == show.id,
            Pass.pass_type == "staff",
            Pass.status == "claimed",
            Pass.has_guest.is_(True),
        )
        .all()
    )


def _add_close_outcomes(db, show, digest: CloseDigest) -> dict[str, int]:
    """
    Add the email saying who is on the guest list to each +1 host and alternate.

    :returns: How many of each kind of person there were, for the audit log.
    """
    from app.pass_giveaway.services.alternate_service import AlternateService

    guest_passes = _passes_with_pending_guests(db, show)
    for pass_item in guest_passes:
        guest_label = (
            f" and {pass_item.guest_name}" if pass_item.guest_name else " and your guest"
        )
        digest.add_outcome(
            pass_item.staff,
            f"Your guest is confirmed: {show.event_name}",
            [
                (
                    f'Good news! Your staff pass for "{show.event_name}" at'
                    f" {show.venue.name} on {show.show_date} has been confirmed."
                ),
                "",
                f"You{guest_label} are both on the guest list.",
                "",
                (
                    "The show has now been closed — please check with the venue for"
                    " entry details."
                ),
            ],
        )

    waiting_hosts = AlternateService.waiting_guests(db, show.id)
    for host in waiting_hosts:
        digest.add_outcome(
            host.staff,
            f"Your guest didn't get a pass: {show.event_name}",
            [
                f"The guest list for {AlternateService._show_desc(show)} has been closed.",
                "",
                (
                    f"You're on the guest list, but {host.guest_name or 'your guest'}"
                    " didn't get a pass, so they aren't."
                ),
                "",
                "Please check with the venue for entry details.",
            ],
        )

    alternates = AlternateService.add_expired_outcomes(db, show, digest)
    return {
        "guest_hosts": len(guest_passes),
        "waiting_guest_hosts": len(waiting_hosts),
        "alternates": alternates,
    }


def _add_close_reminders(db, show, digest: CloseDigest, held: bool) -> None:
    """
    Remind staff pass winners that they're on the guest list.

    Only for winners this close has nothing else to tell. Anyone the close told about
    a lottery draw, a promotion or their guest already hears from it, and a +1 host
    whose outcome is held hears when a rep sends the held emails.

    :param held: The close's outcome emails are held for a rep to send.
    """
    from app.models.pass_model import Pass
    from app.pass_giveaway.services.alternate_service import AlternateService

    winners = (
        db.query(Pass)
        .filter(
            Pass.show_id == show.id,
            Pass.pass_type == "staff",
            Pass.status == "claimed",
            Pass.guest_of_pass_id.is_(None),
            Pass.staff_id.isnot(None),
        )
        .all()
    )
    lines = [
        (
            "This is a reminder that the guest list for"
            f" {AlternateService._show_desc(show)} has been closed, and you're on it."
        ),
    ]
    if show.show_time and not show.show_start_date:
        start = show.show_time.strftime("%I:%M%p").lstrip("0").lower()
        lines += ["", f"The show starts at {start}."]
    if show.staff_instructions:
        lines += ["", "Instructions from KALX Promotions:", show.staff_instructions]
    lines += [
        "",
        "Please check with the venue for entry details.",
        "",
        AlternateService._show_url(show),
    ]
    for pass_item in winners:
        if digest.has_message(pass_item.staff):
            continue
        if held and (pass_item.has_guest or pass_item.guest_waiting):
            continue
        digest.add_outcome(
            pass_item.staff,
            f"Reminder: you're on the guest list for {show.event_name}",
            lines,
        )


def run_close_side_effects(db, show, digest: CloseDigest | None = None) -> None:
    """
    What follows closing a show, whether manual or automatic.

    Tells +1 hosts whether their guest is on the guest list, and tells anyone still on
    the alternate list that they did not get a pass. When the show's promoter or venue
    holds those emails, and there's anyone to send them to, they wait for the
    send-close-notifications endpoint instead. Every other staff pass winner gets a
    reminder that they're on the guest list, which is never held.

    :param digest: What the close itself had to tell people, from ``close_show``.
    """
    from app.pass_giveaway.services.alternate_service import AlternateService

    digest = digest or CloseDigest()
    hold = show.promoted_by.hold_close_notifications and bool(
        _passes_with_pending_guests(db, show)
        or AlternateService.waiting_entries(db, show.id)
        or AlternateService.waiting_guests(db, show.id)
    )
    if hold:
        show.close_notifications_held = True
        db.commit()
    AlternateService.expire_on_close(db, show)
    if not hold:
        _add_close_outcomes(db, show, digest)
    _add_close_reminders(db, show, digest, held=hold)
    digest.send(db)


def _notify_claimers_of_cancellation(db, show) -> None:
    """Tell staff who hold a pass for a deleted show that it has been cancelled."""
    from app.models.pass_model import STAFF_CLAIM_PASS_TYPES, Pass
    from app.pass_giveaway.services.alternate_service import AlternateService

    claims = (
        db.query(Pass)
        .filter(
            Pass.show_id == show.id,
            Pass.pass_type.in_(STAFF_CLAIM_PASS_TYPES),
            Pass.status == "claimed",
            Pass.guest_of_pass_id.is_(None),
            Pass.staff_id.isnot(None),
        )
        .all()
    )
    for pass_item in claims:
        kind = "tabler pass" if pass_item.pass_type == "tabler" else "staff pass"
        lines = [
            (
                f"{AlternateService._show_desc(show)} has been cancelled, so your {kind}"
                " is no longer valid."
            ),
        ]
        if pass_item.has_guest:
            guest_label = pass_item.guest_name or "your guest"
            lines.append(f"The guest pass reserved for {guest_label} is cancelled as well.")
        elif pass_item.guest_waiting:
            guest_label = pass_item.guest_name or "your guest"
            lines.append(
                f"The place on the alternate list for {guest_label} is cancelled as well."
            )
        AlternateService._email(
            db,
            pass_item.staff,
            subject=f"Show cancelled: {show.event_name}",
            lines=lines,
        )


def _cancel_pending_lottery_entries(
    db, show, reason: Literal["unpublished", "deleted"]
) -> None:
    """Email a show's pending lottery entrants, then remove their entries."""
    from app.models.lottery_entry import LotteryEntry

    pending_entries = (
        db.query(LotteryEntry)
        .filter(LotteryEntry.show_id == show.id, LotteryEntry.status == "pending")
        .all()
    )
    if not pending_entries:
        return
    LotteryService.notify_entries_cancelled(db, show, pending_entries, reason=reason)
    for entry in pending_entries:
        db.delete(entry)
    db.commit()


def _build_promotions_contacts(show) -> list[dict]:
    """Build promotions contact list from the reps of the show's promoter or venue."""
    contacts = []
    for owner in show.promoted_by.owners:
        if owner.staff:
            s = owner.staff
            contacts.append({"email": s.email, "name": s.name, "phone": s.phone})
    return contacts


def _feature_bin_release_dicts(index: FeatureBinIndex | None, show) -> list[dict]:
    """Return feature-bin matches for a show as response dicts."""
    if index is None:
        return []
    return [
        {
            "artist": r.artist,
            "album": r.album,
            "added_date": r.added_date,
            "dot": r.dot,
            "media_url": r.media_url,
        }
        for r in FeatureBinService.find_matches(index, show)
    ]


def _kalx_live_appearance_dicts(index: KalxLiveIndex | None, show) -> list[dict]:
    """Return KALX Live! matches for a show as response dicts."""
    if index is None:
        return []
    return [
        {"band_name": a.band_name, "event_date": a.event_date}
        for a in KalxLiveService.find_matches(index, show)
    ]


def _build_show_response(
    show,
    pass_adjustment=None,
    is_mine: bool = False,
    feature_bin_index: FeatureBinIndex | None = None,
    kalx_live_index: KalxLiveIndex | None = None,
) -> dict:
    """
    Build show response with nested venue info and promotions contacts.
    Includes all pass details and attempt history.
    """
    if feature_bin_index is None or kalx_live_index is None:
        from sqlalchemy.orm import object_session

        db = object_session(show)
        if feature_bin_index is None:
            feature_bin_index = (
                FeatureBinService.build_index(db) if db is not None else None
            )
        if kalx_live_index is None:
            kalx_live_index = KalxLiveService.build_index(db) if db is not None else None
    feature_bin_releases = _feature_bin_release_dicts(feature_bin_index, show)
    kalx_live_appearances = _kalx_live_appearance_dicts(kalx_live_index, show)
    available_pair_count = sum(
        1 for t in show.passes if t.pass_type == "pair" and t.status == "available"
    )
    available_staff_count = sum(
        1 for t in show.passes if t.pass_type == "staff" and t.status == "available"
    )
    available_tabler_count = sum(
        1 for t in show.passes if t.pass_type == "tabler" and t.status == "available"
    )
    tablers = [
        {
            "pass_id": t.id,
            "staff_id": t.staff_id,
            "staff_name": t.staff.name if t.staff else None,
            "claimed_at": t.claimed_at,
        }
        for t in PassService.display_order(show.passes)
        if t.pass_type == "tabler" and t.status == "claimed"
    ]

    passes = []
    for pass_item in PassService.display_order(show.passes):
        pass_data = {
            "id": pass_item.id,
            "show_id": pass_item.show_id,
            "pass_type": pass_item.pass_type,
            "status": pass_item.status,
            "recipient_name": pass_item.recipient_name,
            "recipient_phone": pass_item.recipient_phone,
            "recipient_email": pass_item.recipient_email,
            "given_away_by_dj": pass_item.given_away_by,
            "given_away_persona_id": pass_item.given_away_persona_id,
            "given_away_specialty_show_id": pass_item.given_away_specialty_show_id,
            "given_away_at": pass_item.given_away_at,
            "staff_id": pass_item.staff_id,
            "staff_name": pass_item.staff.name if pass_item.staff else None,
            "staff_phone": pass_item.staff.phone if pass_item.staff else None,
            "staff_email": pass_item.staff.email if pass_item.staff else None,
            "claimed_at": pass_item.claimed_at,
            "has_guest": pass_item.has_guest,
            "guest_name": pass_item.guest_name,
            "guest_fallback": pass_item.guest_fallback,
            "guest_of_pass_id": pass_item.guest_of_pass_id,
            "guest_waiting": pass_item.guest_waiting,
            "guest_position": pass_item.guest_position,
            "preassigned_dj": pass_item.preassigned_to,
            "preassigned_persona_id": pass_item.preassigned_persona_id,
            "preassigned_date": pass_item.preassigned_date,
            "preassigned_specialty_show_id": pass_item.preassigned_specialty_show_id,
            "preassigned_specialty_show_name": pass_item.preassigned_specialty_show_name,
            "created_at": pass_item.created_at,
            "updated_at": pass_item.updated_at,
        }
        passes.append(pass_data)

    attempts = [
        {"id": a.id, "dj_name": a.credited_name, "attempted_at": a.attempted_at}
        for a in show.attempts or []
    ]

    return {
        "id": show.id,
        "event_name": show.event_name,
        "genre": show.genre,
        "promoter_id": show.promoter_id,
        "venue": {
            "id": show.venue.id,
            "name": show.venue.name,
            "address": show.venue.address,
            "pass_call_instructions": show.venue.pass_call_instructions,
            # The limit that applies to this show (its promoter's, or the
            # venue's), which counts wins at the sister venues too
            "win_frequency_days": show.effective_win_frequency_days,
            "effective_win_frequency_days": show.effective_win_frequency_days,
            "win_frequency_shared_with": (
                show.venue.sister_venue_names if show.effective_win_frequency_days else []
            ),
            "default_wheelchair_accessible": show.venue.default_wheelchair_accessible,
            "venue_type": show.venue.venue_type,
            "default_age_restriction": show.venue.default_age_restriction,
            "default_movie_rating": show.venue.default_movie_rating,
            "default_num_pass_pairs": show.venue.default_num_pass_pairs,
            "requires_phone_number": show.venue.requires_phone_number,
            "email_address_requirement": show.venue.email_address_requirement,
            "requires_email_address": show.venue.requires_email_address,
            "staff_guest_requires_name": show.venue.staff_guest_requires_name,
            "default_lottery_enabled": show.venue.default_lottery_enabled,
            "default_lottery_window_hours": show.venue.default_lottery_window_hours,
            "default_dj_preassign_prohibition_days": (
                show.venue.default_dj_preassign_prohibition_days
            ),
            "has_logo": bool(show.venue.logo_filename),
            "show_name_with_logo": show.venue.show_name_with_logo,
            "deleted": show.venue.deleted,
            "owner_emails": [o.promotions_staff_email for o in show.venue.owners],
            # Emptied by GuestRedactingRoute for those who can't see them
            "contacts_restricted": show.venue.contacts_restricted,
            "contacts": [
                {
                    "id": c.id,
                    "name": c.name,
                    "title": c.title,
                    "email": c.email,
                    "phone": c.phone,
                }
                for c in show.venue.contacts
            ],
        },
        "show_date": show.show_date,
        "show_time": show.show_time,
        "show_start_date": show.show_start_date,
        "on_air_description": show.on_air_description,
        "caller_special_instructions": show.caller_special_instructions,
        "staff_instructions": show.staff_instructions,
        "age_restriction": show.age_restriction,
        "movie_rating": show.movie_rating,
        "wheelchair_accessible": show.wheelchair_accessible,
        "num_pass_pairs": show.num_pass_pairs,
        "staff_pass_adjustment": show.staff_pass_adjustment,
        "num_staff_passes": show.num_staff_passes,
        "num_tabler_passes": show.num_tabler_passes,
        "available_tabler_count": available_tabler_count,
        "tabler_open_days": show.tabler_open_days,
        "students_only_tablers": show.students_only_tablers,
        "tabler_open_to_all_at": tabler_service.open_to_all_at(show),
        "tablers": tablers,
        "promotions_contacts": _build_promotions_contacts(show),
        "guest_list_requirements": {
            "requires_phone_number": show.promoted_by.requires_phone_number,
            "email_address_requirement": show.promoted_by.email_address_requirement,
            "requires_email_address": show.promoted_by.requires_email_address,
            "staff_guest_requires_name": show.promoted_by.staff_guest_requires_name,
        },
        "status": show.status,
        "planned_close_date": show.planned_close_date,
        "planned_close_time": show.planned_close_time,
        "planned_close_passed": PassService.planned_close_passed(show),
        "auto_close": show.auto_close,
        "close_notifications_pending": show.close_notifications_pending,
        "close_notifications_sent_at": show.close_notifications_sent_at,
        "close_notifications_sent_by": show.close_notifications_sent_by,
        "track_pass_call_in": show.promoted_by.track_pass_call_in,
        "expects_band_tags": show.promoted_by.expects_band_tags,
        "promoter_name": show.promoter.name if show.promoter else None,
        "passes_called_in_at": show.passes_called_in_at,
        "passes_called_in_by": show.passes_called_in_by,
        "co_announce": show.co_announce,
        "lottery_enabled": show.lottery_enabled,
        "lottery_window_hours": show.lottery_window_hours,
        "dj_preassign_prohibition_days": show.dj_preassign_prohibition_days,
        "published_at": show.published_at,
        "available_pair_count": available_pair_count,
        "available_staff_count": available_staff_count,
        "pass_adjustment": pass_adjustment,
        "is_mine": is_mine,
        "passes": passes,
        "attempts": attempts,
        "bands": [
            {
                "id": b.id,
                "show_id": b.show_id,
                "musicbrainz_id": b.musicbrainz_id,
                "band_name": b.band_name,
                "start_pos": b.start_pos,
                "end_pos": b.end_pos,
                "artist_type": b.artist_type,
                "artist_country": b.artist_country,
                "artist_disambiguation": b.artist_disambiguation,
                "artist_tags": b.artist_tags,
            }
            for b in show.bands or []
        ],
        "in_feature_bin": bool(feature_bin_releases),
        "feature_bin_releases": feature_bin_releases,
        "on_kalx_live": bool(kalx_live_appearances),
        "kalx_live_appearances": kalx_live_appearances,
    }


def _precompute_pass_counts(db: Session, show_ids: list[int]) -> dict[int, list[int]]:
    """
    Return {show_id: [pair_count, staff_count, guest_hold_count, unclaimed_pair_count]}
    in three queries.

    An unclaimed pair is an available pass pair that isn't pre-assigned to anyone.
    """
    from sqlalchemy import func
    from app.models.pass_model import Pass

    if not show_ids:
        return {}
    available_rows = (
        db.query(Pass.show_id, Pass.pass_type, func.count(Pass.id))
        .filter(Pass.show_id.in_(show_ids), Pass.status == "available")
        .group_by(Pass.show_id, Pass.pass_type)
        .all()
    )
    counts: dict[int, list[int]] = {}
    for show_id, pass_type, cnt in available_rows:
        counts.setdefault(show_id, [0, 0, 0, 0])
        if pass_type == "pair":
            counts[show_id][0] = cnt
        elif pass_type == "staff":
            counts[show_id][1] = cnt

    guest_rows = (
        db.query(Pass.show_id, func.count(Pass.id))
        .filter(
            Pass.show_id.in_(show_ids),
            Pass.pass_type == "staff",
            Pass.status == "claimed",
            Pass.guest_of_pass_id.isnot(None),
        )
        .group_by(Pass.show_id)
        .all()
    )
    for show_id, cnt in guest_rows:
        counts.setdefault(show_id, [0, 0, 0, 0])
        counts[show_id][2] = cnt

    unclaimed_rows = (
        db.query(Pass.show_id, func.count(Pass.id))
        .filter(
            Pass.show_id.in_(show_ids),
            Pass.pass_type == "pair",
            Pass.status == "available",
            ~Pass.is_preassigned,
        )
        .group_by(Pass.show_id)
        .all()
    )
    for show_id, cnt in unclaimed_rows:
        counts.setdefault(show_id, [0, 0, 0, 0])
        counts[show_id][3] = cnt

    return counts


def _announced_show_ids(db: Session, show_ids: list[int]) -> set[int]:
    """
    Return which of the shows have been announced on air.

    A show counts as announced once a pass pair has been given away for it or a
    DJ has recorded a try that nobody called in for ("Tried").
    """
    from app.models.pass_model import Pass
    from app.models.show_attempt import ShowAttempt

    if not show_ids:
        return set()
    given_away = db.query(Pass.show_id).filter(
        Pass.show_id.in_(show_ids),
        Pass.pass_type == "pair",
        Pass.status == "given_away",
    )
    tried = db.query(ShowAttempt.show_id).filter(ShowAttempt.show_id.in_(show_ids))
    return {show_id for (show_id,) in given_away.union(tried)}


def _build_show_summary(
    show,
    pair_count: int = 0,
    staff_count: int = 0,
    guest_hold_count: int = 0,
    unclaimed_pair_count: int = 0,
    announced: bool = False,
    is_mine: bool = False,
    feature_bin_index: FeatureBinIndex | None = None,
    kalx_live_index: KalxLiveIndex | None = None,
) -> dict:
    """Build lean show dict for list endpoints — no passes or attempts."""
    feature_bin_releases = _feature_bin_release_dicts(feature_bin_index, show)
    kalx_live_appearances = _kalx_live_appearance_dicts(kalx_live_index, show)
    return {
        "id": show.id,
        "event_name": show.event_name,
        "genre": show.genre,
        "venue": {
            "id": show.venue.id,
            "name": show.venue.name,
            "venue_type": show.venue.venue_type,
        },
        "show_date": show.show_date,
        "show_time": show.show_time,
        "show_start_date": show.show_start_date,
        "caller_special_instructions": show.caller_special_instructions,
        "age_restriction": show.age_restriction,
        "movie_rating": show.movie_rating,
        "wheelchair_accessible": show.wheelchair_accessible,
        "status": show.status,
        "num_pass_pairs": show.num_pass_pairs,
        "staff_pass_adjustment": show.staff_pass_adjustment,
        "num_staff_passes": show.num_staff_passes,
        "num_tabler_passes": show.num_tabler_passes,
        "available_pair_count": pair_count,
        "available_staff_count": staff_count,
        "guest_hold_staff_count": guest_hold_count,
        "unassigned_pair_count": unclaimed_pair_count,
        "clothespin_available": (
            unclaimed_pair_count > 0
            and PassService.clothespin_blocker(show, today_pt()) is None
        ),
        "planned_close_date": show.planned_close_date,
        "planned_close_time": show.planned_close_time,
        "planned_close_passed": PassService.planned_close_passed(show),
        "announced": announced,
        "co_announce": show.co_announce,
        "published_at": show.published_at,
        "bands": [
            {
                "id": b.id,
                "show_id": b.show_id,
                "musicbrainz_id": b.musicbrainz_id,
                "band_name": b.band_name,
                "start_pos": b.start_pos,
                "end_pos": b.end_pos,
                "artist_type": b.artist_type,
                "artist_country": b.artist_country,
                "artist_disambiguation": b.artist_disambiguation,
                "artist_tags": b.artist_tags,
            }
            for b in show.bands or []
        ],
        "is_mine": is_mine,
        "in_feature_bin": bool(feature_bin_releases),
        "feature_bin_releases": feature_bin_releases,
        "on_kalx_live": bool(kalx_live_appearances),
        "kalx_live_appearances": kalx_live_appearances,
    }


def _compute_mine_set(staff_id: int, db: Session) -> tuple[set[int], set[int]]:
    """Return the IDs of the venues and promoters a staff member is a rep for."""
    owned_venue_ids = {
        row[0]
        for row in (
            db.query(VenueOwner.venue_id).filter(VenueOwner.staff_id == staff_id).all()
        )
    }
    owned_promoter_ids = {
        row[0]
        for row in (
            db.query(PromoterOwner.promoter_id)
            .filter(PromoterOwner.staff_id == staff_id)
            .all()
        )
    }
    return owned_venue_ids, owned_promoter_ids


def _show_is_mine(show, owned_venue_ids: set[int], owned_promoter_ids: set[int]) -> bool:
    """Whether the rep represents the show's own promoter or, with none, its venue.

    Venue and promoter defaults don't count: a show at the rep's venue with
    a different promoter is that promoter's reps' show.
    """
    if show.promoter_id is None:
        return show.venue_id in owned_venue_ids
    return show.promoter_id in owned_promoter_ids


@router.get("", response_model=list[ShowSummary])
def list_shows(
    date_from: date | None = None,
    date_to: date | None = None,
    user_role: str = Depends(get_user_role_or_dj),
    email: str | None = Depends(get_current_user_email),
    db: Session = Depends(get_db),
):
    """List shows filtered by user role and optional date range."""
    shows = ShowService.list_shows(db, user_role, date_from=date_from, date_to=date_to)
    counts = _precompute_pass_counts(db, [s.id for s in shows])
    announced_ids = _announced_show_ids(db, [s.id for s in shows])
    feature_bin_index = FeatureBinService.build_index(db)
    kalx_live_index = KalxLiveService.build_index(db)
    staff = _get_promotions_staff_by_email(db, email) if email else None
    if staff:
        owned_venue_ids, owned_promoter_ids = _compute_mine_set(staff.id, db)
        return [
            _build_show_summary(
                show,
                pair_count=counts.get(show.id, [0, 0, 0, 0])[0],
                staff_count=counts.get(show.id, [0, 0, 0, 0])[1],
                guest_hold_count=counts.get(show.id, [0, 0, 0, 0])[2],
                unclaimed_pair_count=counts.get(show.id, [0, 0, 0, 0])[3],
                announced=show.id in announced_ids,
                is_mine=_show_is_mine(show, owned_venue_ids, owned_promoter_ids),
                feature_bin_index=feature_bin_index,
                kalx_live_index=kalx_live_index,
            )
            for show in shows
        ]
    return [
        _build_show_summary(
            show,
            pair_count=counts.get(show.id, [0, 0, 0, 0])[0],
            staff_count=counts.get(show.id, [0, 0, 0, 0])[1],
            guest_hold_count=counts.get(show.id, [0, 0, 0, 0])[2],
            unclaimed_pair_count=counts.get(show.id, [0, 0, 0, 0])[3],
            announced=show.id in announced_ids,
            feature_bin_index=feature_bin_index,
            kalx_live_index=kalx_live_index,
        )
        for show in shows
    ]


@router.get("/search", response_model=list[ShowSummary])
def search_shows(
    freetext: str | None = None,
    venue_id: int | None = None,
    artist: str | None = None,
    genre: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    user_role: str = Depends(get_user_role_or_dj),
    db: Session = Depends(get_db),
):
    """Search shows with freetext and filters."""
    shows = ShowService.search_shows(
        db=db,
        user_role=user_role,
        freetext=freetext,
        venue_id=venue_id,
        artist=artist,
        genre=genre,
        date_from=date_from,
        date_to=date_to,
    )
    counts = _precompute_pass_counts(db, [s.id for s in shows])
    announced_ids = _announced_show_ids(db, [s.id for s in shows])
    feature_bin_index = FeatureBinService.build_index(db)
    kalx_live_index = KalxLiveService.build_index(db)
    return [
        _build_show_summary(
            show,
            pair_count=counts.get(show.id, [0, 0, 0, 0])[0],
            staff_count=counts.get(show.id, [0, 0, 0, 0])[1],
            guest_hold_count=counts.get(show.id, [0, 0, 0, 0])[2],
            unclaimed_pair_count=counts.get(show.id, [0, 0, 0, 0])[3],
            announced=show.id in announced_ids,
            feature_bin_index=feature_bin_index,
            kalx_live_index=kalx_live_index,
        )
        for show in shows
    ]


def _check_entered_winners(db: Session, show_data: ShowCreate) -> list[Staff]:
    """Check a new show's entered winners, returning the staff winners."""
    if not (show_data.on_air_winners or show_data.staff_winners):
        return []
    return entered_winners_service.validate(
        db,
        rules_owner=entered_winners_service.guest_list_rules_owner(
            db, show_data.venue_id, show_data.promoter_id
        ),
        first_day=show_data.show_start_date or show_data.show_date,
        last_day=show_data.show_date,
        free=entered_winners_service.FreePasses(
            pairs=show_data.num_pass_pairs,
            staff=show_data.num_pass_pairs + show_data.staff_pass_adjustment,
        ),
        on_air_winners=show_data.on_air_winners,
        staff_winners=show_data.staff_winners,
    )


def _create_one_show(
    db: Session,
    show_data: ShowCreate,
    claimants: list[Staff],
    background_tasks: BackgroundTasks,
    promotions: Staff,
    split_from_show_id: int | None = None,
) -> Show:
    """Create a show whose entered winners have been checked.

    :param split_from_show_id: For the staff show of a split show, the on-air
        show's ID, recorded in the audit log.
    """
    show = ShowService.create_show(db, show_data)

    if show_data.bands:
        new_bands = [ShowBand(show_id=show.id, **b.model_dump()) for b in show_data.bands]
        db.add_all(new_bands)
        db.commit()
        db.refresh(show)
        _precache_band_info(background_tasks, show)

    # New shows are always created in draft status, so there is nothing to
    # schedule yet — the auto-close job is scheduled when the show is published.
    details = {
        "event_name": show.event_name,
        "venue_id": show.venue_id,
        "show_date": str(show.show_date),
    }
    if split_from_show_id is not None:
        details["split_from_show_id"] = split_from_show_id
    audit_service.log_event(
        db,
        event_type="show_created",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="show",
        entity_id=show.id,
        details=details,
    )
    entered_winners_service.enter(
        db,
        show,
        show_data.on_air_winners,
        show_data.staff_winners,
        claimants,
        actor_email=promotions.email,
    )
    return show


@router.post("", response_model=ShowResponse, status_code=status.HTTP_201_CREATED)
def create_show(
    show_data: ShowCreate,
    background_tasks: BackgroundTasks,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Create a new show (promotions staff only)."""
    claimants = _check_entered_winners(db, show_data)
    show = _create_one_show(db, show_data, claimants, background_tasks, promotions)
    return _build_show_response(show)


class SplitShowsResponse(BaseModel):
    """The two shows created for a venue that gives staff passes for another date."""

    on_air_show: ShowResponse
    staff_show: ShowResponse


@router.post(
    "/split", response_model=SplitShowsResponse, status_code=status.HTTP_201_CREATED
)
def create_split_show(
    split_data: ShowSplitCreate,
    background_tasks: BackgroundTasks,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Create a show as two shows: one with the pass pairs, one with the staff passes.

    For the few venues that give staff passes for a different date than the
    on-air pass pairs. Both shows and their entered winners are checked before
    either is created.
    """
    on_air_data = split_data.on_air_show()
    staff_data = split_data.staff_show()
    on_air_claimants = _check_entered_winners(db, on_air_data)
    staff_claimants = _check_entered_winners(db, staff_data)

    on_air_show = _create_one_show(
        db, on_air_data, on_air_claimants, background_tasks, promotions
    )
    staff_show = _create_one_show(
        db,
        staff_data,
        staff_claimants,
        background_tasks,
        promotions,
        split_from_show_id=on_air_show.id,
    )
    return SplitShowsResponse(
        on_air_show=_build_show_response(on_air_show),
        staff_show=_build_show_response(staff_show),
    )


@router.post("/analyze-description", response_model=DescriptionAnalysisResponse)
def analyze_on_air_description(
    analysis_request: DescriptionAnalysisRequest,
    promotions: Staff = Depends(get_promotions_staff),
):
    """
    Check an on-air description for language that is not value neutral.

    Flags praise of the band, promotion of the show, calls to action and use of
    the word "ticket" where "pass" is required. The result is advisory only --
    it is a heuristic that can misfire on band names and factual copy, and
    nothing about it blocks saving the show.
    """
    return analyze_description(analysis_request.text)


@router.get("/staff-pass-claimants")
def list_staff_pass_claimants(
    include_recruits: bool = False,
    _: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """List the staff who can get a staff pass, for the show form's staff winner picker.

    With ``include_recruits``, also lists Recruits, who can be given a tabler pass.
    Declared before `/{show_id}` so it isn't swallowed by that route.
    """
    status_filter = (
        current_staff_filter() if include_recruits else Staff.lifecycle == STAFFER
    )
    staff_members = (
        db.query(Staff)
        .options(selectinload(Staff.statuses))
        .filter(status_filter)
        .order_by(Staff.name)
        .all()
    )
    return [
        {"id": s.id, "name": s.name, "email": s.email, "is_student": is_student(s)}
        for s in staff_members
    ]


@router.get("/my-age-checks", response_model=dict[int, age_check.AgeCheck])
def get_my_age_checks(
    staff: Staff = Depends(get_staff_member),
    db: Session = Depends(get_db),
):
    """
    The upcoming 21+ shows the signed-in staff member is, or might be, too young for.

    Maps show ID to "under_21" (they can't get a pass) or "maybe_under_21"
    (they're warned to make sure they're 21 by the show date), going by their
    Airtable birth year. Shows they're old enough for are left out. Only the
    result is sent, never the birth year. Declared before `/{show_id}` so it
    isn't swallowed by that route.
    """
    if staff.birth_year is None:
        return {}
    shows = (
        db.query(Show)
        .filter(
            Show.age_restriction == age_check.AGE_21_PLUS,
            Show.status.in_(["published", "closed"]),
            Show.show_date >= today_pt(),
        )
        .all()
    )
    checks = {show.id: age_check.check(show, staff) for show in shows}
    return {show_id: result for show_id, result in checks.items() if result}


@router.get("/deleted", response_model=list[ShowResponse])
def list_deleted_shows(
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
):
    """List all soft-deleted shows (site and promotions admins only)."""
    shows = ShowService.list_deleted_shows(db)
    feature_bin_index = FeatureBinService.build_index(db)
    kalx_live_index = KalxLiveService.build_index(db)
    return [
        _build_show_response(
            show, feature_bin_index=feature_bin_index, kalx_live_index=kalx_live_index
        )
        for show in shows
    ]


@router.get("/genres", response_model=list[str])
def list_genres(db: Session = Depends(get_db)):
    """
    Get all distinct genres used in existing shows, sorted alphabetically.

    Useful for autocomplete when creating or editing shows.
    """
    rows = (
        db.query(Show.genre).filter(Show.genre.isnot(None), Show.status != "deleted").all()
    )
    genres: set[str] = set()
    for (genre_list,) in rows:
        if genre_list:
            genres.update(genre_list)
    return sorted(genres)


@router.get("/suggest-genre")
def suggest_genre(event_name: str, db: Session = Depends(get_db)):
    """
    Suggest a genre for the given event name.

    First checks local DB for past shows with a matching name and returns the
    most recent genre. Falls back to a MusicBrainz artist tag lookup.
    """
    local_show = (
        db.query(Show)
        .filter(Show.event_name.ilike(f"%{event_name.strip()}%"), Show.genre.isnot(None))
        .order_by(Show.show_date.desc())
        .first()
    )
    if local_show and local_show.genre:
        return {"genres": local_show.genre}

    try:
        import musicbrainzngs

        musicbrainzngs.set_useragent(
            "kalx-promotions",
            "1.0",
            settings.api_contact_url,
        )
        result = musicbrainzngs.search_artists(artist=event_name, limit=1)
        artists = result.get("artist-list", [])
        if artists:
            artist = artists[0]
            tags = artist.get("tag-list", [])
            if tags:
                top_tag = max(tags, key=lambda t: int(t.get("count", 0)))
                genre = top_tag.get("name", "").title()
                if genre:
                    return {"genres": [genre]}
    except Exception as exc:
        logger.warning("MusicBrainz lookup failed for '%s': %s", event_name, exc)

    return {"genres": []}


@router.get("/musicbrainz/search")
def musicbrainz_search(name: str):
    """Proxy MusicBrainz artist search, returns top 10 matches with metadata."""
    try:
        import musicbrainzngs

        musicbrainzngs.set_useragent(
            "kalx-promotions",
            "1.0",
            settings.api_contact_url,
        )
        result = musicbrainzngs.search_artists(artist=name, limit=10)
        return [
            {
                "id": a.get("id"),
                "name": a.get("name"),
                "type": a.get("type"),
                "country": a.get("country"),
                "disambiguation": a.get("disambiguation"),
                "score": a.get("ext:score"),
                "tags": [t["name"] for t in (a.get("tag-list") or [])[:5]],
            }
            for a in result.get("artist-list", [])
        ]
    except Exception as exc:
        logger.warning("MusicBrainz search failed for '%s': %s", name, exc)
        return []


@router.get("/musicbrainz/artist/{artist_id}/info")
def get_artist_info(
    artist_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    """Return a MusicBrainz artist's Wikipedia extract and links for the band popup.

    Cached info is returned even if it has expired, and then refreshed in the
    background, so the popup only waits for artists that were never cached.
    """
    lookup = artist_info_service.get_artist_info(db, artist_id, allow_stale=True)
    if lookup.stale:
        background_tasks.add_task(artist_info_service.warm_artist_info, [artist_id])
    return lookup.info


def _precache_band_info(background_tasks: BackgroundTasks, show: Show) -> None:
    """Cache the band popup info of the show's tagged artists after the response."""
    artist_ids = artist_info_service.tagged_artist_ids(show.bands or [])
    if artist_ids:
        background_tasks.add_task(artist_info_service.warm_artist_info, artist_ids)


@router.put("/{show_id}/bands", response_model=list[ShowBandResponse])
def update_show_bands(
    show_id: int,
    bands: list[ShowBandCreate],
    background_tasks: BackgroundTasks,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Replace the complete band annotation list for a show (promotions only)."""
    show = ShowService.get_show(db, show_id)
    db.query(ShowBand).filter(ShowBand.show_id == show.id).delete()
    new_bands = [ShowBand(show_id=show.id, **b.model_dump()) for b in bands]
    db.add_all(new_bands)
    db.commit()
    db.refresh(show)
    _precache_band_info(background_tasks, show)
    return show.bands


@router.get("/{show_id}", response_model=ShowResponse)
def get_show(show_id: int, db: Session = Depends(get_db)):
    """Get a show by ID."""
    show = ShowService.get_show(db, show_id)
    return _build_show_response(show)


def _apply_tabler_count(db: Session, show: Show, target: int, actor_email: str) -> None:
    """
    Set the show's tabler passes, fill freed staff passes, and audit and email
    released tablers.
    """
    from app.pass_giveaway.services.alternate_service import AlternateService

    released = tabler_service.apply_count(db, show, target)
    db.flush()
    db.expire(show, ["passes"])
    promotions = AlternateService.fill_open_passes(db, show, trigger="capacity_change")
    db.commit()
    AlternateService.finalize_promotions(db, promotions)
    tabler_service.log_count_lowered(
        db, released, show, actor_email, reason="tabler_passes_lowered"
    )
    tabler_service.email_count_lowered(db, released, show)
    db.refresh(show)


def _check_tabler_open_days(
    existing: Show,
    show_data: ShowUpdate,
    close_date: date | None,
    close_time: time | None,
) -> None:
    """
    Check the opening of a co-announce show's tabler passes to all Staffers.

    A co-announce show needs a planned close. The days are limited to the days
    until the close, but only checked when this save changes them, the close or
    Co-Announce, so other edits late in a show's life still save. Turning
    Co-Announce on without sending the days lowers the stored days to the limit.
    """
    if close_date is None or close_time is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "planned_close_date and planned_close_time are required for a"
                " co-announce show"
            ),
        )
    turning_on = not existing.co_announce
    if show_data.tabler_open_days is None and turning_on:
        show_data.tabler_open_days = min(
            existing.tabler_open_days, tabler_service.max_open_days(close_date)
        )
    days = (
        show_data.tabler_open_days
        if show_data.tabler_open_days is not None
        else existing.tabler_open_days
    )
    changed = (
        turning_on
        or days != existing.tabler_open_days
        or close_date != existing.planned_close_date
        or close_time != existing.planned_close_time
    )
    if not changed:
        return
    error = tabler_service.open_days_error(days, close_date)
    if error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=error)


def _check_students_only_tablers(
    existing: Show,
    show_data: ShowUpdate,
    co_announce: bool,
    tabler_target: int | None,
) -> bool:
    """
    Check the save's students-only tabler setting, and reset it when the show
    stops being co-announce.

    :returns: Whether this save turns students only on, which releases the
        tabler passes held by non-students.
    """
    if not co_announce:
        if show_data.students_only_tablers:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Only co-announce shows have tabler passes",
            )
        if existing.students_only_tablers:
            show_data.students_only_tablers = False
        return False
    tablers = existing.num_tabler_passes if tabler_target is None else tabler_target
    if show_data.students_only_tablers and tablers == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Only shows with tabler passes can be students only",
        )
    return bool(show_data.students_only_tablers) and not existing.students_only_tablers


def _release_non_student_tablers(db: Session, show: Show, actor_email: str) -> None:
    """Release, audit and email the non-students holding tabler passes."""
    released = tabler_service.release_non_students(db, show)
    if not released:
        return
    db.commit()
    tabler_service.log_count_lowered(
        db, released, show, actor_email, reason="students_only"
    )
    tabler_service.email_students_only(db, released, show)
    db.refresh(show)


@router.put("/{show_id}", response_model=ShowResponse)
def update_show(
    show_id: int,
    show_data: ShowUpdate,
    background_tasks: BackgroundTasks,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Update a show (promotions staff only)."""

    existing = ShowService.get_show(db, show_id)

    _fields_set = show_data.model_fields_set
    merged_close_date = (
        show_data.planned_close_date
        if "planned_close_date" in _fields_set
        else existing.planned_close_date
    )
    merged_close_time = (
        show_data.planned_close_time
        if "planned_close_time" in _fields_set
        else existing.planned_close_time
    )
    merged_show_date = (
        show_data.show_date if "show_date" in _fields_set else existing.show_date
    )
    merged_show_time = (
        show_data.show_time if "show_time" in _fields_set else existing.show_time
    )
    merged_show_start_date = (
        show_data.show_start_date
        if "show_start_date" in _fields_set
        else existing.show_start_date
    )
    if merged_close_date is not None:
        effective_show_date = (
            merged_show_start_date
            if merged_show_start_date is not None
            else merged_show_date
        )
        effective_show_time = (
            None if merged_show_start_date is not None else merged_show_time
        )
        if merged_close_date > effective_show_date or (
            merged_close_date == effective_show_date
            and (
                effective_show_time is None
                or (
                    merged_close_time is not None
                    and merged_close_time >= effective_show_time
                )
            )
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="planned close date/time must be before the show date/time",
            )

    merged_pairs = (
        existing.num_pass_pairs
        if show_data.num_pass_pairs is None
        else show_data.num_pass_pairs
    )
    merged_adjustment = (
        existing.staff_pass_adjustment
        if show_data.staff_pass_adjustment is None
        else show_data.staff_pass_adjustment
    )
    try:
        check_pass_counts(merged_pairs, merged_adjustment)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)
        )

    merged_co_announce = (
        show_data.co_announce if show_data.co_announce is not None else existing.co_announce
    )
    if show_data.num_tabler_passes and not merged_co_announce:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Only co-announce shows have tabler passes",
        )
    if merged_co_announce:
        _check_tabler_open_days(existing, show_data, merged_close_date, merged_close_time)
    tabler_target = tabler_service.target_count(
        co_announce=merged_co_announce,
        requested=show_data.num_tabler_passes,
        current=existing.num_tabler_passes,
        was_co_announce=existing.co_announce,
    )
    # The default of 2 never exceeds the staff passes
    if show_data.num_tabler_passes is None and tabler_target:
        tabler_target = min(tabler_target, max(0, merged_pairs + merged_adjustment))
    tabler_plan = tabler_service.plan(
        existing, merged_pairs + merged_adjustment, tabler_target
    )
    students_only_on = _check_students_only_tablers(
        existing, show_data, merged_co_announce, tabler_target
    )
    non_students = (
        tabler_service.non_students(existing, tabler_plan.lost) if students_only_on else []
    )
    if (tabler_plan.lost or non_students) and not show_data.confirm_release_tablers:
        raise tabler_service.lost_tablers_conflict(tabler_plan.lost + non_students)

    claimants: list[Staff] = []
    if show_data.on_air_winners or show_data.staff_winners:
        claimants = entered_winners_service.validate(
            db,
            rules_owner=entered_winners_service.guest_list_rules_owner(
                db,
                show_data.venue_id or existing.venue_id,
                (
                    show_data.promoter_id
                    if "promoter_id" in _fields_set
                    else existing.promoter_id
                ),
            ),
            first_day=merged_show_start_date or merged_show_date,
            last_day=merged_show_date,
            free=entered_winners_service.free_passes_after_adjustment(
                existing, merged_pairs, merged_adjustment, tabler_target
            ),
            on_air_winners=show_data.on_air_winners,
            staff_winners=show_data.staff_winners,
            show=existing,
        )

    old_num_pass_pairs = existing.num_pass_pairs
    old_staff_pass_adjustment = existing.staff_pass_adjustment

    def _auto_close_settings(s: Show) -> tuple:
        return (s.status, s.auto_close, s.planned_close_date, s.planned_close_time)

    old_auto_close_settings = _auto_close_settings(existing)
    _tracked_fields = [
        "event_name",
        "genre",
        "venue_id",
        "show_date",
        "show_time",
        "show_start_date",
        "on_air_description",
        "caller_special_instructions",
        "staff_instructions",
        "age_restriction",
        "movie_rating",
        "wheelchair_accessible",
        "num_pass_pairs",
        "staff_pass_adjustment",
        "planned_close_date",
        "planned_close_time",
        "auto_close",
        "co_announce",
        "num_tabler_passes",
        "tabler_open_days",
        "students_only_tablers",
    ]
    before = {f: str(getattr(existing, f)) for f in _tracked_fields}

    show = ShowService.update_show(db, show_id, show_data)

    if show_data.bands is not None:
        db.query(ShowBand).filter(ShowBand.show_id == show.id).delete()
        new_bands = [ShowBand(show_id=show.id, **b.model_dump()) for b in show_data.bands]
        db.add_all(new_bands)
        db.commit()
        db.refresh(show)
        _precache_band_info(background_tasks, show)

    # Adjust physical pass records when the pair or staff pass count changes
    pass_adjustment = None
    if (
        show.num_pass_pairs != old_num_pass_pairs
        or show.staff_pass_adjustment != old_staff_pass_adjustment
    ):
        result = PassService.adjust_passes_for_show(
            db, show, show.num_pass_pairs, actor_email=promotions.email
        )
        if result["affected_djs"] or result["affected_staff"]:
            pass_adjustment = result
            ShowService._notify_venue_owners_of_pass_reduction(
                db,
                show,
                result["affected_djs"],
                result["affected_staff"],
            )

    if tabler_target is not None and (
        show.num_tabler_passes != tabler_target
        or tabler_target != sum(1 for p in show.passes if p.pass_type == "tabler")
    ):
        _apply_tabler_count(db, show, tabler_target, promotions.email)
    if show.students_only_tablers and show.num_tabler_passes == 0:
        # Students only means nothing without tabler passes
        show.students_only_tablers = False
        db.commit()
        db.refresh(show)
    if students_only_on and show.students_only_tablers:
        _release_non_student_tablers(db, show, promotions.email)

    entered_winners_service.enter(
        db,
        show,
        show_data.on_air_winners,
        show_data.staff_winners,
        claimants,
        actor_email=promotions.email,
    )

    after = {f: str(getattr(show, f)) for f in _tracked_fields}
    changed_fields = {
        f: {"before": before[f], "after": after[f]}
        for f in _tracked_fields
        if before[f] != after[f]
    }
    audit_service.log_event(
        db,
        event_type="show_updated",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="show",
        entity_id=show.id,
        details={"event_name": show.event_name, "changed_fields": changed_fields},
    )

    # Only touch the auto-close job when a setting it depends on changed.
    if _auto_close_settings(show) != old_auto_close_settings:
        if (
            show.status == "published"
            and show.auto_close
            and show.planned_close_date
            and show.planned_close_time
        ):
            from datetime import datetime
            from zoneinfo import ZoneInfo

            _LA = ZoneInfo("America/Los_Angeles")
            close_dt = datetime.combine(
                show.planned_close_date, show.planned_close_time, tzinfo=_LA
            )
            if close_dt > datetime.now(_LA):
                schedule_auto_close_job(show.id, close_dt)
            else:
                unschedule_auto_close_job(show.id)
        else:
            # Draft/closed shows (or auto_close disabled) should never have a
            # live scheduler job.
            unschedule_auto_close_job(show.id)
    return _build_show_response(show, pass_adjustment=pass_adjustment)


@router.post("/{show_id}/publish", response_model=ShowResponse)
def publish_show(
    show_id: int,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Publish a show (promotions staff only)."""
    from datetime import datetime, timezone

    show = ShowService.publish_show(db, show_id)

    # Record publication timestamp for lottery window calculation
    show.published_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(show)

    # Schedule lottery draw if enabled
    # The refresh reloads published_at naive from SQLite, so get the deadline
    # from LotteryService, which treats it as UTC
    lottery_deadline = LotteryService.get_lottery_deadline(show)
    if lottery_deadline:
        schedule_lottery_job(show.id, lottery_deadline)

    # A republished show may have passes freed while it was a draft.
    from app.pass_giveaway.services.alternate_service import AlternateService

    alternate_promotions = AlternateService.fill_open_passes(
        db, show, trigger="show_published", actor_email=promotions.email
    )
    db.commit()
    AlternateService.finalize_promotions(db, alternate_promotions)

    # Schedule auto-close job now that the show is published
    if show.auto_close and show.planned_close_date and show.planned_close_time:
        from zoneinfo import ZoneInfo

        _LA = ZoneInfo("America/Los_Angeles")
        close_dt = datetime.combine(
            show.planned_close_date, show.planned_close_time, tzinfo=_LA
        )
        if close_dt > datetime.now(_LA):
            schedule_auto_close_job(show.id, close_dt)

    audit_service.log_event(
        db,
        event_type="show_published",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="show",
        entity_id=show.id,
        details={"event_name": show.event_name},
    )
    return _build_show_response(show)


@router.post("/{show_id}/close", response_model=ShowResponse)
def close_show(
    show_id: int,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Close a show (promotions staff only)."""
    digest = CloseDigest()
    show = ShowService.close_show(db, show_id, digest)
    unschedule_auto_close_job(show_id)
    unschedule_lottery_job(show_id)
    run_close_side_effects(db, show, digest)
    audit_service.log_event(
        db,
        event_type="show_closed",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="show",
        entity_id=show.id,
        details={"event_name": show.event_name},
    )
    return _build_show_response(show)


@router.post("/{show_id}/send-close-notifications", response_model=ShowResponse)
def send_close_notifications(
    show_id: int,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Send the close emails held for a closed show (promotions staff only)."""
    from datetime import datetime, timezone

    show = ShowService.get_show(db, show_id)
    not_pending = HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="This show has no close notifications waiting to be sent.",
    )
    if not show.close_notifications_pending:
        raise not_pending
    # Claim the send in one statement so a double click can't email everyone twice.
    claimed = (
        db.query(Show)
        .filter(Show.id == show_id, Show.close_notifications_held.is_(True))
        .update(
            {
                Show.close_notifications_held: False,
                Show.close_notifications_sent_at: datetime.now(timezone.utc),
                Show.close_notifications_sent_by: promotions.name or promotions.email,
            },
            synchronize_session=False,
        )
    )
    db.commit()
    if not claimed:
        raise not_pending
    db.refresh(show)

    digest = CloseDigest()
    counts = _add_close_outcomes(db, show, digest)
    digest.send(db)
    audit_service.log_event(
        db,
        event_type="close_notifications_sent",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="show",
        entity_id=show.id,
        details={
            "event_name": show.event_name,
            **counts,
        },
    )
    return _build_show_response(show)


def _get_show_tracking_call_in(db: Session, show_id: int) -> Show:
    """
    A closed show whose venue or promoter tracks pass call-ins.

    :raises HTTPException: 409 when the show isn't closed or doesn't track them.
    """
    show = ShowService.get_show(db, show_id)
    if show.status != "closed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only closed shows' passes can be called in.",
        )
    if not show.promoted_by.track_pass_call_in:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This show's venue or promoter doesn't track pass call-ins.",
        )
    return show


@router.post("/{show_id}/passes-called-in", response_model=ShowResponse)
def mark_passes_called_in(
    show_id: int,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Record that a closed show's passes were called in (promotions staff only)."""
    from datetime import datetime, timezone

    show = _get_show_tracking_call_in(db, show_id)
    show.passes_called_in_at = datetime.now(timezone.utc)
    show.passes_called_in_by = promotions.name or promotions.email
    db.commit()
    db.refresh(show)
    audit_service.log_event(
        db,
        event_type="passes_called_in",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="show",
        entity_id=show.id,
        details={"event_name": show.event_name},
    )
    return _build_show_response(show)


@router.delete("/{show_id}/passes-called-in", response_model=ShowResponse)
def undo_passes_called_in(
    show_id: int,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Clear a closed show's passes-called-in mark (promotions staff only)."""
    show = _get_show_tracking_call_in(db, show_id)
    show.passes_called_in_at = None
    show.passes_called_in_by = None
    db.commit()
    db.refresh(show)
    audit_service.log_event(
        db,
        event_type="passes_call_in_undone",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="show",
        entity_id=show.id,
        details={"event_name": show.event_name},
    )
    return _build_show_response(show)


@router.post("/{show_id}/unpublish", response_model=ShowResponse)
def unpublish_show(
    show_id: int,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Unpublish a show, returning it to draft status (promotions staff only)."""
    show = ShowService.get_show(db, show_id)
    _cancel_pending_lottery_entries(db, show, reason="unpublished")

    show = ShowService.unpublish_show(db, show_id)
    unschedule_auto_close_job(show_id)
    unschedule_lottery_job(show_id)

    audit_service.log_event(
        db,
        event_type="show_unpublished",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="show",
        entity_id=show.id,
        details={"event_name": show.event_name},
    )
    return _build_show_response(show)


@router.post("/{show_id}/reopen", response_model=ShowResponse)
def reopen_show(
    show_id: int,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Reopen a closed show, returning it to published status (promotions staff only)."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    from app.pass_giveaway.services.alternate_service import AlternateService

    was_held = ShowService.get_show(db, show_id).close_notifications_held
    show = ShowService.reopen_show(db, show_id)
    AlternateService.restore_on_reopen(db, show, notify_restored=not was_held)
    _LA = ZoneInfo("America/Los_Angeles")
    if show.auto_close and show.planned_close_date and show.planned_close_time:
        close_dt = datetime.combine(
            show.planned_close_date, show.planned_close_time, tzinfo=_LA
        )
        if close_dt > datetime.now(_LA):
            schedule_auto_close_job(show.id, close_dt)

    # Re-schedule lottery job if the window hasn't expired
    lottery_deadline = LotteryService.get_lottery_deadline(show)
    if lottery_deadline and lottery_deadline > datetime.now(timezone.utc):
        schedule_lottery_job(show.id, lottery_deadline)

    audit_service.log_event(
        db,
        event_type="show_reopened",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="show",
        entity_id=show.id,
        details={"event_name": show.event_name},
    )
    return _build_show_response(show)


@router.delete("/{show_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_show(
    show_id: int,
    promotions: Staff = Depends(get_promotions_staff),
    db: Session = Depends(get_db),
):
    """Soft-delete a show by marking its status as 'deleted' (promotions staff only)."""
    from app.pass_giveaway.services.alternate_service import AlternateService

    show = ShowService.get_show(db, show_id)
    event_name = show.event_name
    held_alternates_untold = show.close_notifications_pending
    ShowService.delete_show(db, show_id, actor_email=promotions.email)
    _notify_claimers_of_cancellation(db, show)
    _cancel_pending_lottery_entries(db, show, reason="deleted")
    AlternateService.cancel_on_delete(db, show, notify_expired=held_alternates_untold)
    show.close_notifications_held = False
    db.commit()
    unschedule_auto_close_job(show_id)
    unschedule_lottery_job(show_id)
    audit_service.log_event(
        db,
        event_type="show_deleted",
        area=PASS_GIVEAWAY_AREA,
        actor_email=promotions.email,
        actor_role="promotions",
        entity_type="show",
        entity_id=show_id,
        details={"event_name": event_name},
    )


@router.post("/{show_id}/undelete", response_model=ShowResponse)
def undelete_show(
    show_id: int,
    admin: Staff = Depends(get_site_or_promotions_admin),
    db: Session = Depends(get_db),
):
    """Restore a soft-deleted show to draft status (site and promotions admins only)."""
    show = ShowService.undelete_show(db, show_id)
    audit_service.log_event(
        db,
        event_type="show_undeleted",
        area=PASS_GIVEAWAY_AREA,
        actor_email=admin.email,
        actor_role=determine_user_role(db, admin.email),
        entity_type="show",
        entity_id=show.id,
        details={"event_name": show.event_name},
    )
    return _build_show_response(show)


@router.post("/{show_id}/attempt", response_model=ShowAttemptResponse)
def record_show_attempt(
    show_id: int,
    body: AttemptRequest,
    dj_access: bool = Depends(check_dj_giveaway_access),
    dj: DjTracking | None = Depends(dj_tracking),
    identity: OnAirIdentity | None = Depends(dj_identity),
    db: Session = Depends(get_db),
):
    """
    Record a failed giveaway attempt for a show.

    Requires DJ studio network access (or, in staging, Sublist DJ staff or
    impersonating the DJ studio network). Promotions staff elsewhere see the
    DJ giveaway page view only and cannot record a real attempt.
    """
    attempt = ShowService.record_attempt(db, show_id, identity)
    persona_id, specialty_show_id = credit(identity)
    audit_service.log_event(
        db,
        event_type="giveaway_attempted",
        area=PASS_GIVEAWAY_AREA,
        actor_role="dj",
        entity_type="show",
        entity_id=show_id,
        details={
            "dj": identity_label(identity) or None,
            "persona_id": persona_id,
            "specialty_show_id": specialty_show_id,
            "event_name": attempt.show.event_name,
        },
    )
    record_visit_outcome(db, dj, body.visit_id, show_id, "tried", identity)
    return ShowAttemptResponse.model_validate(attempt)
