"""
Prohibited callers: phone numbers of abusive callers the DJ studio is warned
about when they ring (docs/pass-giveaway/specs/caller-id/plan.md, slice 2).
"""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ProhibitedCaller(Base):
    """One prohibited number. Removing it keeps the row, so it can be restored."""

    __tablename__ = "prohibited_callers"

    id = Column(Integer, primary_key=True, index=True)
    # Digits only; a US number as 10 digits, without the country code
    number = Column(String, nullable=False, unique=True, index=True)
    created_at = Column(DateTime, default=_now, nullable=False)
    # Set while removed (a soft delete), with who removed it, as shown
    removed_at = Column(DateTime, nullable=True)
    removed_by = Column(String, nullable=True)

    notes = relationship(
        "ProhibitedCallerNote",
        back_populates="caller",
        cascade="all, delete-orphan",
        order_by="ProhibitedCallerNote.created_at.desc()",
    )


class ProhibitedCallerNote(Base):
    """
    A dated note on why a number is prohibited. A DJ's note is credited to
    who was on air (a persona, a specialty show, or both); an admin's to
    their email.
    """

    __tablename__ = "prohibited_caller_notes"

    id = Column(Integer, primary_key=True, index=True)
    caller_id = Column(
        Integer,
        ForeignKey("prohibited_callers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=_now, nullable=False)
    updated_at = Column(DateTime, default=_now, onupdate=_now, nullable=False)
    persona_id = Column(Integer, nullable=True)
    specialty_show_id = Column(
        Integer, ForeignKey("specialty_shows.id", ondelete="SET NULL"), nullable=True
    )
    author_email = Column(String, nullable=True)

    caller = relationship("ProhibitedCaller", back_populates="notes")
