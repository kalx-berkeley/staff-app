# Implementation Plan: Restricted Venue and Promoter Contacts

## Overview

Venue and promoter contacts (the people at the venue or promoter, with their
names, titles, emails and phones) are meant for that venue's or promoter's
KALX promotions reps. Today every signed-in staff member gets them in API
responses, and the forms only ask people who aren't reps to work with the reps
instead (`RepOnlyContacts`).

This feature adds a per-venue and per-promoter setting that a site admin turns
on to restrict the contacts: only site admins and that venue's or promoter's
own reps can then see them, enforced by the backend.

Design agreed 2026-12-05.

## Decisions

| # | Question | Decision |
|---|---|---|
| 1 | Enforcement | Backend. Responses leave out restricted contacts for anyone who can't see them. |
| 2 | Who sees restricted contacts | Site admins and the venue's own owners (for a promoter, the promoter's owners). Not the venue's promoter's reps, not promotions admins. |
| 3 | Editing contacts you can't see | Not possible. The form hides the contacts; the backend ignores `contacts` in an update from anyone who can't see them. The rest of the venue or promoter stays editable as today. |
| 4 | What others see | A note in place of the contacts naming the reps to work with ("…work with a site admin" when there are no reps). |
| 5 | What is hidden | Whole contact rows: name, title, email and phone. |
| 6 | Control | A checkbox at the top of the contacts section, shown to everyone who can open the form, enabled only for site admins. Others see the hint "Contact the General Manager to restrict or unrestrict these contacts." While restricted, everyone who can see the contacts sees "Restricted: only this venue's promotions reps and site admins can see these contacts." |
| 7 | Venue and promoter | Independent. Each flag covers only its own contacts; nothing is inherited through `venue.promoter_id` or `parent_venue_id`. |
| 8 | Promotions admins | No special access. |
| 9 | Impersonation | Every check in this feature uses the impersonated user, so a site admin impersonating someone sees and can do exactly what they can. A deliberate exception to "admin groups are checked against the real user", because impersonation only exists on staging. |
| 10 | Default and audit | Off (unrestricted) by default. Changes appear in the venue's and promoter's update audit entries (`changed_fields`). |
| 11 | Joining the reps to see the contacts | While restricted, only site admins and the current reps can change the reps list. The reps field is disabled for everyone else. |
| 12 | Setting the flag without permission | 403 when someone who isn't a site admin changes it (or sets it on create). An unchanged value is accepted, since the form always sends it. The same goes for an unchanged reps list from someone who can't change it. |
| 13 | Restricted with no reps | Only site admins can see the contacts. |

## Data

`contacts_restricted` on `venues` and `promoters`: boolean, non-null,
`server_default false`.

## Backend

- **Viewer**: `pass_giveaway/contacts_visibility.py`. A `ContactsViewer` holds
  the effective (impersonation-resolved) user. `can_see(owner_emails,
  restricted)` is true when unrestricted, the viewer is a site admin, or their
  email is one of the owners.
- **Responses**: `VenueResponse`, `PromoterResponse` and the show response's
  nested `venue` carry `contacts_restricted`, `owner_emails` and
  `contacts_hidden`. `GuestRedactingRoute` already post-processes every pass
  giveaway response for guests; for signed-in users it now empties `contacts`
  and sets `contacts_hidden` on every object whose `contacts_restricted` is
  true and that the viewer can't see. Like the guest redaction, new endpoints
  are covered without extra code, including promoters nested in venues.
- **Updates**: the venue and promoter create and update endpoints check the
  rules in decisions 3, 11 and 12 against the saved state.
- **Frontend flag**: `/api/users/me` gains `sees_as_site_admin`, whether the
  effective user is a site admin (`is_site_admin` stays the real user's).

## Frontend

- `ContactsField` (venue and promoter forms) gains the checkbox, the GM hint
  and the restriction notes, and wraps its rows in `RepOnlyContacts`.
- `RepOnlyContacts` takes `restricted` and `hidden`: hidden shows the
  "work with the reps" note instead of the contacts; restricted adds the
  "Restricted: only…" note above them.
- The forms leave `contacts` out of an update when the contacts are hidden,
  and disable the reps field (with a hint) when restricted and hidden.
- ShowDetail's closed-show call-in section passes the nested venue's flags to
  `RepOnlyContacts`, and shows the section when the contacts are hidden.
