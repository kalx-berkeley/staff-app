"""
Promoter model — an entity (company) that promotes shows and holds venue relationships.
"""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, Integer, String, Text, DateTime
from sqlalchemy.orm import relationship
from app.database import Base


class Promoter(Base):
    """A promoter is a company or entity that promotes shows at one or more venues."""

    __tablename__ = "promoters"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    show_sourcing_instructions = Column(Text, nullable=True)
    pass_call_instructions = Column(Text, nullable=True)
    requires_phone_number = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # Which winners' email addresses the guest list needs: "none", "staff_passes"
    # (staff claimants only, whose addresses we already have) or "all" (DJs
    # must also collect one from every on-air winner)
    email_address_requirement = Column(
        String, nullable=False, default="none", server_default="none"
    )
    staff_guest_requires_name = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # Hold the emails telling staff and alternates the outcome when a show closes
    # until a promotions rep clicks the button on the show page
    hold_close_notifications = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # Closed shows get a button for a promotions rep to record that they've
    # called in the passes. See Show.passes_called_in_at.
    track_pass_call_in = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # Remind promotions reps to tag the bands in the event name when they
    # publish a show with this promoter. Off for promoters whose shows don't
    # typically have taggable bands or artists. See Show.promoted_by.
    expects_band_tags = Column(Boolean, nullable=False, default=True, server_default="true")
    # Set by a site admin: only site admins and this promoter's own promotions
    # reps (owners) can see its contacts. See
    # app/pass_giveaway/contacts_visibility.py.
    contacts_restricted = Column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # Replaces the venue's win frequency limit for this promoter's shows. Wins
    # still count at the show's venue and the venues sharing its limit. Null
    # uses the venue's limit. See Show.effective_win_frequency_days.
    win_frequency_days = Column(Integer, nullable=True)
    # New show defaults. Each one, when set, replaces the venue's default when
    # a new show at any venue is created with this promoter. Null uses the
    # venue's default. See the Venue columns of the same names.
    default_num_pass_pairs = Column(Integer, nullable=True)
    default_staff_pass_adjustment = Column(Integer, nullable=True)
    default_on_air_description = Column(Text, nullable=True)
    default_caller_special_instructions = Column(Text, nullable=True)
    default_staff_instructions = Column(Text, nullable=True)
    default_lottery_enabled = Column(Boolean, nullable=True)
    # Only used when default_lottery_enabled is true
    default_lottery_window_hours = Column(Integer, nullable=True)
    default_dj_preassign_prohibition_days = Column(Integer, nullable=True)
    default_close_hours_before_show = Column(Integer, nullable=True)
    deleted = Column(Boolean, nullable=False, default=False)
    created_at = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    owners = relationship(
        "PromoterOwner", back_populates="promoter", cascade="all, delete-orphan"
    )
    contacts = relationship(
        "PromoterContact", back_populates="promoter", cascade="all, delete-orphan"
    )

    @property
    def requires_email_address(self) -> bool:
        """Whether DJs must collect an email address from on-air winners."""
        return self.email_address_requirement == "all"

    @property
    def includes_staff_email_address(self) -> bool:
        """Whether the guest list includes staff claimants' email addresses."""
        return self.email_address_requirement in ("staff_passes", "all")

    @property
    def owner_emails(self) -> list[str]:
        return [o.promotions_staff_email for o in self.owners]
