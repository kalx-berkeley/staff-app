"""Pydantic schemas for Promoter API."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, ConfigDict

# Which winners' email addresses the guest list needs: none, staff claimants
# only, or every winner (DJs then collect one from each on-air winner)
EmailAddressRequirement = Literal["none", "staff_passes", "all"]


# The win frequency limit and new show defaults a promoter can set. Each is
# optional: None uses the venue's. The ranges match the venue form's and the
# show form's.
PositiveDays = Annotated[int | None, Field(ge=1)]
DefaultNumPassPairs = Annotated[int | None, Field(ge=1, le=5)]
# See schemas/venue.py DefaultStaffPassAdjustment
DefaultStaffPassAdjustment = Annotated[int | None, Field(ge=-5, le=10)]
LotteryWindowHours = Annotated[int | None, Field(ge=1, le=168)]
PositiveHours = Annotated[int | None, Field(ge=1)]

# Fields set on PromoterUpdate (even to None) replace the stored value
PROMOTER_DEFAULT_FIELDS = (
    "win_frequency_days",
    "default_num_pass_pairs",
    "default_staff_pass_adjustment",
    "default_on_air_description",
    "default_caller_special_instructions",
    "default_staff_instructions",
    "default_lottery_enabled",
    "default_lottery_window_hours",
    "default_dj_preassign_prohibition_days",
    "default_close_hours_before_show",
)


class PromoterDefaults(BaseModel):
    """A promoter's win frequency limit and new show defaults.

    Each, when set, replaces the venue's for shows with this promoter. The
    defaults only pre-fill the show form for a new show.
    """

    win_frequency_days: PositiveDays = None
    default_num_pass_pairs: DefaultNumPassPairs = None
    default_staff_pass_adjustment: DefaultStaffPassAdjustment = None
    default_on_air_description: str | None = Field(None, max_length=2000)
    default_caller_special_instructions: str | None = Field(None, max_length=1000)
    default_staff_instructions: str | None = Field(None, max_length=2000)
    # True or False replaces the venue's lottery default; None uses it
    default_lottery_enabled: bool | None = None
    # Only used when default_lottery_enabled is True
    default_lottery_window_hours: LotteryWindowHours = None
    default_dj_preassign_prohibition_days: PositiveDays = None
    default_close_hours_before_show: PositiveHours = None


class PromoterContactCreate(BaseModel):
    name: str | None = None
    title: str | None = None
    email: str | None = None
    phone: str | None = None


class PromoterContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None = None
    title: str | None = None
    email: str | None = None
    phone: str | None = None


class PromoterCreate(PromoterDefaults):
    """Schema for creating a new promoter."""

    name: str = Field(
        ..., min_length=1, max_length=200, description="Promoter name (must be unique)"
    )
    show_sourcing_instructions: str | None = None
    pass_call_instructions: str | None = None
    requires_phone_number: bool = False
    email_address_requirement: EmailAddressRequirement = "none"
    staff_guest_requires_name: bool = False
    hold_close_notifications: bool = False
    track_pass_call_in: bool = False
    expects_band_tags: bool = True
    owner_emails: list[str] = Field(default_factory=list)
    # Site admins only
    contacts_restricted: bool = False
    contacts: list[PromoterContactCreate] = Field(default_factory=list)


class PromoterUpdate(PromoterDefaults):
    """Schema for updating an existing promoter."""

    name: str | None = Field(None, min_length=1, max_length=200)
    show_sourcing_instructions: str | None = None
    pass_call_instructions: str | None = None
    requires_phone_number: bool | None = None
    email_address_requirement: EmailAddressRequirement | None = None
    staff_guest_requires_name: bool | None = None
    hold_close_notifications: bool | None = None
    track_pass_call_in: bool | None = None
    expects_band_tags: bool | None = None
    owner_emails: list[str] | None = None
    # Site admins only
    contacts_restricted: bool | None = None
    contacts: list[PromoterContactCreate] | None = None


class PromoterResponse(PromoterDefaults):
    """Schema for promoter response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    show_sourcing_instructions: str | None = None
    pass_call_instructions: str | None = None
    requires_phone_number: bool = False
    email_address_requirement: EmailAddressRequirement = "none"
    # Derived from email_address_requirement: DJs must collect on-air winners' emails
    requires_email_address: bool = False
    staff_guest_requires_name: bool = False
    hold_close_notifications: bool = False
    track_pass_call_in: bool = False
    expects_band_tags: bool = True
    deleted: bool = False
    owner_emails: list[str] = Field(default_factory=list)
    # Only site admins and the owners (reps) can see restricted contacts.
    # contacts_hidden is set, and contacts emptied, for everyone else by
    # GuestRedactingRoute (see app/pass_giveaway/contacts_visibility.py).
    contacts_restricted: bool = False
    contacts_hidden: bool = False
    contacts: list[PromoterContactResponse] = Field(default_factory=list)

    @classmethod
    def from_orm_promoter(cls, promoter):
        return cls(
            id=promoter.id,
            name=promoter.name,
            show_sourcing_instructions=promoter.show_sourcing_instructions,
            pass_call_instructions=promoter.pass_call_instructions,
            requires_phone_number=promoter.requires_phone_number,
            email_address_requirement=promoter.email_address_requirement,
            requires_email_address=promoter.requires_email_address,
            staff_guest_requires_name=promoter.staff_guest_requires_name,
            hold_close_notifications=promoter.hold_close_notifications,
            track_pass_call_in=promoter.track_pass_call_in,
            expects_band_tags=promoter.expects_band_tags,
            **{f: getattr(promoter, f) for f in PROMOTER_DEFAULT_FIELDS},
            deleted=promoter.deleted,
            owner_emails=[o.promotions_staff_email for o in promoter.owners],
            contacts_restricted=promoter.contacts_restricted,
            contacts=[PromoterContactResponse.model_validate(c) for c in promoter.contacts],
        )
