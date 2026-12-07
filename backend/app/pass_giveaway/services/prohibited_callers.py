"""
Prohibited callers: abusive callers' numbers, with dated notes, that the DJ
studio is warned about when they ring (docs/pass-giveaway/specs/caller-id/plan.md,
decisions 5, 6, 21, 27, 28 and 31).

DJs in the studio aren't signed in, so their changes are credited to who is
on air. They can add numbers and notes, remove a number, and edit or delete
the notes their on-air identity wrote. Site admins and promotions admins can
do everything, including changing a number and restoring a removed one.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session, selectinload

from app.common.areas import PASS_GIVEAWAY_AREA
from app.common.services import audit_service
from app.models.credit import credit_label
from app.models.prohibited_caller import ProhibitedCaller, ProhibitedCallerNote
from app.models.staff import Staff

NOTE_MAX_LENGTH = 2000
# A note written with nobody on air
STUDIO_LABEL = "DJ studio"


class ProhibitedCallerError(ValueError):
    """A request that can't be done, with a message to show."""


class NotFound(ProhibitedCallerError):
    pass


class Forbidden(ProhibitedCallerError):
    pass


class Conflict(ProhibitedCallerError):
    pass


@dataclass(frozen=True)
class Actor:
    """
    Who is making a change: a DJ in the studio, credited to who is on air,
    or a signed-in site or promotions admin.
    """

    persona_id: Optional[int] = None
    specialty_show_id: Optional[int] = None
    admin_email: Optional[str] = None

    @property
    def is_admin(self) -> bool:
        return self.admin_email is not None

    @property
    def role(self) -> str:
        return "promotions" if self.is_admin else "dj"


def normalize_number(raw: str) -> str:
    """
    A number as stored: digits only, a US number as 10 digits without its
    country code. Raises ProhibitedCallerError for anything too short or long
    to be a phone number.
    """
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if not 7 <= len(digits) <= 15:
        raise ProhibitedCallerError("Enter the caller's full phone number")
    return digits


def _clean_note(text: str) -> str:
    text = (text or "").strip()
    if not text:
        raise ProhibitedCallerError("Say why to avoid this caller")
    if len(text) > NOTE_MAX_LENGTH:
        raise ProhibitedCallerError(f"Keep the note under {NOTE_MAX_LENGTH} characters")
    return text


def actor_label(db: Session, actor: Actor) -> str:
    """The name a change by *actor* is shown with."""
    if actor.is_admin:
        staff = db.query(Staff).filter(Staff.email == actor.admin_email).first()
        return staff.name if staff else actor.admin_email
    if actor.persona_id is None and actor.specialty_show_id is None:
        return STUDIO_LABEL
    return credit_label(db, actor.persona_id, actor.specialty_show_id)


def note_author(db: Session, note: ProhibitedCallerNote) -> str:
    """Who wrote *note*, by their current name."""
    return actor_label(
        db,
        Actor(
            persona_id=note.persona_id,
            specialty_show_id=note.specialty_show_id,
            admin_email=note.author_email,
        ),
    )


def can_edit_note(note: ProhibitedCallerNote, actor: Actor) -> bool:
    """
    Admins can edit any note. A DJ can edit a note their current on-air
    identity wrote: the same specialty show (any of its DJs), or else the
    same persona. Nobody can edit a note written with nobody on air, except
    admins (decision 31).
    """
    if actor.is_admin:
        return True
    if note.author_email is not None:
        return False
    if note.specialty_show_id is not None:
        return note.specialty_show_id == actor.specialty_show_id
    if note.persona_id is not None:
        return note.persona_id == actor.persona_id
    return False


def list_callers(db: Session, include_removed: bool = False) -> list[ProhibitedCaller]:
    """Every prohibited number (and removed ones, for admins), newest note first."""
    query = db.query(ProhibitedCaller).options(selectinload(ProhibitedCaller.notes))
    if not include_removed:
        query = query.filter(ProhibitedCaller.removed_at.is_(None))
    callers = query.all()

    def latest(c: ProhibitedCaller) -> datetime:
        return c.notes[0].created_at if c.notes else c.created_at

    return sorted(callers, key=latest, reverse=True)


def _get(db: Session, caller_id: int, include_removed: bool = False) -> ProhibitedCaller:
    caller = db.get(ProhibitedCaller, caller_id)
    if caller is None or (caller.removed_at is not None and not include_removed):
        raise NotFound("That number isn't on the list")
    return caller


def _get_note(db: Session, note_id: int, actor: Actor) -> ProhibitedCallerNote:
    note = db.get(ProhibitedCallerNote, note_id)
    if note is None or (note.caller.removed_at is not None and not actor.is_admin):
        raise NotFound("That note isn't there any more")
    if not can_edit_note(note, actor):
        raise Forbidden("Only who wrote a note, or an admin, can change it")
    return note


def _new_note(caller: ProhibitedCaller, text: str, actor: Actor) -> ProhibitedCallerNote:
    now = datetime.now(timezone.utc)
    note = ProhibitedCallerNote(
        text=text,
        # The same instant, so a new note doesn't look edited
        created_at=now,
        updated_at=now,
        persona_id=None if actor.is_admin else actor.persona_id,
        specialty_show_id=None if actor.is_admin else actor.specialty_show_id,
        author_email=actor.admin_email,
    )
    caller.notes.append(note)
    return note


def _log(
    db: Session, event: str, actor: Actor, caller: ProhibitedCaller, **details
) -> None:
    audit_service.log_event(
        db,
        event_type=event,
        area=PASS_GIVEAWAY_AREA,
        actor_email=actor.admin_email,
        actor_role=actor.role,
        entity_type="prohibited_caller",
        entity_id=caller.id,
        details={"number": caller.number, "by": actor_label(db, actor), **details},
    )


def add(db: Session, number: str, text: str, actor: Actor) -> ProhibitedCaller:
    """
    Add *number* with a first note. A number already on the list gets the
    note added instead, and a removed one is restored with it.
    """
    number = normalize_number(number)
    text = _clean_note(text)
    caller = db.query(ProhibitedCaller).filter(ProhibitedCaller.number == number).first()
    if caller is None:
        caller = ProhibitedCaller(number=number)
        db.add(caller)
        event = "prohibited_caller_added"
    elif caller.removed_at is not None:
        caller.removed_at = None
        caller.removed_by = None
        event = "prohibited_caller_restored"
    else:
        event = "prohibited_caller_note_added"
    _new_note(caller, text, actor)
    db.commit()
    db.refresh(caller)
    _log(db, event, actor, caller, note=text)
    return caller


def add_note(db: Session, caller_id: int, text: str, actor: Actor) -> ProhibitedCaller:
    caller = _get(db, caller_id, include_removed=actor.is_admin)
    text = _clean_note(text)
    _new_note(caller, text, actor)
    db.commit()
    db.refresh(caller)
    _log(db, "prohibited_caller_note_added", actor, caller, note=text)
    return caller


def edit_note(db: Session, note_id: int, text: str, actor: Actor) -> ProhibitedCaller:
    note = _get_note(db, note_id, actor)
    text = _clean_note(text)
    before = note.text
    note.text = text
    db.commit()
    caller = note.caller
    db.refresh(caller)
    _log(db, "prohibited_caller_note_edited", actor, caller, before=before, after=text)
    return caller


def delete_note(db: Session, note_id: int, actor: Actor) -> ProhibitedCaller:
    """
    Delete a note. Deleting a number's last note removes the number instead
    (a soft delete that keeps the note, so restoring brings it back).
    """
    note = _get_note(db, note_id, actor)
    caller = note.caller
    if len(caller.notes) == 1:
        return remove(db, caller.id, actor)
    text = note.text
    db.delete(note)
    db.commit()
    db.refresh(caller)
    _log(db, "prohibited_caller_note_deleted", actor, caller, note=text)
    return caller


def remove(db: Session, caller_id: int, actor: Actor) -> ProhibitedCaller:
    """Take a number off the list. Admins can restore it, with its notes."""
    caller = _get(db, caller_id)
    caller.removed_at = datetime.now(timezone.utc)
    caller.removed_by = actor_label(db, actor)
    db.commit()
    db.refresh(caller)
    _log(db, "prohibited_caller_removed", actor, caller)
    return caller


def restore(db: Session, caller_id: int, actor: Actor) -> ProhibitedCaller:
    caller = _get(db, caller_id, include_removed=True)
    if caller.removed_at is None:
        return caller
    caller.removed_at = None
    caller.removed_by = None
    db.commit()
    db.refresh(caller)
    _log(db, "prohibited_caller_restored", actor, caller)
    return caller


def change_number(
    db: Session, caller_id: int, number: str, actor: Actor
) -> ProhibitedCaller:
    """Correct a number (admins only), unless another entry already has it."""
    caller = _get(db, caller_id, include_removed=True)
    number = normalize_number(number)
    if number == caller.number:
        return caller
    other = db.query(ProhibitedCaller).filter(ProhibitedCaller.number == number).first()
    if other is not None:
        raise Conflict("That number is already on the list")
    before = caller.number
    caller.number = number
    db.commit()
    db.refresh(caller)
    _log(db, "prohibited_caller_number_changed", actor, caller, before=before)
    return caller
