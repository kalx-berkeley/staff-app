"""
Who is calling the DJ studio, from caller ID (docs/pass-giveaway/specs/caller-id/plan.md).

The studio agent sends a ringing call's number to the DJ pages, which ask
here whether it's a current staff member's (decision 17).
"""

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.auth import current_staff_filter
from app.common.services.spinitron_personas import persona_names
from app.models.staff import Staff


@dataclass(frozen=True)
class StaffCaller:
    """A current staff member whose phone number is calling."""

    name: str
    # Their DJ names (Spinitron personas), in their Airtable order
    dj_names: list[str]


def us_phone_digits(phone: str | None) -> str:
    """*phone*'s digits, without a US country code (a leading 1 of 11 digits)."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 11 and digits.startswith("1"):
        return digits[1:]
    return digits


def staff_callers(db: Session, phone: str) -> list[StaffCaller]:
    """
    The current staff (Recruit or Staffer) whose phone number is *phone*, in any
    format. Usually one; two staff can share a number. Only a full 10-digit
    number matches, so a short or partial number never names anyone.
    """
    digits = us_phone_digits(phone)
    if len(digits) != 10:
        return []
    # Staff phones come from Airtable in whatever format staff typed them
    matches = [
        s
        for s in db.query(Staff).filter(current_staff_filter()).order_by(Staff.name)
        if us_phone_digits(s.phone) == digits
    ]
    names = persona_names(db, [pid for s in matches for pid in s.spinitron_ids or []])
    return [
        StaffCaller(
            name=s.name,
            dj_names=[names[int(p)] for p in s.spinitron_ids or [] if int(p) in names],
        )
        for s in matches
    ]
