"""Pydantic schemas for User API."""

from datetime import date

from pydantic import BaseModel, Field, ConfigDict


class PromotionsStaffResponse(BaseModel):
    """Schema for promotions staff response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    phone: str
    dj_name: str | None = None
    # Spinitron persona IDs linked in Airtable
    spinitron_ids: list[int] | None = None
    is_sublist_dj: bool = False
    # Leave of absence, inclusive; either may be None (see leave_service)
    loa_start: date | None = None
    loa_end: date | None = None


class StaffResponse(BaseModel):
    """Schema for staff member response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    phone: str
    dj_name: str | None = None
    # Spinitron persona IDs linked in Airtable
    spinitron_ids: list[int] | None = None
    is_sublist_dj: bool = False
    # Leave of absence, inclusive; either may be None (see leave_service)
    loa_start: date | None = None
    loa_end: date | None = None


class UserInfo(BaseModel):
    """Schema for current user information."""

    email: str | None = None
    real_email: str | None = None
    real_name: str | None = None
    role: str  # "promotions", "staff", or "dj"
    is_dj_network: bool = False
    is_station_office_network: bool = False
    is_staging: bool = False
    # Whether the KALX Workforms sub-site is on (settings.workforms_enabled)
    workforms_enabled: bool = False
    # Whether the KALX Staff Directory sub-site is on (settings.directory_enabled)
    directory_enabled: bool = False
    # Whether the DJ pages connect to the studio agent (settings.caller_id_enabled)
    caller_id_enabled: bool = False
    impersonating_email: str | None = None
    is_impersonating_dj_network: bool = False
    is_impersonating_station_office_network: bool = False
    # Whether the user heads a department, and so can review KALX Workforms
    is_department_head: bool = False
    # Whether the user can claim staff passes, enter the staff pass lottery and
    # join the alternate queue: Staffers can, Recruits can't
    can_claim_staff_passes: bool = False
    # Whether the user can claim tabler passes for the KALX Co-Announce Table:
    # current staff in the Publicity department
    can_claim_tabler_passes: bool = False
    # Whether the user's Airtable "Status" includes "Student", for tabler passes
    # on students-only co-announce shows
    is_student: bool = False
    # Whether the signed-in user, not anyone they're impersonating, is a site
    # admin (all of KALX Staff Admin) or a promotions admin (part of it). Either
    # can use the pass giveaway's admin tools.
    is_site_admin: bool = False
    is_promotions_admin: bool = False
    # Whether the user, or whoever they're impersonating, is a site admin. For
    # the few pages that show exactly what the impersonated person sees, such
    # as who can restrict venue and promoter contacts.
    sees_as_site_admin: bool = False
    profile: PromotionsStaffResponse | StaffResponse | None = None


class SyncResult(BaseModel):
    """Schema for Airtable sync result."""

    promotions_upserted: list[str] = Field(
        default_factory=list, description="Promotions staff emails synced"
    )
    staff_upserted: list[str] = Field(
        default_factory=list, description="Staff member emails synced"
    )
    deactivated: list[str] = Field(
        default_factory=list,
        description=(
            "Staff emails whose lifecycle was cleared because they no "
            "longer appear in Airtable as a Recruit or Staffer"
        ),
    )
    errors: list[str] = Field(
        default_factory=list, description="Errors encountered during sync"
    )
