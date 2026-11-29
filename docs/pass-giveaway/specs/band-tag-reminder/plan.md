# Implementation Plan: Band Tag Reminder

## Overview

Promotions reps tag the bands and artists in a show's event name (select the
name in the event name field, then choose *Tag "…" as an artist*). The tags
link the show to MusicBrainz artists and drive genre suggestions, so a
published show with no tags is usually a mistake. This feature reminds the rep
when they publish a show with no tagged bands, lets them publish anyway, and
adds a per-venue and per-promoter setting to turn the reminder off for venues
and promoters whose shows don't typically have taggable bands or artists.

Design agreed 2026-11-29.

## Decisions

| # | Question | Decision |
|---|---|---|
| 1 | Which actions remind | (a) Publish Show / Publish 2 Shows on the new show page, (b) Publish on the show detail page (a draft), (c) Update Show on the edit page when the show is currently published. Saving or updating a draft, and updating a closed show, never remind. |
| 2 | Venue or promoter | `show.promoted_by` decides, like Track Pass Call-In: the show's own promoter's setting if it has one, otherwise the venue's. The venue's default promoter only pre-fills the form's Promoter field and plays no other part. |
| 3 | Movie theaters | Shows at a `movie_theater` venue never remind. The venue checkbox only appears for Music Venues. Promoters have no type, so their checkbox always appears. |
| 4 | Setting | `expects_band_tags` on `venues` and `promoters`, boolean, non-null, default true (the migration sets every existing row to true). The checkbox is the inverse: checked stores false. |
| 5 | Venue checkbox | "Shows here don't typically have taggable bands or artists", hint: "Don't remind people to tag band names in the event name when they publish a show." |
| 6 | Promoter checkbox | "This promoter's shows don't typically have taggable bands or artists", same hint. |
| 7 | Who can change it | Whoever can edit the rest of the venue or promoter form. |
| 8 | Enforcement | Client-side only. The publish endpoints don't check tags. |
| 9 | Child venues | Each venue has its own setting; nothing is inherited from a parent venue (`parent_venue_id` only shares win frequency limits). |
| 10 | Where the setting shows | Only on the venue and promoter new and edit forms. |
| 11 | Split venues | One check covers both shows (they share the event name and bands); one override publishes both. |

## Form warning (new and edit pages)

On a reminding action with no tagged bands, nothing is saved. The page scrolls
to the event name, which gets the field error red border, and a warning
appears under it:

> **No bands or artists are tagged in the event name.** To tag one, select its
> name above and choose *Tag "…" as an artist*. If the event name doesn't
> contain any band or artist names, you can publish anyway.
>
> If [Venue name] never has taggable bands or artists, a promotions rep can
> turn off this reminder on the venue's edit page.
>
> **[Publish anyway]** (split shows: **[Publish both anyway]**; editing a
> published show: **[Update anyway]**)

When the show has its own promoter, the second paragraph names the promoter
and says "the promoter's edit page". There is no link: turning the reminder
off should be deliberate, and the rep shouldn't leave the form. The warning
disappears once a band is tagged (or the venue or promoter changes to one that
doesn't remind). The override applies to that one save only and isn't stored.

## Show detail page warning

The detail page has no tagging UI. Clicking Publish on a draft with no tagged
bands shows the same warning at the top of the page, except the first
paragraph says "To tag one, edit the show and select its name in the event
name." Its button is **[Publish anyway]**.

## Backend

- Alembic migration adding `expects_band_tags` (server default true) to
  `venues` and `promoters`.
- `VenueCreate`/`VenueUpdate`/`VenueResponse` and the promoter schemas gain
  the field; the venue and promoter services save it.
- The show response gains `expects_band_tags`, resolved from
  `show.promoted_by`, for the detail page.

## Frontend

- `utils.ts`: `bandTagReminderApplies(...)`, shared by the form and the
  detail page: false for movie theaters and when `expects_band_tags` is off.
- `components/BandTagReminder.tsx`: the warning.
- `ShowForm.tsx`, `ShowDetail.tsx`, `VenueForm.tsx`, `PromoterForm.tsx`.
