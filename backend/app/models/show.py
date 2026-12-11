"""Show model."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Date,
    Time,
    Boolean,
    ForeignKey,
    DateTime,
    JSON,
    false,
    text,
)
from sqlalchemy.orm import relationship
from app.database import Base

if TYPE_CHECKING:
    from app.models.promoter import Promoter
    from app.models.venue import Venue


class Show(Base):
    """Show model representing music events with allocated passes."""

    __tablename__ = "shows"

    id = Column(Integer, primary_key=True, index=True)
    event_name = Column(String, nullable=False)
    genre = Column(JSON, nullable=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False)
    promoter_id = Column(Integer, ForeignKey("promoters.id"), nullable=True)
    show_date = Column(Date, nullable=False)
    show_time = Column(Time, nullable=True)
    show_start_date = Column(Date, nullable=True)
    on_air_description = Column(String, nullable=True)
    caller_special_instructions = Column(String, nullable=True)
    # Shown only to staff on the staff show page, never in the DJ view.
    staff_instructions = Column(Text, nullable=True)
    # Shows at music venues have an age restriction ("all_ages", "18+", "21+")
    # and shows at movie theaters a movie rating ("G", "PG", "PG-13", "R",
    # "NC-17", "NR"); the other is null
    age_restriction = Column(String, nullable=True)
    movie_rating = Column(String, nullable=True)
    wheelchair_accessible = Column(String, nullable=False)  # "yes", "no", "unknown"
    num_pass_pairs = Column(Integer, nullable=False)
    # Staff passes above (positive) or below (negative) the usual one per pair
    staff_pass_adjustment = Column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    status = Column(
        String, nullable=False, default="draft"
    )  # "draft", "published", "closed", "deleted"
    planned_close_date = Column(Date, nullable=True)
    planned_close_time = Column(Time, nullable=True)
    auto_close = Column(Boolean, nullable=False, default=False, server_default=false())
    # True from a close whose outcome emails were held until they're sent, the
    # show is reopened or it's deleted. See promoted_by.hold_close_notifications.
    close_notifications_held = Column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    close_notifications_sent_at = Column(DateTime(timezone=True), nullable=True)
    close_notifications_sent_by = Column(String, nullable=True)
    # When and by whom a promotions rep called in the passes to the venue or
    # promoter. Only used when promoted_by.track_pass_call_in is on.
    passes_called_in_at = Column(DateTime(timezone=True), nullable=True)
    passes_called_in_by = Column(String, nullable=True)
    reopened_at = Column(DateTime(timezone=True), nullable=True)
    co_announce = Column(Boolean, nullable=False, default=False, server_default=false())
    # How many of the staff passes are tabler passes (pass_type "tabler") for
    # Publicity at the KALX Co-Announce Table. Always 0 when co_announce is off.
    num_tabler_passes = Column(Integer, nullable=False, default=0, server_default=text("0"))
    # How many days before the planned close the tabler passes open to all
    # Staffers, not only Publicity. Ignored when co_announce is off.
    tabler_open_days = Column(Integer, nullable=False, default=7, server_default=text("7"))
    # Whether only students (Airtable Status "Student") can hold the tabler
    # passes. Always False when co_announce is off.
    students_only_tablers = Column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    lottery_enabled = Column(Boolean, nullable=False, default=False, server_default=false())
    lottery_window_hours = Column(
        Integer, nullable=False, default=24, server_default=text("24")
    )
    dj_preassign_prohibition_days = Column(Integer, nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    venue = relationship("Venue", back_populates="shows")
    promoter = relationship("Promoter", foreign_keys=[promoter_id])
    passes = relationship("Pass", back_populates="show", cascade="all, delete-orphan")
    on_air_winners = relationship("OnAirWinner", back_populates="show")
    attempts = relationship(
        "ShowAttempt", back_populates="show", cascade="all, delete-orphan"
    )
    bands = relationship(
        "ShowBand",
        back_populates="show",
        cascade="all, delete-orphan",
        order_by="ShowBand.start_pos",
    )
    lottery_entries = relationship(
        "LotteryEntry", back_populates="show", cascade="all, delete-orphan"
    )
    alternates = relationship(
        "StaffPassAlternate", back_populates="show", cascade="all, delete-orphan"
    )

    @property
    def num_staff_passes(self) -> int:
        """
        Total staff passes for this show: one per pair plus the adjustment.

        Includes the tabler passes, which come out of the staff passes.
        """
        return self.num_pass_pairs + (self.staff_pass_adjustment or 0)

    @property
    def promoted_by(self) -> "Promoter | Venue":
        """The show's own promoter or, when it has none, the venue.

        Its KALX promotions reps own the show, and its guest list settings
        apply. The venue's default promoter only pre-fills a new show's
        promoter, so it plays no part here.
        """
        return self.promoter or self.venue

    @property
    def effective_win_frequency_days(self) -> int | None:
        """The win frequency limit for this show's on-air winners.

        The show's promoter's limit, when it has one, replaces the venue's.
        Either way, wins count at the venue and the venues sharing its limit.
        """
        if self.promoter is not None and self.promoter.win_frequency_days:
            return self.promoter.win_frequency_days
        return self.venue.effective_win_frequency_days if self.venue else None

    @property
    def close_notifications_pending(self) -> bool:
        """Whether held close emails can still be sent.

        They stop being useful once the show date has passed, so they're dropped.
        """
        today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
        return (
            self.status == "closed"
            and self.close_notifications_held
            and self.show_date >= today
        )
