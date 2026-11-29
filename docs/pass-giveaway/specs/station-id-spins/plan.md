# Implementation Plan: Station ID Spin Notifications

## Overview

KALX has about 2,250 station ID recordings in its automation system. Some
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

1. An offline enrichment script turns the automation system's CSV export
   into an enriched CSV: whether each recording is from an artist, with what
   confidence, and which MusicBrainz artist.
2. The pass giveaway feature: a Promotions → Admin page to upload, review and
   export the list, the DJ notifications, and voting.

The export used to design this is `non-legal-and-legal-ids.csv` (columns
`TITLE`, `LENGTH` as `HH:MM:SS.s`, `Legal ID` as `True`/`False`). It isn't
committed.

Design agreed 2026-11-29.

## Decisions

| # | Question | Decision |
|---|---|---|
| 1 | What counts as an artist | Anyone who could show up as a Spinitron artist, including comedy and spoken word. Station IDs that aren't from an artist are the produced ones (jingles, KALX promos, political clips, cartoons, callers). |
| 2 | The `*** ` title prefix | A sorting trick in the automation system. The script strips it and it means nothing. |
| 3 | How the list is refreshed | A rare manual re-export. The script runs again offline, and an admin uploads the enriched CSV, which is loaded into database tables. No copy of the CSV is kept after the upload. |
| 4 | KALX's Spinitron play history | Not used. A KALX DJ having played a band is only a weak sign that a station ID is from that band. |
| 5 | Manual overrides | The enriched CSV has `override_is_artist` and `override_musicbrainz_id` columns that you fill in by hand. Re-running the script keeps them. |
| 6 | Several recordings per artist | One notification per spin and artist, listing every recording with a Legal or Non-Legal badge. |
| 7 | Where the script runs | `backend/scripts/`, run on a laptop with the backend venv. It calls MusicBrainz only, never Spinitron, so it can't use up the live system's Spinitron limits. |
| 8 | Where the admin page lives | Its own page at `/pass-giveaway/promotions/admin/station-ids`, linked from the Promotions → Admin page (no nav entry). For site admins and Promotions admins (`get_site_or_promotions_admin`). |
| 9 | Re-uploads | Two levels. Recordings are replaced in full by each upload. Station ID artists (one per cleaned name) carry the identity, confidences, overrides and votes, and are matched to existing artists by cleaned name, so votes survive. Artists left with no recordings are marked inactive, not deleted. |
| 10 | When to notify | See [Notification rule](#notification-rule). The thresholds are set from the script's confidence distribution after the Phase 1 run, not now. |
| 11 | What a vote records, and settling | See [Votes](#votes). A settling vote has to come from different voters. |
| 12 | What the DJ sees | Each recording's exact title (as in the automation system), length, and Legal or Non-Legal badge, with legal recordings first, plus the spin's artist and song. |
| 13 | Next to the pass toasts | Shown by the same `SpinMatchNotifier`, with its own look. Dismissed per spin and station ID artist on the server, so dismissing clears it in every tab. Shown whether or not any passes are available. |
| 14 | Votes and the CSV | Votes live in the database. The admin page exports the current data back to the enriched CSV format for the next offline run. An upload never replaces a vote-settled result with the script's guess, only with an explicit override. |
| 15 | Upload flow | Preview first (new, removed and changed artists, rows that failed to parse, conflicts with vote-settled results), then confirm. An audit log entry (`area="pass_giveaway"`) records who uploaded and the counts. |
| 16 | Admin fixes | The admin page lists the station ID artists with a search, shows each one's candidates and votes, and sets or clears overrides. Each change is audit-logged. |
| 17 | Analytics | One metric, "Station ID notifications shown", on the KALX Staff Analytics DJs tab. |
| 18 | Order of work | This spec, then Phase 1 (script), then setting thresholds from your run, then Phase 2. Changes are staged on `main` for you to commit. |
| 19 | No on-air DJ | Notifications still show and votes still count when nobody (or automation) is on air. The person voting is in the DJ studio, so they're allowed to. |
| 20 | Counting votes with no persona | Every vote with no on-air persona counts as a single voter, "studio, no DJ". |
| 21 | Matching on members | A full-name member (two or more words, not a generic note such as "Author" or "Cartoon") from `Band (Member)` or `Band - Member` becomes an alias. A spin of the alias brings up the band's station ID, labelled "*Andy Bell* of *Ride*". The alias has its own MusicBrainz identity and votes. |
| 22 | ISRC matching for pass toasts | Not in this project. It's a [follow-up](#follow-ups). |
| 23 | "Not an artist" votes | Every station ID notification has a quiet "This is a produced ID, not an artist" option. Two different voters (studio votes counting as one) who outnumber the yes votes settle it, and from then on the station ID never notifies. Admins see "Not an artist (by votes)" and can override it. Uploads don't replace it. |

## Phase 1: enrichment script

`backend/scripts/enrich_station_ids.py`, written to the python-preferences
skill's conventions. It runs on a laptop:

```
venv/bin/python scripts/enrich_station_ids.py INPUT.csv OUTPUT.csv \
    [--cache station-ids-cache.sqlite] [--contact URL-or-email]
```

- **Input:** the raw export, or an enriched CSV from an earlier run or from
  the admin page's export. Override columns, and anything an earlier run
  already looked up, are carried over.
- **MusicBrainz:** one request per second at most, with a User-Agent that
  includes the contact. Every response is cached in the SQLite file, so the
  script can be stopped and restarted, and a re-run only fetches new names.
  A full first run takes about 1 to 2 hours.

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
  punctuation and a leading "The" ignored), with ID, name, disambiguation and
  score.
- When the title names a member, each candidate's band members (`artist-rels`)
  are fetched and checked against the member. A candidate with that member is
  chosen with high confidence.
- `musicbrainz_id`: the best candidate. `identity_confidence` is 1 for a
  single candidate or a member match, and lower the more same-named
  candidates there are.
- Each alias (decision 21) gets its own search, candidates and confidences.

### Output columns

`TITLE`, `LENGTH`, `Legal ID` (unchanged), then `artist_name`,
`is_artist`, `artist_confidence`, `musicbrainz_id`,
`identity_confidence`, `candidates` (`id|name|disambiguation` joined by
`; `), `aliases` (`name|musicbrainz_id|identity_confidence|candidate ids`
joined by `; `), `reasons`, `override_is_artist`,
`override_musicbrainz_id`. The exact formats can change while the script is
being built, as long as the upload in Phase 2 reads the final one.

The script finishes by printing the distribution of both confidences and the
lowest-confidence rows. We use that output to set the Phase 2 thresholds.

## Phase 2: pass giveaway feature

### Data model

A new Alembic migration. The models are in
`backend/app/models/station_id.py`.

- `station_id_artists`: `id`, `name`, `name_key` (normalized, unique),
  `alias_of_id` (FK to itself, for aliases), `script_is_artist`,
  `artist_confidence`, `script_musicbrainz_id`, `identity_confidence`,
  `candidates` (JSON), `override_is_artist`, `override_musicbrainz_id`,
  `active`, `created_at`, `updated_at`.
- `station_id_recordings`: `id`, `artist_id` (FK to the band, not the
  alias), `title`, `length_seconds`, `is_legal`.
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
- `station_id_notices`: (`spin_id`, `artist_id`) primary key,
  `spin_start`, `first_sent_at`. This dedupes the analytics event and is
  pruned the same way.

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
5. Otherwise the script's `script_is_artist` and `script_musicbrainz_id`
   apply, with their confidences.

A vote whose `spin_musicbrainz_id` is blank only counts toward rule 3. It
counts toward rule 4 once it's resolved, which a nightly job retries
(`pass_giveaway/jobs.py`, listed in KALX Staff Admin).

### Matching spins

- Spinitron's cached spins (`SpinitronSpinCache`) also need to keep
  `release`, `label` and `isrc`, which matching needs but the cache doesn't
  store yet.
- A spin's artist is compared to every active station ID artist and alias
  with `is_band_name_match`, against both `First Last` and the original
  `Last, First` form.

#### Notification rule

For each matched artist:

1. Not an artist, or `artist_confidence` below `ARTIST_THRESHOLD` with no
   override: no notification.
2. Identity settled, or a single candidate, or `identity_confidence` at or
   above `IDENTITY_THRESHOLD`: a plain notification.
3. Otherwise the server resolves the spin's MusicBrainz artist: ISRC lookup
   first, then a release plus artist search, cached in
   `external_api_cache` at one request per second.
   - If the spin resolves to the best candidate: a plain notification.
   - If it resolves to a candidate already voted out (≥2 distinct
     `different` voters): no notification.
   - Otherwise: a notification saying it "may be a different *Nemesis*",
     with the vote buttons.

The thresholds are named constants, set after the Phase 1 run.

### Endpoints

Every endpoint uses `route_class=GuestRedactingRoute`.

- In `pass_giveaway/routers/on_air.py` (`/api/dj`), open to the DJ studio
  network the same way as `spin-matches`:
  - `GET /api/dj/station-id-matches`: the current matches, with recordings
    sorted legal first, `ambiguous`, and the candidate's name and
    disambiguation. The first time each (spin, artist) is sent, it writes
    `station_id_notices` and a tracking event.
  - `POST /api/dj/station-id-matches/dismiss`
  - `POST /api/dj/station-id-matches/vote` (`kind`): credited to the
    on-air persona (`on_air_identity`) and to the signed-in staff member
    when there is one.
  - These also go in the allowlist in
    `backend/tests/common/test_guest_access.py` and in SECURITY.md.
- In `pass_giveaway/routers/admin.py` (`/api/pass-giveaway/admin`),
  behind `get_site_or_promotions_admin`:
  - `POST station-ids/preview` (multipart CSV): the diff and parse errors.
  - `POST station-ids/apply` (the same CSV): applies it and writes the
    audit entry.
  - `GET station-ids/export.csv`: the enriched format, plus
    `settled_by_votes`, `yes_votes`, `no_votes` and `not_artist_votes`.
  - `GET station-ids?q=`: the artists, with each one's effective identity,
    candidates, vote tallies and recordings.
  - `PUT station-ids/{id}/override`: sets or clears overrides (audited).
- Uploads parse in `services/station_id_import.py`. When several rows for one
  artist give different overrides, that's a preview error.

### Frontend

- `dj/SpinMatchNotifier.tsx` also polls `station-id-matches` and shows
  station ID cards with their own style:
  - **Content:** the spin's artist and song, plus "*Andy Bell* of *Ride*"
    for aliases, then each recording with its title, length and a
    Legal/Non-Legal badge.
  - **Ambiguous matches:** "This may be a different *X*" with "Same band" and
    "Different band" buttons.
  - **Every card:** a quiet "This is a produced ID, not an artist" link.
  - Dismissing works like the pass toasts. The calls are added to `api.ts`.
- `promotions/StationIdsAdmin.tsx`, routed at `admin/station-ids` under
  `PassGiveawayAdminRoute` in `PassGiveawayApp.tsx`, with a card on the
  Admin page linking to it:
  - **Upload:** choose the file, review the preview, then confirm.
  - **Export:** download the current CSV.
  - **Artists:** a searchable list with each artist's effective identity,
    where it came from (script, override or votes), candidates (linked to
    MusicBrainz), vote tallies and recordings, plus override controls.

### Analytics

`pass_giveaway/analytics.py` gets the "Station ID notifications shown"
metric on the DJs tab: a count and a daily chart, placed by the spin's
Pacific date. Its ⓘ explains that each spin and artist is counted once,
the first time a DJ view receives it.

### Tests

- **Backend:**
  - Title cleaning (for the script, against real titles from the export).
  - The effective identity rules, including studio votes counting as one
    voter and "not an artist" outnumbering yes votes.
  - The notification rule, with the MusicBrainz resolution mocked.
  - Upload preview and apply: votes survive, artists are marked inactive,
    settled results are kept, conflicting overrides are errors.
  - Export round trip, guest access allowlist, notice dedupe.
- **Frontend:** the station ID card (badges, legal first, alias label,
  ambiguous vote buttons, not-an-artist link) and the admin page's preview
  and confirm flow. Follow the no-act()-warnings rules.

## Follow-ups

- **ISRC matching for pass toasts:** reuse the spin MusicBrainz resolver in
  `spin_match_service` to rule out a pass toast when the spin's and the
  tagged artist's MusicBrainz IDs differ, and to add one when a spin's
  recording credits a tagged artist under another name. Do it once Phase 2
  has shown how many spins carry ISRCs and how often they resolve.
- More station ID analytics (votes cast, identities settled by votes) if
  they turn out to be wanted.
