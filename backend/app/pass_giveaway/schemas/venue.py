"""Pydantic schemas for Venue API."""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, ConfigDict
from app.models.venue import venue_sort_key
from app.pass_giveaway.schemas.promoter import EmailAddressRequirement, PromoterResponse

# Whether a show's venue is wheelchair accessible, "unknown" when nobody has
# found out
WheelchairAccessible = Literal["yes", "no", "unknown"]

# Shows at a movie theater have a movie rating instead of an age restriction
VenueType = Literal["music", "movie_theater"]
AgeRestriction = Literal["all_ages", "18+", "21+"]
# "NR" is Not Rated
MovieRating = Literal["G", "PG", "PG-13", "R", "NC-17", "NR"]

# Rare: days from the on-air show to the staff show, for venues that give staff
# passes for a different night. 0 means the same night, which is the same as
# no offset, so it's stored as None.
StaffPassDayOffset = Annotated[
    int | None, Field(ge=-30, le=30), AfterValidator(lambda v: v or None)
]


# Staff passes above or below one per pass pair that new shows at a venue
# start with. A show has 1-5 pass pairs and 0-15 staff passes, so this range
# always fits; the show form keeps a show's staff passes from going below 0.
DefaultStaffPassAdjustment = Annotated[int, Field(ge=-5, le=10)]


class VenueContactCreate(BaseModel):
    name: str | None = None
    title: str | None = None
    email: str | None = None
    phone: str | None = None


class VenueOwnerInfo(BaseModel):
    """A KALX promotions rep who owns the venue, for display."""

    email: str
    name: str | None = None
    phone: str | None = None


class VenueContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None = None
    title: str | None = None
    email: str | None = None
    phone: str | None = None


class VenueRef(BaseModel):
    """Another venue, by ID and name."""

    id: int
    name: str


class VenueCreate(BaseModel):
    """Schema for creating a new venue."""

    name: str = Field(
        ..., min_length=1, max_length=200, description="Venue name (must be unique)"
    )
    address: str = Field(
        ..., min_length=1, max_length=500, description="Venue postal address"
    )
    show_sourcing_instructions: str | None = None
    pass_call_instructions: str | None = None
    win_frequency_days: int | None = None
    # Share another venue's win frequency limit (be its child), for venues owned
    # by the same company. Not a room inside a venue; nothing else is inherited.
    parent_venue_id: int | None = None
    venue_type: VenueType = "music"
    default_wheelchair_accessible: WheelchairAccessible | None = None
    default_age_restriction: str | None = None
    default_movie_rating: MovieRating | None = None
    default_num_pass_pairs: int | None = None
    default_staff_pass_adjustment: DefaultStaffPassAdjustment = 0
    requires_phone_number: bool = False
    email_address_requirement: EmailAddressRequirement = "none"
    staff_guest_requires_name: bool = False
    hold_close_notifications: bool = False
    track_pass_call_in: bool = False
    expects_band_tags: bool = True
    default_lottery_enabled: bool = False
    default_lottery_window_hours: int = 24
    default_dj_preassign_prohibition_days: int | None = None
    default_close_hours_before_show: int | None = None
    staff_pass_day_offset: StaffPassDayOffset = None
    default_on_air_description: str | None = Field(None, max_length=2000)
    default_caller_special_instructions: str | None = Field(None, max_length=1000)
    default_staff_instructions: str | None = Field(None, max_length=2000)
    promoter_id: int | None = Field(
        None, description="Default promoter for shows at this venue"
    )
    shows_have_external_promoter: bool = False
    show_name_with_logo: bool = False
    owner_emails: list[str] = Field(default_factory=list)
    # Site admins only
    contacts_restricted: bool = False
    contacts: list[VenueContactCreate] = Field(default_factory=list)


class VenueUpdate(BaseModel):
    """Schema for updating an existing venue."""

    name: str | None = Field(None, min_length=1, max_length=200)
    address: str | None = Field(None, min_length=1, max_length=500)
    show_sourcing_instructions: str | None = None
    pass_call_instructions: str | None = None
    win_frequency_days: int | None = None
    # See VenueCreate.parent_venue_id: shared win frequency limits only
    parent_venue_id: int | None = None
    venue_type: VenueType | None = None
    default_wheelchair_accessible: WheelchairAccessible | None = None
    default_age_restriction: str | None = None
    default_movie_rating: MovieRating | None = None
    default_num_pass_pairs: int | None = None
    default_staff_pass_adjustment: DefaultStaffPassAdjustment | None = None
    requires_phone_number: bool | None = None
    email_address_requirement: EmailAddressRequirement | None = None
    staff_guest_requires_name: bool | None = None
    hold_close_notifications: bool | None = None
    track_pass_call_in: bool | None = None
    expects_band_tags: bool | None = None
    default_lottery_enabled: bool | None = None
    default_lottery_window_hours: int | None = None
    default_dj_preassign_prohibition_days: int | None = None
    default_close_hours_before_show: int | None = None
    staff_pass_day_offset: StaffPassDayOffset = None
    default_on_air_description: str | None = Field(None, max_length=2000)
    default_caller_special_instructions: str | None = Field(None, max_length=1000)
    default_staff_instructions: str | None = Field(None, max_length=2000)
    promoter_id: int | None = None
    shows_have_external_promoter: bool | None = None
    show_name_with_logo: bool | None = None
    owner_emails: list[str] | None = None
    # Site admins only
    contacts_restricted: bool | None = None
    contacts: list[VenueContactCreate] | None = None


class VenueResponse(BaseModel):
    """Schema for venue response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str
    show_sourcing_instructions: str | None = None
    pass_call_instructions: str | None = None
    win_frequency_days: int | None = None
    # The venue whose win frequency limit this venue shares, if any (venues
    # owned by the same company; not a room inside a venue)
    parent_venue_id: int | None = None
    parent_venue_name: str | None = None
    # The venues that share this venue's limit
    children: list[VenueRef] = Field(default_factory=list)
    # The limit that applies to this venue's shows: the parent's, or its own
    effective_win_frequency_days: int | None = None
    # The other venues that limit applies to, when there is a limit
    win_frequency_shared_with: list[str] = Field(default_factory=list)
    venue_type: VenueType = "music"
    default_wheelchair_accessible: WheelchairAccessible | None = None
    default_age_restriction: str | None = None
    default_movie_rating: MovieRating | None = None
    default_num_pass_pairs: int | None = None
    default_staff_pass_adjustment: int = 0
    requires_phone_number: bool = False
    email_address_requirement: EmailAddressRequirement = "none"
    # Derived from email_address_requirement: DJs must collect on-air winners' emails
    requires_email_address: bool = False
    staff_guest_requires_name: bool = False
    hold_close_notifications: bool = False
    track_pass_call_in: bool = False
    expects_band_tags: bool = True
    default_lottery_enabled: bool = False
    default_lottery_window_hours: int = 24
    default_dj_preassign_prohibition_days: int | None = None
    default_close_hours_before_show: int | None = None
    staff_pass_day_offset: int | None = None
    default_on_air_description: str | None = None
    default_caller_special_instructions: str | None = None
    default_staff_instructions: str | None = None
    has_logo: bool = False
    show_name_with_logo: bool = False
    deleted: bool = False
    promoter_id: int | None = None
    promoter: PromoterResponse | None = None
    shows_have_external_promoter: bool = False
    owner_emails: list[str] = Field(default_factory=list)
    # The owners are the venue's KALX promotions reps
    owner_details: list[VenueOwnerInfo] = Field(default_factory=list)
    # Only site admins and the owners (reps) can see restricted contacts.
    # contacts_hidden is set, and contacts emptied, for everyone else by
    # GuestRedactingRoute (see app/pass_giveaway/contacts_visibility.py).
    contacts_restricted: bool = False
    contacts_hidden: bool = False
    contacts: list[VenueContactResponse] = Field(default_factory=list)

    @classmethod
    def from_orm_venue(cls, venue):
        return cls(
            id=venue.id,
            name=venue.name,
            address=venue.address,
            show_sourcing_instructions=venue.show_sourcing_instructions,
            pass_call_instructions=venue.pass_call_instructions,
            win_frequency_days=venue.win_frequency_days,
            parent_venue_id=venue.parent_venue_id,
            parent_venue_name=venue.parent.name if venue.parent else None,
            children=[
                VenueRef(id=c.id, name=c.name)
                for c in sorted(venue.children, key=lambda c: venue_sort_key(c.name))
            ],
            effective_win_frequency_days=venue.effective_win_frequency_days,
            win_frequency_shared_with=(
                venue.sister_venue_names if venue.effective_win_frequency_days else []
            ),
            venue_type=venue.venue_type,
            default_wheelchair_accessible=venue.default_wheelchair_accessible,
            default_age_restriction=venue.default_age_restriction,
            default_movie_rating=venue.default_movie_rating,
            default_num_pass_pairs=venue.default_num_pass_pairs,
            default_staff_pass_adjustment=venue.default_staff_pass_adjustment or 0,
            requires_phone_number=venue.requires_phone_number,
            email_address_requirement=venue.email_address_requirement,
            requires_email_address=venue.requires_email_address,
            staff_guest_requires_name=venue.staff_guest_requires_name,
            hold_close_notifications=venue.hold_close_notifications,
            track_pass_call_in=venue.track_pass_call_in,
            expects_band_tags=venue.expects_band_tags,
            default_lottery_enabled=venue.default_lottery_enabled,
            default_lottery_window_hours=venue.default_lottery_window_hours,
            default_dj_preassign_prohibition_days=(
                venue.default_dj_preassign_prohibition_days
            ),
            default_close_hours_before_show=venue.default_close_hours_before_show,
            staff_pass_day_offset=venue.staff_pass_day_offset,
            default_on_air_description=venue.default_on_air_description,
            default_caller_special_instructions=venue.default_caller_special_instructions,
            default_staff_instructions=venue.default_staff_instructions,
            has_logo=bool(venue.logo_filename),
            show_name_with_logo=venue.show_name_with_logo,
            promoter_id=venue.promoter_id,
            promoter=(
                PromoterResponse.from_orm_promoter(venue.promoter)
                if venue.promoter
                else None
            ),
            shows_have_external_promoter=venue.shows_have_external_promoter,
            owner_emails=[o.promotions_staff_email for o in venue.owners],
            owner_details=[
                VenueOwnerInfo(
                    email=o.staff.email,
                    name=o.staff.name,
                    phone=o.staff.phone or None,
                )
                for o in venue.owners
                if o.staff
            ],
            contacts_restricted=venue.contacts_restricted,
            contacts=[VenueContactResponse.model_validate(c) for c in venue.contacts],
        )
