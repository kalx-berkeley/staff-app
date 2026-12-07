"""
Prohibited callers (docs/pass-giveaway/specs/caller-id/plan.md, slice 2).

Two routers: the DJ studio's (`/api/dj/prohibited-callers`, no login,
credited to who is on air) and the admins' in Promotions → Admin
(`/api/pass-giveaway/admin/prohibited-callers`). Responses name numbers
`number`, not `phone`, which the guest redaction would remove: DJs need the
numbers to know whom not to answer.
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import check_dj_access, get_site_or_promotions_admin
from app.common.schemas.types import UtcDatetime
from app.database import get_db
from app.models.prohibited_caller import ProhibitedCaller
from app.models.staff import Staff
from app.pass_giveaway.guest_redaction import GuestRedactingRoute
from app.pass_giveaway.services import prohibited_callers as service
from app.pass_giveaway.services.studio_calls import prohibited_call_stats
from app.pass_giveaway.services.on_air_identity import OnAirIdentity, credit, dj_identity

dj_router = APIRouter(
    prefix="/api/dj/prohibited-callers", tags=["dj"], route_class=GuestRedactingRoute
)
admin_router = APIRouter(
    prefix="/api/pass-giveaway/admin/prohibited-callers",
    tags=["pass-giveaway-admin"],
    route_class=GuestRedactingRoute,
)


class NoteResponse(BaseModel):
    id: int
    text: str
    created_at: UtcDatetime
    updated_at: UtcDatetime
    # Who wrote it: a persona, a show, an admin's name, or "DJ studio"
    author: str
    # Whether whoever asked may edit or delete it
    can_edit: bool


class ProhibitedCallerResponse(BaseModel):
    id: int
    # Digits only; a US number as 10 digits
    number: str
    created_at: UtcDatetime
    removed_at: Optional[UtcDatetime] = None
    removed_by: Optional[str] = None
    # Newest first
    notes: list[NoteResponse]
    # Its calls to the studio in the call log (decision 28); only in lists
    call_count: Optional[int] = None
    last_called_at: Optional[UtcDatetime] = None


class NewCaller(BaseModel):
    number: str
    note: str


class NoteText(BaseModel):
    text: str


class NumberData(BaseModel):
    number: str


def _response(
    db: Session,
    caller: ProhibitedCaller,
    actor: service.Actor,
    stats: Optional[dict[int, tuple[int, Optional[datetime]]]] = None,
) -> ProhibitedCallerResponse:
    count, last = (stats or {}).get(caller.id, (0, None))
    return ProhibitedCallerResponse(
        call_count=count if stats is not None else None,
        last_called_at=last,
        id=caller.id,
        number=caller.number,
        created_at=caller.created_at,
        removed_at=caller.removed_at,
        removed_by=caller.removed_by,
        notes=[
            NoteResponse(
                id=n.id,
                text=n.text,
                created_at=n.created_at,
                updated_at=n.updated_at,
                author=service.note_author(db, n),
                can_edit=service.can_edit_note(n, actor),
            )
            for n in caller.notes
        ],
    )


def _run(db: Session, actor: service.Actor, change) -> ProhibitedCallerResponse:
    try:
        caller = change()
    except service.NotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except service.Forbidden as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except service.Conflict as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except service.ProhibitedCallerError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return _response(db, caller, actor)


# ---------------------------------------------------------------------------
# The DJ studio


def dj_actor(
    dj_access: bool = Depends(check_dj_access),
    identity: Optional[OnAirIdentity] = Depends(dj_identity),
) -> service.Actor:
    """A DJ page's changes are credited to who is on air (decision 6)."""
    persona_id, specialty_show_id = credit(identity)
    return service.Actor(persona_id=persona_id, specialty_show_id=specialty_show_id)


@dj_router.get("", response_model=list[ProhibitedCallerResponse])
def dj_list(actor: service.Actor = Depends(dj_actor), db: Session = Depends(get_db)):
    """
    Every prohibited number with its notes, which the DJ pages load to warn
    about a ringing number without asking the server each time.
    """
    stats = prohibited_call_stats(db)
    return [_response(db, c, actor, stats) for c in service.list_callers(db)]


@dj_router.post("", response_model=ProhibitedCallerResponse, status_code=201)
def dj_add(
    data: NewCaller, actor: service.Actor = Depends(dj_actor), db: Session = Depends(get_db)
):
    """Add a number with why to avoid it, or add the note to one already listed."""
    return _run(db, actor, lambda: service.add(db, data.number, data.note, actor))


@dj_router.post("/{caller_id}/notes", response_model=ProhibitedCallerResponse)
def dj_add_note(
    caller_id: int,
    data: NoteText,
    actor: service.Actor = Depends(dj_actor),
    db: Session = Depends(get_db),
):
    return _run(db, actor, lambda: service.add_note(db, caller_id, data.text, actor))


@dj_router.patch("/notes/{note_id}", response_model=ProhibitedCallerResponse)
def dj_edit_note(
    note_id: int,
    data: NoteText,
    actor: service.Actor = Depends(dj_actor),
    db: Session = Depends(get_db),
):
    """Edit a note written by the on-air identity (decision 31)."""
    return _run(db, actor, lambda: service.edit_note(db, note_id, data.text, actor))


@dj_router.delete("/notes/{note_id}", response_model=ProhibitedCallerResponse)
def dj_delete_note(
    note_id: int, actor: service.Actor = Depends(dj_actor), db: Session = Depends(get_db)
):
    """Delete a note written by the on-air identity; the last one removes the number."""
    return _run(db, actor, lambda: service.delete_note(db, note_id, actor))


@dj_router.delete("/{caller_id}", response_model=ProhibitedCallerResponse)
def dj_remove(
    caller_id: int, actor: service.Actor = Depends(dj_actor), db: Session = Depends(get_db)
):
    """Take a number off the list. An admin can restore it."""
    return _run(db, actor, lambda: service.remove(db, caller_id, actor))


# ---------------------------------------------------------------------------
# Promotions → Admin


def admin_actor(admin: Staff = Depends(get_site_or_promotions_admin)) -> service.Actor:
    return service.Actor(admin_email=admin.email)


@admin_router.get("", response_model=list[ProhibitedCallerResponse])
def admin_list(
    include_removed: bool = False,
    actor: service.Actor = Depends(admin_actor),
    db: Session = Depends(get_db),
):
    stats = prohibited_call_stats(db)
    return [
        _response(db, c, actor, stats) for c in service.list_callers(db, include_removed)
    ]


@admin_router.post("", response_model=ProhibitedCallerResponse, status_code=201)
def admin_add(
    data: NewCaller,
    actor: service.Actor = Depends(admin_actor),
    db: Session = Depends(get_db),
):
    return _run(db, actor, lambda: service.add(db, data.number, data.note, actor))


@admin_router.patch("/{caller_id}", response_model=ProhibitedCallerResponse)
def admin_change_number(
    caller_id: int,
    data: NumberData,
    actor: service.Actor = Depends(admin_actor),
    db: Session = Depends(get_db),
):
    return _run(db, actor, lambda: service.change_number(db, caller_id, data.number, actor))


@admin_router.post("/{caller_id}/restore", response_model=ProhibitedCallerResponse)
def admin_restore(
    caller_id: int,
    actor: service.Actor = Depends(admin_actor),
    db: Session = Depends(get_db),
):
    return _run(db, actor, lambda: service.restore(db, caller_id, actor))


@admin_router.delete("/{caller_id}", response_model=ProhibitedCallerResponse)
def admin_remove(
    caller_id: int,
    actor: service.Actor = Depends(admin_actor),
    db: Session = Depends(get_db),
):
    return _run(db, actor, lambda: service.remove(db, caller_id, actor))


@admin_router.post("/{caller_id}/notes", response_model=ProhibitedCallerResponse)
def admin_add_note(
    caller_id: int,
    data: NoteText,
    actor: service.Actor = Depends(admin_actor),
    db: Session = Depends(get_db),
):
    return _run(db, actor, lambda: service.add_note(db, caller_id, data.text, actor))


@admin_router.patch("/notes/{note_id}", response_model=ProhibitedCallerResponse)
def admin_edit_note(
    note_id: int,
    data: NoteText,
    actor: service.Actor = Depends(admin_actor),
    db: Session = Depends(get_db),
):
    return _run(db, actor, lambda: service.edit_note(db, note_id, data.text, actor))


@admin_router.delete("/notes/{note_id}", response_model=ProhibitedCallerResponse)
def admin_delete_note(
    note_id: int, actor: service.Actor = Depends(admin_actor), db: Session = Depends(get_db)
):
    return _run(db, actor, lambda: service.delete_note(db, note_id, actor))
