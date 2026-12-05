"""
Who can see and change restricted venue and promoter contacts.

A site admin can restrict a venue's or promoter's contacts
(``contacts_restricted``). Only site admins and that venue's or promoter's own
promotions reps (its owners) can then see the contacts, change them, or change
the reps list. Everyone else gets responses without the contacts (see
:func:`redact_restricted_contacts`, applied to every pass giveaway response by
``GuestRedactingRoute``), and only site admins can turn the restriction on or
off.

Unlike the site's other admin checks, these use the impersonated user, so a
site admin impersonating someone on staging sees and can do exactly what that
person can. Impersonation only exists on staging, so nothing needs protecting
from the admin there.
"""

from functools import cached_property
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth import get_current_user_email, is_site_admin
from app.database import get_db
from app.models.staff import Staff


class ContactsViewer:
    """The (impersonation-resolved) user a response's contacts are shown to."""

    def __init__(self, db: Session, email: str | None):
        self._db = db
        self.email = email

    @cached_property
    def is_site_admin(self) -> bool:
        """Whether the viewer is a site admin. Looked up on first use."""
        if not self.email:
            return False
        staff = self._db.query(Staff).filter(Staff.email == self.email).first()
        return is_site_admin(self._db, staff)

    def is_rep(self, owner_emails: list[str]) -> bool:
        """Whether the viewer is one of these owners (promotions reps)."""
        if not self.email:
            return False
        email = self.email.lower()
        return any(e and e.lower() == email for e in owner_emails)

    def can_see(self, restricted: bool, owner_emails: list[str]) -> bool:
        """Whether the viewer can see (and change) contacts and reps."""
        return not restricted or self.is_site_admin or self.is_rep(owner_emails)

    def check_can_change(
        self,
        entity: Any,
        new_restricted: bool | None,
        new_owner_emails: list[str] | None,
        noun: str,
    ) -> bool:
        """
        Check an update to a venue or promoter against its saved state.

        :param entity: The saved Venue or Promoter.
        :param new_restricted: The update's ``contacts_restricted``, if any.
        :param new_owner_emails: The update's ``owner_emails``, if any.
        :param noun: "venue" or "promoter", for the error message.
        :returns: Whether the update may change the contacts. When False, the
            caller ignores the update's contacts.
        :raises HTTPException: 403 if a non-site-admin changes the restriction,
            or someone who can't see the contacts changes the reps.
        """
        if new_restricted is not None and new_restricted != entity.contacts_restricted:
            self.check_can_restrict(noun)
        owners = [o.promotions_staff_email for o in entity.owners]
        if self.can_see(entity.contacts_restricted, owners):
            return True
        if new_owner_emails is not None and _email_set(new_owner_emails) != _email_set(
            owners
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"This {noun}'s contacts are restricted, so only its promotions "
                    "reps and site admins can change its reps"
                ),
            )
        return False

    def check_can_restrict(self, noun: str) -> None:
        """
        Raise 403 unless the viewer may change ``contacts_restricted``.

        :param noun: "venue" or "promoter", for the error message.
        """
        if not self.is_site_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Only site admins can restrict or unrestrict a {noun}'s contacts. "
                    "Contact the General Manager."
                ),
            )


def _email_set(emails: list[str]) -> set[str]:
    return {e.strip().lower() for e in emails if e and e.strip()}


def get_contacts_viewer(
    email: str | None = Depends(get_current_user_email), db: Session = Depends(get_db)
) -> ContactsViewer:
    """Dependency: the impersonation-resolved user, for contacts checks."""
    return ContactsViewer(db, email)


def record_contacts_viewer(
    request: Request, viewer: ContactsViewer = Depends(get_contacts_viewer)
) -> None:
    """Route dependency: keep the viewer for :func:`redact_restricted_contacts`."""
    request.state.contacts_viewer = viewer


def redact_restricted_contacts(data: Any, viewer: ContactsViewer) -> Any:
    """
    Empty the contacts the viewer can't see, anywhere in a JSON response.

    Applies to every object with ``contacts_restricted`` true, using its
    ``owner_emails``, and sets its ``contacts_hidden``. Changes *data* in place.

    :returns: *data*
    """
    if isinstance(data, list):
        for item in data:
            redact_restricted_contacts(item, viewer)
    elif isinstance(data, dict):
        if data.get("contacts_restricted") and not viewer.can_see(
            True, data.get("owner_emails") or []
        ):
            data["contacts"] = []
            data["contacts_hidden"] = True
        for value in data.values():
            if isinstance(value, (list, dict)):
                redact_restricted_contacts(value, viewer)
    return data
