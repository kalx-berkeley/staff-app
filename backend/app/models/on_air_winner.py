"""OnAirWinner model — records on-air pass winners for venue win-frequency tracking."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, Integer, String, ForeignKey, DateTime
from sqlalchemy.orm import object_session, relationship
from app.database import Base
from app.models.credit import credit_label


class OnAirWinner(Base):
    """Tracks each on-air pass winner, enabling per-venue win-frequency limits."""

    __tablename__ = "on_air_winners"

    id = Column(Integer, primary_key=True, index=True)
    pass_id = Column(Integer, ForeignKey("passes.id"), nullable=False, unique=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False)
    show_id = Column(Integer, ForeignKey("shows.id"), nullable=False)
    recipient_name = Column(String, nullable=False)
    recipient_phone = Column(String, nullable=False)
    recipient_email = Column(String, nullable=True)
    # Caller ID: the number the winner called the studio from and its line,
    # when the DJ filled the winner's phone in from the giveaway page's recent
    # calls, or typed a number that matched one (docs/pass-giveaway/specs/
    # caller-id/plan.md, decision 18). Digits only. Null otherwise.
    called_from = Column(String, nullable=True)
    called_on_line = Column(Integer, nullable=True)
    # Whether the phone was filled in from recent calls (not typed)
    filled_from_caller_id = Column(Boolean, nullable=True)
    # Who it's credited to: the persona, the show, or both (see Pass)
    given_away_persona_id = Column(Integer, nullable=True)
    given_away_specialty_show_id = Column(
        Integer, ForeignKey("specialty_shows.id"), nullable=True
    )
    created_at = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    pass_ref = relationship("Pass", back_populates="on_air_winner")
    venue = relationship("Venue", back_populates="on_air_winners")
    show = relationship("Show", back_populates="on_air_winners")

    @property
    def given_away_by(self) -> str:
        """Who the giveaway is credited to, by current name (see `credit`)."""
        return credit_label(
            object_session(self),
            self.given_away_persona_id,
            self.given_away_specialty_show_id,
        )
