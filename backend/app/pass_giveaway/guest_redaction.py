"""
Remove contact details from responses to unauthenticated network guests.

DJ studio and station office computers can use parts of the pass giveaway
without a Google login (see "Guest Access From Trusted Networks" in
SECURITY.md). The responses they get are shared with signed-in users, so this
removes the contact details guests don't need:

- Every guest: staff phones and emails, winner emails, and the promotions,
  venue and specialty-show owner contacts, plus staff instructions (written
  for staff only, never for DJs).
- Station office guests: winner phone numbers too, except from endpoints marked
  with :func:`keeps_winner_contact` (winner search). DJ studio guests keep
  winner names and phones, which the DJ view shows.
- DJ studio guests keep the winner email in responses from endpoints marked
  with :func:`keeps_winner_email` (the winner the on-air DJ may still correct,
  which that endpoint checks).

Signed-in users' responses lose the venue and promoter contacts that are
restricted from them instead (see ``contacts_visibility.py``).

Each pass giveaway router uses :class:`GuestRedactingRoute`, so new endpoints
are covered without extra code.
"""

import json
from typing import Any, Callable

from fastapi import Depends, Request, Response
from fastapi.routing import APIRoute

from app.auth import is_ip_in_network
from app.config import settings
from app.pass_giveaway.contacts_visibility import (
    record_contacts_viewer,
    redact_restricted_contacts,
)

# Keys whose value is removed (set to None) in every guest response.
_HIDDEN_VALUES = {
    "close_notifications_sent_by",
    "email",
    "passes_called_in_by",
    "phone",
    "recipient_email",
    "releasing_email",
    "staff_email",
    "staff_phone",
    # Written for staff only; DJ studio and station office guests never see it.
    "default_staff_instructions",
    "staff_instructions",
}
# Keys whose list is emptied in every guest response.
_HIDDEN_LISTS = {"contacts", "owner_details", "owner_emails", "promotions_contacts"}
# Removed for station office guests outside winner search.
_WINNER_CONTACT = {"recipient_phone"}


def keeps_winner_contact(endpoint: Callable) -> Callable:
    """Mark a winner-search endpoint whose guests may see winner phone numbers."""
    endpoint.keeps_winner_contact = True
    return endpoint


def keeps_winner_email(endpoint: Callable) -> Callable:
    """Mark an endpoint whose DJ studio guests may see the winner's email."""
    endpoint.keeps_winner_email = True
    return endpoint


def _is_dj_studio_guest(request: Request) -> bool:
    if request.headers.get("X-DJ-Network") == "1":
        return True
    forwarded_for = request.headers.get("X-Forwarded-For")
    client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else None
    return bool(client_ip) and is_ip_in_network(client_ip, settings.dj_studio_network)


def _has_restricted_contacts(data: Any) -> bool:
    """Whether any object in *data* has contacts_restricted set."""
    if isinstance(data, list):
        return any(_has_restricted_contacts(item) for item in data)
    if isinstance(data, dict):
        return bool(data.get("contacts_restricted")) or any(
            _has_restricted_contacts(v)
            for v in data.values()
            if isinstance(v, (list, dict))
        )
    return False


def _redact(data: Any, hidden_values: set[str]) -> Any:
    if isinstance(data, list):
        return [_redact(item, hidden_values) for item in data]
    if not isinstance(data, dict):
        return data
    redacted = {}
    for key, value in data.items():
        if key in hidden_values:
            redacted[key] = None
        elif key in _HIDDEN_LISTS:
            redacted[key] = []
        else:
            redacted[key] = _redact(value, hidden_values)
    return redacted


def _json_response(response: Response, data: Any) -> Response:
    """A copy of *response* with *data* as its JSON body."""
    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    return Response(
        content=json.dumps(data).encode(),
        status_code=response.status_code,
        headers=headers,
        media_type="application/json",
        background=response.background,
    )


class GuestRedactingRoute(APIRoute):
    """
    An APIRoute that removes contact details from guests' JSON responses, and
    restricted venue and promoter contacts from everyone who can't see them.
    """

    def __init__(self, path: str, endpoint: Callable, **kwargs: Any) -> None:
        dependencies = [*(kwargs.pop("dependencies", None) or [])]
        dependencies.append(Depends(record_contacts_viewer))
        super().__init__(path, endpoint, dependencies=dependencies, **kwargs)

    def get_route_handler(self) -> Callable:
        handler = super().get_route_handler()
        keeps_winner = getattr(self.endpoint, "keeps_winner_contact", False)
        keeps_email = getattr(self.endpoint, "keeps_winner_email", False)

        async def redacting_handler(request: Request) -> Response:
            response = await handler(request)
            if response.media_type != "application/json" or not response.body:
                return response
            # Signed-in users, including anyone impersonating in staging, carry
            # X-Forwarded-User; network guests never do.
            if request.headers.get("X-Forwarded-User"):
                if b'"contacts_restricted"' not in response.body:
                    return response
                data = json.loads(response.body)
                if not _has_restricted_contacts(data):
                    return response
                viewer = request.state.contacts_viewer
                return _json_response(response, redact_restricted_contacts(data, viewer))
            hidden = set(_HIDDEN_VALUES)
            dj_studio_guest = _is_dj_studio_guest(request)
            if not keeps_winner and not dj_studio_guest:
                hidden |= _WINNER_CONTACT
            if keeps_email and dj_studio_guest:
                hidden.discard("recipient_email")
            return _json_response(response, _redact(json.loads(response.body), hidden))

        return redacting_handler
