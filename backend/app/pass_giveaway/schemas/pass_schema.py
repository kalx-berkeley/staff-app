"""Pydantic schemas for Pass API."""

from datetime import date
from typing import Literal
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

from app.common.schemas.types import UtcDatetime
from app.models.guest_fallback import GuestFallback
from app.pass_giveaway.schemas.guest_fallback import GuestFallbackChoice
from app.pass_giveaway.services.age_check import AgeCheck


class WinnerReleaseData(BaseModel):
    """Schema for releasing a pass winner back to available."""

    reason: str = Field(
        ..., min_length=1, max_length=2000, description="Reason for releasing the passes"
    )
    releasing_name: str | None = Field(
        None,
        max_length=100,
        description="Name of person releasing (required when not authenticated)",
    )
    releasing_email: str | None = Field(
        None,
        max_length=200,
        description="Email of person releasing (required when not authenticated)",
    )


class GiveawayData(BaseModel):
    """Schema for recording a pass giveaway."""

    recipient_name: str = Field(
        ..., min_length=1, max_length=100, description="Winner's name"
    )
    recipient_phone: str = Field(
        ..., min_length=1, max_length=20, description="Winner's phone number"
    )
    recipient_email: str | None = Field(
        None, max_length=200, description="Winner's email address (required by some venues)"
    )
    # Who gave the passes away comes from the Spinitron schedule
    # (`on_air_identity.dj_identity`)
    visit_id: str | None = Field(
        None, max_length=64, description="The giveaway page visit, for KALX Staff Analytics"
    )
    # Caller ID (decision 18 of docs/pass-giveaway/specs/caller-id/plan.md)
    called_from: str | None = Field(
        None, max_length=20, description="The number the winner called the studio from"
    )
    called_on_line: int | None = Field(
        None, ge=1, le=9, description="The studio phone line the winner called"
    )
    filled_from_caller_id: bool | None = Field(
        None, description="Whether the phone was filled in from the recent calls"
    )


class WinnerUpdateData(BaseModel):
    """Schema for the on-air DJ correcting a pass pair winner's details."""

    recipient_name: str = Field(
        ..., min_length=1, max_length=100, description="Winner's name"
    )
    recipient_phone: str = Field(
        ..., min_length=1, max_length=20, description="Winner's phone number"
    )
    recipient_email: str | None = Field(
        None,
        max_length=200,
        description=(
            "Winner's email address; blank clears it (refused when the venue requires one)"
        ),
    )
    # Only who is on air (`on_air_identity.dj_identity`) may edit their own
    # giveaway


class IdentityChoice(BaseModel):
    """A persona or a specialty show, exactly one of the two."""

    persona_id: int | None = Field(None, description="A Spinitron persona ID")
    specialty_show_id: int | None = Field(
        None, description="A Specialty Music Show or Talk & Info Show ID"
    )

    @model_validator(mode="after")
    def _one_identity(self):
        if (self.persona_id is None) == (self.specialty_show_id is None):
            raise ValueError("Pick a DJ persona or a show")
        return self


class PreassignmentData(IdentityChoice):
    """
    Schema for promotions pre-assigning a pass pair to a persona (linked to a
    current staff member) or a specialty show.
    """

    assignment_date: date = Field(..., description="Date for the assignment")


class Identity(BaseModel):
    """A persona or a specialty show, as offered by a picker."""

    name: str
    # "persona", or the show's category
    kind: Literal["persona", "music", "talk"]
    persona_id: int | None = None
    specialty_show_id: int | None = None
    # Personas: the staff member who holds it
    staff_name: str | None = None


class MyIdentity(Identity):
    """One of the signed-in staff member's identities, with its schedule."""

    # False when the schedule wasn't asked for or Spinitron is down, so empty
    # dates don't mean it's never on air
    schedule_known: bool = True
    # Days (YYYY-MM-DD) in the next ~8 weeks it's on air and can be reserved for
    dates: list[str] = Field(default_factory=list)
    # Personas only: days it hosts a Talk & Info Show instead, by show name
    talk_show_dates: dict[str, str] = Field(default_factory=dict)


class IdentitySchedule(BaseModel):
    """When a persona or show is on air in the next ~8 weeks."""

    dates: list[str] = Field(default_factory=list)
    # Personas only: days it hosts a Talk & Info Show instead, by show name
    talk_show_dates: dict[str, str] = Field(default_factory=dict)


class SelfPreassignmentData(BaseModel):
    """
    Schema for a Sublist DJ pre-assigning a pass pair to themselves or a specialty show.
    """

    assignment_date: date = Field(..., description="Date for the assignment")
    specialty_show_id: int | None = Field(
        None,
        description=(
            "Optional specialty show ID to reserve for. The DJ must be a member of this"
            " show."
        ),
    )
    persona_id: int | None = Field(
        None,
        description=(
            "Which of your DJ personas to reserve for, when not reserving for a show."
            " Defaults to your first."
        ),
    )


class DjSuggestion(BaseModel):
    """Schema for a suggested persona or specialty show to pre-assign a pass pair to."""

    name: str
    persona_id: int | None = None
    specialty_show_id: int | None = None
    # A Specialty Music Show or Talk & Info Show rather than a DJ
    is_specialty: bool = False
    # "music" or "talk" when is_specialty
    specialty_category: Literal["music", "talk"] | None = None
    matched_genres: list[str] = Field(default_factory=list)
    # Genre suggestions only: set when the DJ's leave of absence covers the show
    on_leave: bool = False
    loa_start: date | None = None
    loa_end: date | None = None


class DjLeave(BaseModel):
    """A DJ's current or upcoming leave of absence; either date may be None."""

    loa_start: date | None = None
    loa_end: date | None = None


class ClaimData(BaseModel):
    """Schema for claiming a staff pass, optionally with a +1 guest."""

    has_guest: bool = Field(False, description="Claim a second pass as a guest hold")
    guest_name: str | None = Field(
        None, max_length=100, description="Guest's name (required by some venues)"
    )
    guest_fallback: GuestFallbackChoice = Field(
        GuestFallback.ATTEND_ALONE,
        description="What happens if the guest cannot attend",
    )


class GuestAddData(BaseModel):
    """Schema for adding a +1 guest to a claimed staff pass."""

    guest_name: str | None = Field(
        None, max_length=100, description="Guest's name (required by some venues)"
    )
    guest_fallback: GuestFallbackChoice = Field(
        GuestFallback.ATTEND_ALONE,
        description="What happens if the guest cannot attend",
    )


class GuestNameData(BaseModel):
    """Schema for correcting a +1 guest's name."""

    guest_name: str | None = Field(None, max_length=100)


class TablerAssignData(BaseModel):
    """Schema for promotions giving a staff member a tabler pass."""

    staff_id: int


class PassResponse(BaseModel):
    """Schema for pass_item response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    show_id: int
    pass_type: str  # "pair", "staff" or "tabler"
    status: str  # "available", "given_away", "claimed"

    # For pass pairs given away on-air
    recipient_name: str | None = None
    recipient_phone: str | None = None
    recipient_email: str | None = None
    # Who the giveaway is credited to, by the persona's or show's current
    # name ("Unattributed" when no one was on air)
    given_away_by_dj: str | None = Field(
        None, validation_alias=AliasChoices("given_away_by", "given_away_by_dj")
    )
    given_away_persona_id: int | None = None
    given_away_specialty_show_id: int | None = None
    given_away_at: UtcDatetime | None = None

    # For staff passes claimed
    staff_id: int | None = None
    staff_name: str | None = None
    staff_phone: str | None = None
    staff_email: str | None = None
    claimed_at: UtcDatetime | None = None
    # Set when the claimant's leave of absence covers the whole show (their own
    # pass only, not a guest hold); the dates may be None for a one-sided leave.
    staff_on_leave: bool = False
    staff_loa_start: date | None = None
    staff_loa_end: date | None = None
    # Set only in the response to promotions assigning a tabler pass: whether
    # the staff member might be under 21 on the date of a 21+ show
    # (app/pass_giveaway/services/age_check.py). Never the birth year.
    staff_age_check: AgeCheck | None = None

    # Staff +1 guest fields
    has_guest: bool = False
    guest_name: str | None = None
    guest_fallback: str = GuestFallback.ATTEND_ALONE
    guest_of_pass_id: int | None = None
    # The guest has no pass and is on the alternate list, at this position.
    guest_waiting: bool = False
    guest_position: int | None = None

    # For pre-assigned pairs: the persona's or show's current name
    preassigned_dj: str | None = Field(
        None, validation_alias=AliasChoices("preassigned_to", "preassigned_dj")
    )
    preassigned_persona_id: int | None = None
    preassigned_date: date | None = None
    preassigned_by_staff_id: int | None = None
    preassigned_specialty_show_id: int | None = None
    preassigned_specialty_show_name: str | None = None

    # Show details (populated via relationship)
    show_event_name: str | None = None
    show_date: date | None = None
    show_venue_name: str | None = None
    show_status: str | None = None

    created_at: UtcDatetime
    updated_at: UtcDatetime
