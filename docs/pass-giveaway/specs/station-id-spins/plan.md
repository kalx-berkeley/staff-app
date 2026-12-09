# Implementation Plan: Station ID Spin Notifications

## Overview

KALX has about 2,250 station ID recordings in DAD. Some
are an artist or band saying "you're listening to KALX" ("COLA (Tim)",
"Dal Forno, Carla"). Others were produced by station volunteers ("Relax,
It's KALX", "KALX Word 20 Flibbertigibbet", "Bush: Deep Concern"). The
recordings are labelled legal (the FCC-required wording) or non-legal.

This feature tells the DJ, on the pass giveaway's DJ view, when they've just
played an artist we have a station ID from: "You just played *Birdforest* by
*Nemesis*. We have a Legal ID from Nemesis: *Nemesis (Joe)*, 0:07." It works
like the existing pass-pair spin notification.

Many artist names are shared by several bands (Nemesis, Legion, Inferno), so
each station ID artist carries a MusicBrainz identity and a confidence in it.
When the identity is unsure, the notification says the ID may be from a
different band with that name, and the DJ can optionally vote. Votes narrow
down which band it is over time. A DJ can also vote that a station ID isn't
from an artist at all.

There are two phases:

1. An offline enrichment script turns DAD's CSV export
   into an enriched CSV: whether each recording is from an artist, with what
   confidence, and which MusicBrainz artist. Its run is the starting point:
   the first upload to the app imports it once.
2. The pass giveaway feature: a Promotions → Admin page to upload the
   DAD's export as it is and correct the results, a nightly
   lookup of new names, the DJ notifications, and voting.

DAD's export is the only source of the recordings. Its
list changes over time (titles renamed to fix typos, new recordings), so
it's uploaded unedited whenever it changes, and every correction is kept in
the app, attached to something that survives the next export.

The export used to design this is `non-legal-and-legal-ids.csv` (columns
`TITLE`, `LENGTH` as `HH:MM:SS.s`, `Legal ID` as `True`/`False`). It isn't
committed.

Design agreed 2026-11-29. Built 2026-12-08 to 2026-12-09. Revised 2026-12-09 for re-exports and recordings
with several artists (decisions 3, 5, 7, 9, 14 to 16, 25 and 26).

## Decisions

| # | Question | Decision |
|---|---|---|
| 1 | What counts as an artist | Anyone who could show up as a Spinitron artist, including comedy and spoken word. Station IDs that aren't from an artist are the produced ones (jingles, KALX promos, political clips, cartoons, callers). |
| 2 | The `*** ` title prefix | A sorting trick in DAD. The script strips it and it means nothing. |
| 3 | How the list is refreshed | Whenever DAD's list changes, an admin uploads its export as it is (`TITLE`, `LENGTH`, `Legal ID`), never edited by hand. The app compares it with the recordings it has: new titles are added and missing ones removed. A renamed title is one removed and one added. No copy of the CSV is kept after the upload. |
| 4 | KALX's Spinitron play history | Not used. A KALX DJ having played a band is only a weak sign that a station ID is from that band. |
| 5 | Corrections | Made on the admin page and kept in the app, at two levels. **Artist corrections** (not an artist, which MusicBrainz artist) are attached to the artist's name, so every recording that reads as that name, now or after a re-export, shares them. **Title corrections** are attached to an exact title and say which artists it's from, replacing what the parser read ("Five - 6 - 7 - 8s" → "The 5.6.7.8's"; "Wareham, Dean (Galaxy 500, Luna, Dean & Britta)" → Dean Wareham, Galaxie 500, Luna, Dean & Britta), or that it's from no artist. Spins are matched on names, so a wrong name needs a title correction; an ID correction alone can't fix it. A title correction whose title is missing from the latest export is listed as orphaned, to move to the new title or delete. The CSV's override columns are only read once, by the first import. |
| 6 | Several recordings per artist | One notification per spin and artist, listing every recording with a Legal or Non-Legal badge. |
| 7 | Where lookups run | The first, full run was the script in `backend/scripts/`, on a laptop (MusicBrainz only, never Spinitron). After that the server looks up new names in a background job that runs only while no DJ is on air: the pre-recorded KALX Overnights slot. Names it doesn't finish wait for the next night. The lookup logic moves from the script into the app, and the script calls it. |
| 8 | Where the admin page lives | Its own page at `/pass-giveaway/promotions/admin/station-ids`, linked from the Promotions → Admin page (no nav entry). For site admins and Promotions admins (`get_site_or_promotions_admin`). |
| 9 | Re-uploads | Two levels. Recordings are replaced in full by each upload, and which artists each one is from is worked out again. Station ID artists (one per cleaned name) carry the lookup, confidences, corrections and votes, and are matched to existing artists by cleaned name, so they survive. A name the app hasn't seen waits for the nightly lookup. Artists left with no recordings are marked inactive, not deleted. |
| 10 | When to notify | See [Notification rule](#notification-rule). The thresholds were set from the Phase 1 run's confidence distribution: see [Thresholds](#thresholds). |
| 11 | What a vote records, and settling | See [Votes](#votes). A settling vote has to come from different voters. |
| 12 | What the DJ sees | Each recording's exact title (as in DAD), length, and Legal or Non-Legal badge, with legal recordings first, plus the spin's artist and song. |
| 13 | Next to the pass toasts | Shown by the same `SpinMatchNotifier`, with its own look. Dismissed per spin and station ID artist on the server, so dismissing clears it in every tab. Shown whether or not any passes are available. |
| 14 | Votes and corrections | Live only in the app. There's no CSV round trip: the admin page's CSV download is a report for reading, not for uploading back. An upload never changes votes or corrections. |
| 15 | Upload flow | Preview first (new and removed recordings, new names waiting for the nightly lookup, artists left with no recordings, title corrections the upload orphans, rows that failed to parse), then confirm. An audit log entry (`area="pass_giveaway"`) records who uploaded and the counts. The first upload may be the enriched CSV instead, which also imports its lookups and overrides. |
| 16 | Admin fixes | The admin page lists the station ID artists with a search, shows each one's candidates, possible misspelling and votes, sets or clears artist corrections, and queues a name to be looked up again. It also adds, edits and deletes title corrections and lists orphaned ones. Each change is audit-logged. |
| 17 | Analytics | One metric, "Station ID notifications shown", on the KALX Staff Analytics DJs tab. |
| 18 | Order of work | This spec, then Phase 1 (script), then setting thresholds from your run, then Phase 2 in three parts: the admin page with uploads, corrections and the nightly lookup; the DJ notifications and votes; analytics. Each part updates the KALX Staff Guide for what it adds. Changes are staged on `main` for you to commit. |
| 19 | No on-air DJ | Notifications still show and votes still count when nobody (or automation) is on air. The person voting is in the DJ studio, so they're allowed to. |
| 20 | Counting votes with no persona | Every vote with no on-air persona counts as a single voter, "studio, no DJ". |
| 21 | Matching on members | A full-name member (two or more words, not a generic note such as "Author" or "Cartoon") from `Band (Member)` or `Band - Member` becomes an alias. A spin of the alias brings up the band's station ID, labelled "*Andy Bell* of *Ride*". The alias has its own MusicBrainz identity and votes. |
| 22 | ISRC matching for pass toasts | Not in this project. It's a [follow-up](#follow-ups). |
| 23 | "Not an artist" votes | Every station ID notification has a quiet "This is a produced ID, not an artist" option. Two different voters (studio votes counting as one) who outnumber the yes votes settle it, and from then on the station ID never notifies. Admins see "Not an artist (by votes)" and can override it. Uploads don't replace it. |
| 24 | Exact names only | Spins match station ID artists, and titles match MusicBrainz artists, only when the names are the same (case, accents, punctuation and a leading "The" ignored), never allowing for typos. A name a letter off is usually a different band ("Feargasm" isn't "Eargasm"), and missing a notification is better than showing a wrong one. A misspelled title is fixed in DAD (see `possible_misspelling`). |
| 25 | Several artists in one recording | A recording can be from several artists ("Adigéry, Charlotte & Bolis Pupul", "Carr, Ian & Tweed, Karen"). A name joined by `&`, `and`, `/`, `x`, `vs` or `Last, First - Last, First` is split only when the lookup can tell: if the whole name is exactly a MusicBrainz artist it's one act ("Tegan & Sara", "Kool G Rap & DJ Polo"); otherwise, if every part is, each part is its own artist; otherwise it stays whole. A title correction covers what this gets wrong. A band's members are still aliases of the band (decision 21), not separate artists. |
| 26 | Collaboration spins | Not split. A spin matches on its whole artist name only, since collaboration spins ("A & B", "A feat. B") are rare at KALX. |

## Phase 1: enrichment script

`backend/scripts/enrich_station_ids.py`, written to the python-preferences
skill's conventions. It runs on a laptop:

```
venv/bin/python scripts/enrich_station_ids.py INPUT.csv OUTPUT.csv \
    [--cache station-ids-cache.sqlite] [--contact URL-or-email]
```

- **Input:** the raw export, or an enriched CSV from an earlier run.
  Override columns, and anything an earlier run already looked up, are
  carried over.
- **MusicBrainz:** one request per second at most, with a User-Agent that
  includes the contact. Every response is cached in the SQLite file, so the
  script can be stopped and restarted, and a re-run only fetches new names.
  A full first run takes about 1 to 2 hours.
- **After Phase 2:** the script's output is imported once, as the first
  upload (decision 15). From then on the server looks up new names
  (decision 7), so the script is only needed for a full re-lookup. Its
  lookup logic (searching, identifying, classifying and splitting) moves to
  `pass_giveaway/services/station_id_lookup.py`, which takes a `fetch`
  function, so the script and the server share it.

### Cleaning a title into a name

Applied in order. Each step that fires is noted in the row's `reasons`.

1. Strip the `*** ` prefix.
2. Strip variant notes: `(with music)`, `(w- music)`, `(voice only)`,
   `(vox only)`, `(voice)`, `[no music]`, `(short)`, `(long)`,
   `(alternate)`, `Version N`, `(Tune)`, `TUNE`, `KALX Tune`, language
   tags (`(French)`, `(spanish ID)`, `(English & French)`), years,
   `Legal ID`, `LID`, `NLID`, `Non-Legal ID`, `ID`, and trailing numbers
   (`Dead Milkmen 2`, `Mecca Normal-1`, `Ladysmith Black Mambazo2`).
3. Pull out a member: `Band (Member)`, `Band [Member]` and
   `Band - Member` (and `Band-Member` when both sides are names). Notes
   that aren't people, such as `(Cartoon)`, `(Author)`, `(Shout out)`,
   `(Undercover Presents)` or `(Frite Nite)`, are kept as notes, not
   members. A member in `Last, First` form is flipped.
4. Flip `Last, First` to `First Last`, allowing for messy spacing
   (`Watt,Mike`, `McDonald ,Country Joe`). `Bongos,The` becomes
   `The Bongos`, and `Carroll Band, The Jim` becomes
   `The Jim Carroll Band`.
5. Split words that were run together (`BlitzenTrapper`,
   `SharkAlleyHobos`) for searching. The unsplit form is also searched.
6. Titles containing U+FFFD (a character lost before the export) are
   searched with the character treated as a wildcard and are flagged.

### Classifying

Title signals:

- **Towards an artist:** a member was pulled out, `Last, First`, a short
  name with no sentence words.
- **Towards a produced ID:** KALX, 90.7, Radio, Station, Jingle, Caller,
  Promo, `KALX Word NN`, `You Too - KALX DJs`, a political prefix
  (`Bush:`, `Obama-`, `Romney`), cartoon names or `(Cartoon)`, and
  sentence-like titles (apostrophes, several lowercase words, `?` or
  `!`).

These are combined with the MusicBrainz artist search: whether there's an
exact or near-exact name match, its score, and how many candidates share the
name. The result is `is_artist` and `artist_confidence` (0 to 1). Short
common-word titles ("Riot", "Happy", "Arrow") get a low confidence even
with a MusicBrainz hit, because there's nearly always one.

### Identifying

- `candidates`: every MusicBrainz artist whose name matches (case,
  accents, punctuation and a leading "The" ignored), with ID, name,
  disambiguation and score. Only exact matches count: a name a letter or two
  off is usually a different band ("Eargasm" isn't Feargasm), and a missed
  notification is better than a wrong one. A character the export lost
  ("Adig�ry") stands for any one character.
- `possible_misspelling`: when a title has no exact match, the closest
  MusicBrainz name that is nearly the same (rapidfuzz ratio of 90 or more,
  six characters or longer), as `id|name|disambiguation`. It's only a list
  for checking and fixing titles in DAD ("King Brit" →
  King Britt), and it never counts as a match.
- When the title names a member, each candidate's band members (`artist-rels`)
  are fetched and checked against the member. A candidate with that member is
  chosen with high confidence.
- `musicbrainz_id`: the best candidate. `identity_confidence` is 1 for a
  single candidate or a member match, and lower the more same-named
  candidates there are.
- Each alias (decision 21) gets its own search, candidates and confidences.

- `override_artist_name`, when filled in, replaces every reading of the
  name from the title: the script searches MusicBrainz for it alone, and
  `artist_name` is it, or MusicBrainz's spelling of it. Members named in
  the title still count.

### Output columns

`TITLE`, `LENGTH`, `Legal ID` (unchanged), then `artist_name`,
`is_artist`, `artist_confidence`, `musicbrainz_id`,
`identity_confidence`, `candidates` (`id|name|disambiguation` joined by
`; `), `aliases` (`name|musicbrainz_id|identity_confidence|candidate ids`
joined by `; `), `reasons`, `possible_misspelling`,
`override_artist_name`, `override_is_artist`, `override_musicbrainz_id`.
The exact formats can change while the script is being built, as long as
the first import in Phase 2 reads the final one.

The script finishes by printing the distribution of both confidences, the
possible misspellings and the lowest-confidence rows. We use that output
to set the Phase 2 thresholds.

## Phase 2: pass giveaway feature

### Data model

A new Alembic migration. The models are in
`backend/app/models/station_id.py`.

- `station_id_artists`: `id`, `name`, `name_key` (normalized; one band
  per key, and an alias unique within its band, since a member can also
  have station IDs of their own), `alias_of_id` (FK to itself, for
  aliases), `readings` (how the titles spell the name, tried in order by
  the lookup), `member_readings` (the members its titles name; an upload
  that changes them queues the band again), `lookup_status` (`pending`,
  `done`), `looked_up_at`, `lookup_is_artist`, `artist_confidence`,
  `lookup_musicbrainz_id`, `identity_confidence`, `candidates` (JSON),
  `possible_misspelling` (JSON), `reasons`, `split_into` (JSON: for a joined
  name the lookup split, the part names), `override_is_artist`,
  `override_musicbrainz_id`, `active`, `created_at`, `updated_at`.
- `station_id_recordings`: `id`, `title`, `length_seconds`, `is_legal`.
  Titles aren't unique: the export has the same title on different
  recordings, and a few exact duplicates.
- `station_id_recording_artists`: (`recording_id`, `artist_id`) primary key.
  Which artists (bands, not aliases) each recording is from; rebuilt by
  each upload and by the nightly lookup.
- `station_id_title_corrections`: `id`, `title` (unique), `artist_names`
  (JSON list; empty means the title is from no artist), `created_by`
  (email),
  `created_at`, `updated_at`. Orphaned when no current recording has the
  title.
- `station_id_votes`: `id`, `artist_id`, `kind` (`same`, `different`,
  `not_artist`), `spin_id`, `spin_artist`, `spin_song`,
  `spin_release`, `spin_label`, `spin_isrc`, `spin_musicbrainz_id`
  (nullable, resolved from the spin), `resolution_attempted_at`,
  `persona_id` (nullable), `staff_id` (nullable), `voter_key` (the persona
  ID, or `studio`), `created_at`, `updated_at`. It's unique on
  (`spin_id`, `artist_id`), so voting again on the same spin changes the
  vote.
- `dismissed_station_id_matches`: (`spin_id`, `artist_id`) primary key,
  `dismissed_at`. Pruned like `dismissed_spin_matches`.

The first time each (spin, artist) notification is sent to a tracked DJ
view, a `station_id_notice` analytics event is recorded (ref the spin ID,
entity the artist), deduped against earlier events the way pass-pair spin
suggestions are. The analytics metric reads those events, so there's no
separate notices table.

### Votes

- **Same band / different band** votes are on the artist the spin matched,
  which can be a member alias (decision 21). They're recorded with the
  spin's MusicBrainz artist, worked out when the vote is cast; one that
  can't be is retried by the nightly job during KALX Overnights.
- **Not an artist** votes are on the band, since they're about the
  recordings, and stop its member aliases notifying too.
- One vote per spin and notification: voting again replaces it.
- A vote counts once per persona on air, and every vote with no persona
  counts as one voter, "studio" (decision 20). A signed-in staff member is
  recorded too, but doesn't change how votes count.

### Effective identity

`pass_giveaway/services/station_ids.py` works out each artist's result,
taking the first rule that applies:

1. `override_is_artist` is false: not an artist.
2. `override_musicbrainz_id`: that identity, settled.
3. Votes say not an artist: ≥2 distinct `voter_key`s voted `not_artist`,
   and they outnumber the distinct voters who voted `same`. Result: not an
   artist.
4. Votes settle a candidate: a candidate wins with ≥2 distinct voters voting
   `same` on spins that resolved to it, and no `different` votes for it. A
   candidate also wins when every other candidate has ≥2 distinct
   `different` voters.
5. Otherwise the lookup's `lookup_is_artist` and `lookup_musicbrainz_id`
   apply, with their confidences. A name still `pending` has no result
   yet, so it never notifies.

A vote whose `spin_musicbrainz_id` is blank only counts toward rule 3. It
counts toward rule 4 once it's resolved, which a nightly job retries
(`pass_giveaway/jobs.py`, listed in KALX Staff Admin).

### Uploads and the artists of a recording

`services/station_id_import.py` reads an upload. Only `TITLE`, `LENGTH`
and `Legal ID` are used, so a raw export and the enriched CSV both work.
Applying it:

1. Replaces the recordings with the upload's rows.
2. Works out each recording's artists: its title correction's
   `artist_names` if it has one, otherwise the names `parse_title` reads.
   The first reading that's already a band's `name_key` links to it
   ("Dead Milkmen 2" also reads as "Dead Milkmen"); otherwise a new
   `pending` band is created with the title's readings. A joined name
   ("Charlotte Adigéry & Bolis Pupul") is kept whole until the lookup has
   checked it (see below); one already checked and split uses its
   `split_into` parts.
3. Bands with no recordings left become inactive (with their aliases),
   and reactivate if a later upload brings them back.

Aliases (decision 21) come from the lookup, not the upload: a member
becomes an alias only when MusicBrainz confirms them, as in the script.

The first upload, when there are no station ID artists yet, may be the
script's enriched CSV. Then it also imports each row's lookup results
(`artist_name` as the name, the confidences, `candidates`,
`possible_misspelling`, `aliases`) as `done`, its `override_is_artist`
and `override_musicbrainz_id` as artist corrections, and its
`override_artist_name` as a title correction. Joined names are imported
`pending` instead, so the nightly lookup decides whether to split them
(the script doesn't split). When several rows for one artist give
different overrides, that's a preview error. Later uploads
ignore every column but the three above.

### Nightly lookup

A job in `pass_giveaway/jobs.py`, `station_id_lookups`, listed in KALX
Staff Admin, looks up `pending` names with the same logic as the script
(`services/station_id_lookup.py`):

- **When:** it wakes every 15 minutes, but does nothing unless the slot on
  air (`on_air_identity.on_air`) is KALX Overnights, the pre-recorded slot
  with no DJ, recognized by its Spinitron show title (a new
  `station_id_lookup_show_titles` setting, `OVERNIGHTS`). It looks names
  up in a worker thread, checks every 3 minutes that Overnights is still
  on, stops when it ends, and carries on the next night. Wake-ups that do
  nothing aren't written to the job log. Running it by hand in KALX Staff
  Admin also only works during Overnights.
- **How:** at most one MusicBrainz request per second, with the app's
  MusicBrainz User-Agent, cached in `external_api_cache`. A night clears
  dozens of names; after a normal re-export there are only a handful.
- **Splitting (decision 25):** for a joined name, the whole name is looked
  up first. If it has no exact match but every part has, and no part is a
  one-word name several artists share ("Sick And Tired" isn't "Sick" and
  "Tired"), the name gets `split_into` and is marked not an artist
  itself, its recordings are linked to the parts instead, and the parts
  are created (and looked up) like any other name.
- **Merging:** when the lookup's name is already another band's (a title
  that lost a character, "Adig�ry, Charlotte", found as Charlotte
  Adigéry), the new band is folded into the existing one, which keeps its
  corrections.
- **Looking up again:** the admin page can set a name back to `pending`,
  for example after its MusicBrainz entry was fixed.

### Matching spins

- Spinitron's cached spins (`SpinitronSpinCache`) also need to keep
  `release`, `label` and `isrc`, which matching needs but the cache doesn't
  store yet.
- A spin matches a station ID artist or alias when their `name_key`s are
  equal (decision 24), so matching is a lookup on the unique `name_key`
  column. A spin artist written `Last, First` is also looked up in its
  `First Last` form, flipped the same way the script flips titles. The
  spin's artist is never split into parts (decision 26).
  `is_band_name_match`, which the pass toasts use, isn't used here, because
  it allows for typos.
- A matched artist's notification lists every active recording linked to
  it, including recordings it shares with other artists.

#### Notification rule

For each matched artist:

1. Not an artist, or `artist_confidence` below `ARTIST_THRESHOLD` with no
   override: no notification.
2. Identity settled, or `identity_confidence` at or above
   `IDENTITY_THRESHOLD`: a plain notification.
3. Otherwise the server resolves the spin's MusicBrainz artist: ISRC lookup
   first, then a release plus artist search, cached in
   `external_api_cache` at one request per second (shared with the nightly
   lookup, in `services/musicbrainz_fetch.py`). The spin's artist is the
   one credited artist with the spin's artist's `name_key`.
   - If the spin resolves to the best candidate: a plain notification.
   - If it resolves to a candidate already voted out (≥2 distinct
     `different` voters): no notification.
   - Otherwise: a notification saying it "may be a different *Nemesis*",
     with the vote buttons.

#### Thresholds

Named constants, set from the Phase 1 run (2026-12-08, exact matches
only) over `non-legal-and-legal-ids-enriched-2.csv` (2,258 recordings,
1,581 of them artists):

- `ARTIST_THRESHOLD = 0.5`. Nothing scored between 0.378 and 0.5, and
  the script marks every row at 0.5 or above `is_artist`, so this is
  the script's own boundary. The low end above it (0.5 to 0.62) has a
  few produced IDs ("Obama-…", "KALX (Corp Radio Style)", "Old Time
  Radio"), but they only notify if a spin's artist has the same name,
  which is unlikely. Raising the threshold would drop real artists with
  no MusicBrainz match ("Allbrook, Nick (Pond)") along with them.
- `IDENTITY_THRESHOLD = 0.9`. Nothing scored between 0.745 and 0.9.
  Above the gap are exact matches with a single candidate (0.90) and
  member matches (0.97). Below it are matches picked by release count
  among several candidates (0.1 to 0.745, about 380 recordings). These go
  through spin resolution (step 3). That costs MusicBrainz lookups, not
  DJ prompts, because the vote buttons only show when the spin resolves
  to a different artist.

Rule 2 used to also let any single candidate through. The run matched
titles to near names then, and about half of those were a different band
("Eargasm" → Feargasm, "Tone Clones" → Stone Clones), so the script now
only takes exact matches (see [Identifying](#identifying)) and single
candidates clear `IDENTITY_THRESHOLD` like everything else. The numbers
above are from the exact-only re-run.

### Endpoints

Every endpoint uses `route_class=GuestRedactingRoute`.

- In `pass_giveaway/routers/on_air.py` (`/api/dj`), open to the DJ studio
  network the same way as `spin-matches`:
  - `GET /api/dj/station-id-matches`: the current matches, with recordings
    sorted legal first, `ambiguous`, the candidate's name and
    disambiguation, and this studio's earlier vote. The first time each
    (spin, artist) is sent, it records the analytics event.
  - `POST /api/dj/station-id-matches/dismiss` (`spin_id`, `artist_id`)
  - `POST /api/dj/station-id-matches/vote` (`spin_id`, `artist_id`,
    `kind`): credited to the on-air persona (`on_air_identity`) and to the
    signed-in staff member when there is one. A spin that's no longer
    among the recent spins is a 404.
  - These also go in the allowlist in
    `backend/tests/common/test_guest_access.py` and in SECURITY.md.
- In `pass_giveaway/routers/station_ids.py`
  (`/api/pass-giveaway/admin/station-ids`), behind
  `get_site_or_promotions_admin`:
  - `POST preview` (multipart CSV): the diff and parse errors.
  - `POST apply` (the same CSV): applies it and writes the audit entry.
  - `GET recordings?q=`: recordings by title, to pick one to correct.
  - `GET export.csv`: a report for reading, one row per
    recording and artist, with the effective identity, where it came from
    (lookup, correction or votes), the vote tallies and any possible
    misspelling. Uploads don't read it back.
  - `GET ?q=&filter=`: the artists, with each one's effective identity,
    candidates, possible misspelling, vote tallies, recordings and lookup
    status, plus the number of names waiting for the nightly lookup.
  - `PUT {id}/override`: sets or clears `override_is_artist`
    and `override_musicbrainz_id` (audited).
  - `POST {id}/lookup`: queues the name to be looked up again
    (audited).
  - `GET`, `POST`, `PUT` and `DELETE title-corrections`: the
    title corrections, each with whether it's orphaned (audited). Saving
    one re-links that title's recordings at once, and new names wait for
    the nightly lookup.

### Frontend

- `dj/SpinMatchNotifier.tsx` also polls `station-id-matches` (both through
  `dj/usePolledMatches.ts`) and shows station ID cards
  (`dj/StationIdCard.tsx`) with their own style:
  - **Content:** the spin's artist and song, plus "*Andy Bell* of *Ride*"
    for aliases, then each recording with its title, length and a
    Legal/Non-Legal badge.
  - **Ambiguous matches:** "This may be a different *X*" with "Same band" and
    "Different band" buttons.
  - **Every card:** a quiet "This is a produced ID, not an artist" link.
  - Dismissing works like the pass toasts. The calls are added to `api.ts`.
- `promotions/stationIds/StationIdsAdmin.tsx`, routed at `admin/station-ids` under
  `PassGiveawayAdminRoute` in `PassGiveawayApp.tsx`, with a card on the
  Admin page linking to it:
  - **Upload:** choose the export, review the preview, then confirm.
  - **Artists:** a searchable list with each artist's effective identity,
    where it came from (lookup, correction or votes), candidates (linked to
    MusicBrainz), possible misspelling, vote tallies, recordings and lookup
    status, plus correction controls and "Look up again". A filter shows
    the possible misspellings, to fix in DAD.
  - **Title corrections:** add one from a recording ("These are the
    artists in this recording"), edit or delete it, and see orphaned ones
    first, to move to the renamed title or delete.
  - **Download:** the report CSV.

### Analytics

`pass_giveaway/analytics.py` gets the "Station ID notifications shown"
metric on the DJs tab: a count (`station_id_notifications`) and a daily
chart (`station_id_notifications_per_day`, quiet days as 0) of
`station_id_notice` events, placed by their Pacific date (within minutes of
the spin's). Its ⓘ explains that each spin and artist is counted once,
the first time a DJ view receives it.

### Tests

- **Backend:**
  - Title cleaning (against real titles from the export).
  - Uploads: a raw export adds and removes recordings, keeps artists'
    corrections and votes by name, queues new names, and orphans title
    corrections; the first upload imports the enriched CSV.
  - Splitting: a whole-name match stays one act, all parts matching
    splits, and anything else stays whole.
  - The nightly lookup runs only while KALX Overnights is on air, and
    stops when it ends.
  - The effective identity rules, including studio votes counting as one
    voter and "not an artist" outnumbering yes votes.
  - Spin matching: equal `name_key`s match, a `Last, First` spin artist is
    flipped, and a name a letter off ("Feargasm" for "Eargasm") doesn't
    match.
  - The notification rule, with the MusicBrainz resolution mocked.
  - Upload preview and apply: votes survive, artists are marked inactive,
    settled results are kept, conflicting overrides in the first import
    are errors.
  - Title corrections, guest access allowlist, notice dedupe.
- **Frontend:** the station ID card (badges, legal first, alias label,
  ambiguous vote buttons, not-an-artist link) and the admin page's preview
  and confirm flow, corrections and orphaned title corrections. Follow the no-act()-warnings rules.

## Follow-ups

- **ISRC matching for pass toasts:** reuse the spin MusicBrainz resolver in
  `spin_match_service` to rule out a pass toast when the spin's and the
  tagged artist's MusicBrainz IDs differ, and to add one when a spin's
  recording credits a tagged artist under another name. Do it once Phase 2
  has shown how many spins carry ISRCs and how often they resolve.
- More station ID analytics (votes cast, identities settled by votes) if
  they turn out to be wanted.
