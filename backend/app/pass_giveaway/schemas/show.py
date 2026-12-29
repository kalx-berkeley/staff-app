"""Pydantic schemas for Show API."""

from datetime import date, time
from typing import Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from app.common.schemas.types import UtcDatetime
from app.pass_giveaway.schemas.lottery import LotteryEntryResponse
from app.pass_giveaway.schemas.promoter import EmailAddressRequirement
from app.pass_giveaway.schemas.venue import (
    AgeRestriction,
    MovieRating,
    VenueType,
    WheelchairAccessible,
)

# The most staff passes a show can have
MAX_STAFF_PASSES = 15


def check_pass_counts(num_pass_pairs: int, staff_pass_adjustment: int) -> None:
    """Raise ValueError unless a show's pass counts are allowed.

    A show needs at least one pass, of either kind. A show with no pass pairs
    is the staff half of a show whose venue gives staff passes for another
    date (see ShowSplitCreate).
    """
    staff_total = num_pass_pairs + staff_pass_adjustment
    if staff_total < 0:
        raise ValueError("A show can't have fewer than 0 staff passes")
    if staff_total > MAX_STAFF_PASSES:
        raise ValueError(f"A show can't have more than {MAX_STAFF_PASSES} staff passes")
    if num_pass_pairs == 0 and staff_total == 0:
        raise ValueError("A show needs at least one pass pair or staff pass")


class ShowBandCreate(BaseModel):
    """Schema for creating or updating a band annotation on a show."""

    musicbrainz_id: str | None = Field(
        None,
        description=(
            "MusicBrainz Artist MBID (UUID), or null if the artist has no MusicBrainz entry"
        ),
    )
    band_name: str = Field(
        ..., min_length=1, max_length=300, description="Canonical artist name"
    )
    start_pos: int = Field(..., ge=0, description="Start character position in event_name")
    end_pos: int = Field(..., ge=1, description="End character position in event_name")
    artist_type: str | None = None
    artist_country: str | None = None
    artist_disambiguation: str | None = None
    artist_tags: list[str] | None = None


class ShowBandResponse(BaseModel):
    """Schema for a band annotation on a show."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    show_id: int
    musicbrainz_id: str | None
    band_name: str
    start_pos: int
    end_pos: int
    artist_type: str | None
    artist_country: str | None
    artist_disambiguation: str | None
    artist_tags: list[str] | None


class EnteredOnAirWinner(BaseModel):
    """An on-air winner a promotions rep enters on the show form."""

    recipient_name: str = Field(..., min_length=1, max_length=100)
    recipient_phone: str = Field(..., min_length=1, max_length=20)
    recipient_email: str | None = Field(None, max_length=200)
    # Who it's credited to, from the promotions picker: a persona of a current
    # staff member or a current show; neither leaves it unattributed
    persona_id: int | None = None
    specialty_show_id: int | None = None


class EnteredStaffWinner(BaseModel):
    """A staff member a promotions rep gives a staff pass on the show form."""

    staff_id: int
    has_guest: bool = False
    guest_name: str | None = Field(None, max_length=200)


class ShowCreate(BaseModel):
    """Schema for creating a new show."""

    event_name: str = Field(..., min_length=1, max_length=200, description="Event name")
    genre: list[str] | None = Field(None, description="Music genres")
    venue_id: int = Field(..., gt=0, description="Reference to existing venue")
    promoter_id: int | None = Field(
        None, description="Promoter for this show; overrides the venue's default promoter"
    )
    show_date: date = Field(
        ..., description="Date of the show (or end date for multi-day shows)"
    )
    show_time: time | None = Field(
        None, description="Time of the show (omit for multi-day shows)"
    )
    show_start_date: date | None = Field(None, description="Start date for multi-day shows")
    on_air_description: str | None = Field(
        None, max_length=2000, description="On-air description of the show"
    )
    caller_special_instructions: str | None = Field(
        None, max_length=1000, description="Caller special instructions for the show"
    )
    staff_instructions: str | None = Field(
        None,
        max_length=2000,
        description="Instructions shown only to staff, never in the DJ view",
    )
    age_restriction: AgeRestriction | None = Field(
        None, description="Age restriction (required for shows at music venues)"
    )
    movie_rating: MovieRating | None = Field(
        None, description="Movie rating (required for shows at movie theaters)"
    )
    wheelchair_accessible: WheelchairAccessible = Field(
        ..., description="Whether the venue is wheelchair accessible: yes, no or unknown"
    )
    num_pass_pairs: int = Field(
        ...,
        ge=0,
        le=5,
        description="Number of pass pairs (0-5; 0 only for a show with staff passes)",
    )
    staff_pass_adjustment: int = Field(
        0,
        ge=-5,
        le=MAX_STAFF_PASSES,
        description=(
            "Staff passes above or below one per pass pair (-5 to 15), for a show"
            f" with 0 to {MAX_STAFF_PASSES} staff passes"
        ),
    )
    planned_close_date: date | None = Field(None, description="Date to close the show")
    planned_close_time: time | None = Field(
        None, description="Time to close the show (Pacific)"
    )
    auto_close: bool = Field(
        False, description="Automatically close show at planned close time"
    )
    co_announce: bool = Field(False, description="Whether this is a Co-Announce show")
    num_tabler_passes: int | None = Field(
        None,
        ge=0,
        le=15,
        description=(
            "Staff passes set aside as tabler passes for Publicity at the KALX"
            " Co-Announce Table (co-announce shows only; defaults to 2)"
        ),
    )
    tabler_open_days: int | None = Field(
        None,
        ge=0,
        description=(
            "Days before the planned close that the tabler passes open to all Staffers,"
            " not only Publicity (co-announce shows; defaults to 7, or fewer"
            " when the close is nearer)"
        ),
    )
    students_only_tablers: bool = Field(
        False,
        description=(
            'Only students (Airtable Status "Student") can hold the tabler passes'
            " (co-announce shows with tabler passes only)"
        ),
    )
    lottery_enabled: bool = Field(
        False, description="Enable lottery for staff claims and DJ pre-assignments"
    )
    lottery_window_hours: int = Field(
        24, ge=1, description="Hours after publication during which the lottery is open"
    )
    dj_preassign_prohibition_days: int | None = Field(
        None,
        description="Days before planned close date during which DJs cannot self-assign",
    )
    bands: list[ShowBandCreate] = Field(
        default_factory=list, description="Band annotations"
    )
    on_air_winners: list[EnteredOnAirWinner] = Field(
        default_factory=list,
        description="On-air winners to put on free pass pairs",
    )
    staff_winners: list[EnteredStaffWinner] = Field(
        default_factory=list,
        description="Staff members to give free staff passes",
    )

    @field_validator("genre", mode="before")
    @classmethod
    def normalize_genre_case(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        return [g.lower() for g in v]

    @model_validator(mode="after")
    def validate_time_required_for_single_day(self) -> "ShowCreate":
        if self.show_start_date is None and self.show_time is None:
            raise ValueError("show_time is required when show_start_date is not provided")
        return self

    @model_validator(mode="after")
    def validate_staff_pass_total(self) -> "ShowCreate":
        check_pass_counts(self.num_pass_pairs, self.staff_pass_adjustment)
        return self

    @model_validator(mode="after")
    def validate_tabler_passes(self) -> "ShowCreate":
        tablers = self.num_tabler_passes or 0
        if tablers and not self.co_announce:
            raise ValueError("Only co-announce shows have tabler passes")
        if not self.co_announce:
            if self.students_only_tablers:
                raise ValueError("Only co-announce shows have tabler passes")
            return self
        if self.num_tabler_passes is None:
            # The default of 2, but no more than the show has staff passes
            from app.pass_giveaway.services.tabler_service import DEFAULT_TABLER_PASSES

            tablers = min(
                DEFAULT_TABLER_PASSES, self.num_pass_pairs + self.staff_pass_adjustment
            )
            self.num_tabler_passes = tablers
        staff_total = self.num_pass_pairs + self.staff_pass_adjustment
        winners = len(self.staff_winners) + sum(
            1 for w in self.staff_winners if w.has_guest
        )
        if tablers > staff_total:
            raise ValueError(
                f"A show with {staff_total} staff passes can't have {tablers} tabler"
                " passes. Raise the Staff Pass Adjustment to make room."
            )
        if self.staff_winners and tablers + winners > staff_total:
            raise ValueError(
                "There aren't enough staff passes for the tabler passes and the staff"
                " winners you entered"
            )
        if self.students_only_tablers and not tablers:
            raise ValueError("Only shows with tabler passes can be students only")
        return self

    @model_validator(mode="after")
    def validate_tabler_open_days(self) -> "ShowCreate":
        if not self.co_announce:
            if self.tabler_open_days is None:
                from app.pass_giveaway.services.tabler_service import (
                    DEFAULT_TABLER_OPEN_DAYS,
                )

                self.tabler_open_days = DEFAULT_TABLER_OPEN_DAYS
            return self
        from app.pass_giveaway.services import tabler_service

        if self.planned_close_date is None or self.planned_close_time is None:
            raise ValueError(
                "planned_close_date and planned_close_time are required for a"
                " co-announce show"
            )
        if self.tabler_open_days is None:
            self.tabler_open_days = min(
                tabler_service.DEFAULT_TABLER_OPEN_DAYS,
                tabler_service.max_open_days(self.planned_close_date),
            )
        error = tabler_service.open_days_error(
            self.tabler_open_days, self.planned_close_date
        )
        if error:
            raise ValueError(error)
        return self

    @model_validator(mode="after")
    def validate_auto_close_requires_planned_close(self) -> "ShowCreate":
        if self.auto_close and (
            self.planned_close_date is None or self.planned_close_time is None
        ):
            raise ValueError(
                "planned_close_date and planned_close_time are required when auto_close is"
                " True"
            )
        return self

    @model_validator(mode="after")
    def validate_close_before_show(self) -> "ShowCreate":
        if self.planned_close_date is None:
            return self
        effective_show_date = (
            self.show_start_date if self.show_start_date is not None else self.show_date
        )
        effective_show_time = None if self.show_start_date is not None else self.show_time
        if self.planned_close_date > effective_show_date or (
            self.planned_close_date == effective_show_date
            and (
                effective_show_time is None
                or (
                    self.planned_close_time is not None
                    and self.planned_close_time >= effective_show_time
                )
            )
        ):
            raise ValueError("planned close date/time must be before the show date/time")
        return self


# The ShowSplitCreate fields that only the staff show has
_STAFF_SHOW_FIELDS = {
    "staff_show_date",
    "staff_show_time",
    "staff_planned_close_date",
    "staff_planned_close_time",
}


class ShowSplitCreate(ShowCreate):
    """A new show at a venue that gives staff passes for a different date.

    The fields are the show as the rep entered it, with all its passes, plus
    the staff show's date, time and planned close. It's created as two shows:
    the on-air show with the pass pairs and the staff show with the staff
    passes. See docs/pass-giveaway/specs/staff-passes-another-date/plan.md.
    """

    staff_show_date: date = Field(..., description="Date of the staff show")
    staff_show_time: time = Field(..., description="Time of the staff show")
    staff_planned_close_date: date | None = Field(
        None, description="Date to close the staff show"
    )
    staff_planned_close_time: time | None = Field(
        None, description="Time to close the staff show (Pacific)"
    )

    def _shared_fields(self) -> dict:
        return self.model_dump(exclude=_STAFF_SHOW_FIELDS)

    def on_air_show(self) -> ShowCreate:
        """The show with the pass pairs and no staff passes."""
        return ShowCreate.model_validate(
            self._shared_fields()
            | {
                "staff_pass_adjustment": -self.num_pass_pairs,
                "num_tabler_passes": 0,
                "students_only_tablers": False,
                "staff_winners": [],
            }
        )

    def staff_show(self) -> ShowCreate:
        """The show with the staff passes (and tabler passes) and no pass pairs."""
        return ShowCreate.model_validate(
            self._shared_fields()
            | {
                "show_date": self.staff_show_date,
                "show_time": self.staff_show_time,
                "planned_close_date": self.staff_planned_close_date,
                "planned_close_time": self.staff_planned_close_time,
                "num_pass_pairs": 0,
                "staff_pass_adjustment": self.num_pass_pairs + self.staff_pass_adjustment,
                "on_air_winners": [],
                "dj_preassign_prohibition_days": None,
            }
        )

    @model_validator(mode="after")
    def validate_split(self) -> "ShowSplitCreate":
        if self.show_start_date is not None:
            raise ValueError("Multi-day shows can't be split into two shows")
        if self.num_pass_pairs < 1:
            raise ValueError("The on-air show needs at least one pass pair")
        if self.num_pass_pairs + self.staff_pass_adjustment < 1:
            raise ValueError("The staff show needs at least one staff pass")
        for label, build in (
            ("On-air show", self.on_air_show),
            ("Staff show", self.staff_show),
        ):
            try:
                build()
            except ValidationError as e:
                message = e.errors()[0]["msg"].removeprefix("Value error, ")
                raise ValueError(f"{label}: {message}") from None
        return self


class ShowUpdate(BaseModel):
    """Schema for updating an existing show."""

    event_name: str | None = Field(
        None, min_length=1, max_length=200, description="Event name"
    )
    genre: list[str] | None = Field(None, description="Music genres")
    venue_id: int | None = Field(None, gt=0, description="Reference to existing venue")
    promoter_id: int | None = Field(
        None, description="Promoter for this show; overrides the venue's default promoter"
    )
    show_date: date | None = Field(
        None, description="Date of the show (or end date for multi-day shows)"
    )
    show_time: time | None = Field(
        None, description="Time of the show (omit for multi-day shows)"
    )
    show_start_date: date | None = Field(None, description="Start date for multi-day shows")
    on_air_description: str | None = Field(
        None, max_length=2000, description="On-air description of the show"
    )
    caller_special_instructions: str | None = Field(
        None, max_length=1000, description="Caller special instructions for the show"
    )
    staff_instructions: str | None = Field(
        None,
        max_length=2000,
        description="Instructions shown only to staff, never in the DJ view",
    )
    age_restriction: AgeRestriction | None = Field(
        None, description="Age restriction (for shows at music venues)"
    )
    movie_rating: MovieRating | None = Field(
        None, description="Movie rating (for shows at movie theaters)"
    )
    wheelchair_accessible: WheelchairAccessible | None = Field(
        None, description="Whether the venue is wheelchair accessible: yes, no or unknown"
    )
    num_pass_pairs: int | None = Field(
        None,
        ge=0,
        le=5,
        description="Number of pass pairs (0-5; 0 only for a show with staff passes)",
    )
    staff_pass_adjustment: int | None = Field(
        None,
        ge=-5,
        le=MAX_STAFF_PASSES,
        description=(
            "Staff passes above or below one per pass pair (-5 to 15), for a show"
            f" with 0 to {MAX_STAFF_PASSES} staff passes"
        ),
    )
    planned_close_date: date | None = Field(None, description="Date to close the show")
    planned_close_time: time | None = Field(
        None, description="Time to close the show (Pacific)"
    )
    auto_close: bool | None = Field(
        None, description="Automatically close show at planned close time"
    )
    co_announce: bool | None = Field(None, description="Whether this is a Co-Announce show")
    num_tabler_passes: int | None = Field(
        None,
        ge=0,
        le=15,
        description=(
            "Staff passes set aside as tabler passes for Publicity at the KALX"
            " Co-Announce Table (co-announce shows only)"
        ),
    )
    tabler_open_days: int | None = Field(
        None,
        ge=0,
        description=(
            "Days before the planned close that the tabler passes open to all Staffers,"
            " not only Publicity (co-announce shows). Limited to the days until"
            " the close, checked only when it or the close changes"
        ),
    )
    students_only_tablers: bool | None = Field(
        None,
        description=(
            'Only students (Airtable Status "Student") can hold the tabler passes'
            " (co-announce shows with tabler passes only). Turning it on releases"
            " tabler passes held by others, which needs confirm_release_tablers"
        ),
    )
    confirm_release_tablers: bool = Field(
        False,
        description=(
            "Confirms a save that releases claimed tabler passes; without it, such a"
            " save is refused with a 409 listing the tablers"
        ),
    )
    lottery_enabled: bool | None = Field(
        None, description="Enable lottery for staff claims and DJ pre-assignments"
    )
    lottery_window_hours: int | None = Field(
        None, ge=1, description="Hours after publication during which the lottery is open"
    )
    dj_preassign_prohibition_days: int | None = Field(
        None,
        description="Days before planned close date during which DJs cannot self-assign",
    )
    bands: list[ShowBandCreate] | None = Field(
        None, description="Replace band list; omit to leave unchanged"
    )
    on_air_winners: list[EnteredOnAirWinner] = Field(
        default_factory=list,
        description="On-air winners to put on free pass pairs",
    )
    staff_winners: list[EnteredStaffWinner] = Field(
        default_factory=list,
        description="Staff members to give free staff passes",
    )

    @field_validator("genre", mode="before")
    @classmethod
    def normalize_genre_case(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        return [g.lower() for g in v]


class AffectedStaffMember(BaseModel):
    """A staff member who lost a claimed pass due to a pass count reduction."""

    name: str
    phone: str | None
    email: str | None


class PassAdjustmentResult(BaseModel):
    """Result of a pass count adjustment, listing affected DJs and staff."""

    affected_djs: list[str]
    affected_staff: list[AffectedStaffMember]


class ShowAttemptResponse(BaseModel):
    """Schema for a failed pass giveaway attempt."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    # Who was on air, by current name ("Unattributed" for no one)
    dj_name: str = Field(validation_alias=AliasChoices("credited_name", "dj_name"))
    attempted_at: UtcDatetime


class DescriptionAnalysisRequest(BaseModel):
    """Schema for requesting a value-neutrality check of an on-air description."""

    text: str = Field("", max_length=2000, description="On-air description text to analyze")


class DescriptionFinding(BaseModel):
    """A phrase in an on-air description that may not be value neutral."""

    model_config = ConfigDict(from_attributes=True)

    category: Literal[
        "terminology",
        "call_to_action",
        "comparative",
        "endorsement",
        "hype",
        "emphasis",
        "subjective",
    ]
    severity: Literal["high", "medium", "low"]
    phrase: str
    start: int
    end: int
    message: str
    suggestion: str


class DescriptionAnalysisResponse(BaseModel):
    """Schema for the result of analyzing an on-air description."""

    model_config = ConfigDict(from_attributes=True)

    findings: list[DescriptionFinding]
    sentiment_compound: float = Field(
        ..., description="VADER compound sentiment of the evaluative text, -1 to 1"
    )
    sentiment_positive: float = Field(
        ..., description="Share of the evaluative text scored as positive, 0 to 1"
    )
    reads_promotional: bool = Field(
        ..., description="Whether the description reads as enthusiastic overall"
    )
    summary: str


class FeatureBinMatchResponse(BaseModel):
    """A feature-bin release matched to a show's artist(s), for the feature-bin badge."""

    model_config = ConfigDict(from_attributes=True)

    artist: str
    album: str
    added_date: str | None
    dot: str | None
    media_url: str | None


class KalxLiveAppearanceResponse(BaseModel):
    """A KALX Live! appearance matched to a show's artist(s), for the KALX Live badge."""

    model_config = ConfigDict(from_attributes=True)

    band_name: str
    event_date: date


class GuestListRequirements(BaseModel):
    """The guest list settings of the show's promoter or, with none, its venue."""

    requires_phone_number: bool = False
    email_address_requirement: EmailAddressRequirement = "none"
    # DJs must collect an email address from on-air winners
    requires_email_address: bool = False
    staff_guest_requires_name: bool = False


class PromotionsContact(BaseModel):
    """Contact info for a promotions staff owner of the venue."""

    email: str
    name: str
    phone: str


class TablerResponse(BaseModel):
    """Someone holding a tabler pass for the KALX Co-Announce Table."""

    pass_id: int
    staff_id: int | None
    staff_name: str | None
    claimed_at: UtcDatetime | None = None


class ShowResponse(BaseModel):
    """Schema for show response with nested venue and promotions contacts."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_name: str
    genre: list[str] | None
    venue: "VenueResponse"
    promoter_id: int | None = None
    show_date: date
    show_time: time | None
    show_start_date: date | None
    on_air_description: str | None
    caller_special_instructions: str | None
    staff_instructions: str | None = None
    age_restriction: str | None
    movie_rating: str | None = None
    wheelchair_accessible: str
    num_pass_pairs: int
    staff_pass_adjustment: int = 0
    num_staff_passes: int = Field(
        default=0, description="All staff passes, including the tabler passes"
    )
    num_tabler_passes: int = 0
    available_tabler_count: int = Field(
        default=0, description="Number of unclaimed tabler passes"
    )
    tabler_open_days: int = 7
    students_only_tablers: bool = Field(
        default=False, description="Whether only students can hold the tabler passes"
    )
    tabler_open_to_all_at: UtcDatetime | None = Field(
        default=None,
        description=(
            "When the tabler passes open to all Staffers, not only Publicity"
            " (co-announce shows with a planned close)"
        ),
    )
    tablers: list["TablerResponse"] = Field(
        default_factory=list, description="Who holds the show's tabler passes"
    )
    promotions_contacts: list[PromotionsContact] = Field(
        default_factory=list,
        description="Promotions staff contacts (the show's promoter's or venue's reps)",
    )
    guest_list_requirements: GuestListRequirements = Field(
        default_factory=GuestListRequirements
    )
    status: str
    available_pair_count: int = Field(
        default=0, description="Number of available pass pairs"
    )
    available_staff_count: int = Field(
        default=0, description="Number of available staff passes"
    )
    passes: list["PassResponse"] = Field(
        default_factory=list, description="All passes for this show"
    )
    attempts: list[ShowAttemptResponse] = Field(
        default_factory=list, description="Failed giveaway attempts for this show"
    )
    planned_close_date: date | None
    planned_close_time: time | None
    planned_close_passed: bool = Field(
        default=False,
        description=(
            "Whether the show's planned close time has passed, after which passes"
            " can't be claimed or given away even before the show is closed"
        ),
    )
    auto_close: bool
    close_notifications_pending: bool = False
    close_notifications_sent_at: UtcDatetime | None = None
    close_notifications_sent_by: str | None = None
    track_pass_call_in: bool = False
    expects_band_tags: bool = Field(
        True,
        description=(
            "Whether to remind promotions reps to tag bands in the event name when"
            " publishing, from the show's promoter or, when it has none, its venue"
        ),
    )
    promoter_name: str | None = Field(
        None, description="The name of the show's own promoter, if it has one"
    )
    passes_called_in_at: UtcDatetime | None = None
    passes_called_in_by: str | None = None
    co_announce: bool
    lottery_enabled: bool = False
    lottery_window_hours: int = 24
    dj_preassign_prohibition_days: int | None = None
    published_at: UtcDatetime | None = None
    my_lottery_entry: LotteryEntryResponse | None = None
    pass_adjustment: PassAdjustmentResult | None = None
    bands: list[ShowBandResponse] = Field(
        default_factory=list, description="Band annotations"
    )
    is_mine: bool = False
    in_feature_bin: bool = Field(
        default=False,
        description="Whether a performing artist has a release in the feature bin",
    )
    feature_bin_releases: list[FeatureBinMatchResponse] = Field(
        default_factory=list, description="Matched feature bin releases"
    )
    on_kalx_live: bool = Field(
        default=False,
        description="Whether a performing artist recently was, or will be, on KALX Live!",
    )
    kalx_live_appearances: list[KalxLiveAppearanceResponse] = Field(
        default_factory=list, description="Matched KALX Live! appearances"
    )


class VenueShowSummary(BaseModel):
    """Minimal venue info for the show list view."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    venue_type: VenueType = "music"


class ShowSummary(BaseModel):
    """Lean show schema for list endpoints — no passes or attempts arrays."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_name: str
    genre: list[str] | None
    venue: VenueShowSummary
    show_date: date
    show_time: time | None
    show_start_date: date | None
    caller_special_instructions: str | None
    age_restriction: str | None
    movie_rating: str | None = None
    wheelchair_accessible: str
    status: str
    num_pass_pairs: int
    staff_pass_adjustment: int = 0
    num_staff_passes: int = 0
    num_tabler_passes: int = 0
    available_pair_count: int = 0
    available_staff_count: int = 0
    guest_hold_staff_count: int = 0
    unassigned_pair_count: int = Field(
        default=0,
        description=(
            "Available pass pairs not pre-assigned to any DJ, so any DJ can give them away"
        ),
    )
    clothespin_available: bool = Field(
        default=False,
        description=(
            "Whether a DJ can reserve a pass pair for today from the DJ view: an"
            " unclaimed pair is left and the show's rules allow it"
        ),
    )
    planned_close_date: date | None = None
    planned_close_time: time | None = None
    planned_close_passed: bool = Field(
        default=False,
        description=(
            "Whether the show's planned close time has passed, after which passes"
            " can't be claimed or given away even before the show is closed"
        ),
    )
    announced: bool = Field(
        default=False,
        description=(
            "Whether the show has been announced on air: a pass pair was given away"
            " or a DJ recorded a try with no callers"
        ),
    )
    co_announce: bool
    published_at: UtcDatetime | None = None
    bands: list[ShowBandResponse] = Field(default_factory=list)
    is_mine: bool = False
    in_feature_bin: bool = False
    feature_bin_releases: list[FeatureBinMatchResponse] = Field(default_factory=list)
    on_kalx_live: bool = False
    kalx_live_appearances: list[KalxLiveAppearanceResponse] = Field(default_factory=list)


# Import PassResponse and VenueResponse after ShowResponse to avoid circular import
from app.pass_giveaway.schemas.pass_schema import PassResponse  # noqa: E402
from app.pass_giveaway.schemas.venue import VenueResponse  # noqa: E402

ShowResponse.model_rebuild()
