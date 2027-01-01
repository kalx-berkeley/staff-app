# KALX Staff App

- [KALX Staff App](#kalx-staff-app)
  * [Before Deploying](#before-deploying)
  * [Overview](#overview)
  * [Features](#features)
    + [Show & venue management](#show---venue-management)
    + [Pass allocation](#pass-allocation)
    + [Content safety: non-value-neutral language detection](#content-safety--non-value-neutral-language-detection)
    + [Lottery system](#lottery-system)
    + [Feature bin (new releases) matching](#feature-bin--new-releases--matching)
    + [KALX Live! matching](#kalx-live--matching)
    + [DJ on-air tools](#dj-on-air-tools)
    + [Staff experience](#staff-experience)
    + [Admin & operations](#admin---operations)
    + [KALX Staff Directory](#kalx-staff-directory)
    + [KALX Workforms](#kalx-workforms)
    + [KALX Staff Analytics](#kalx-staff-analytics)
    + [Short Links](#short-links)
    + [KALX Staff Guide](#kalx-staff-guide)
    + [Auth & integrations](#auth---integrations)
  * [Technology Stack](#technology-stack)
  * [Local Development](#local-development)
    + [Backend](#backend)
    + [Frontend](#frontend)
    + [Running Tests](#running-tests)
  * [Deployment](#deployment)
    + [Deploying by hand](#deploying-by-hand)
    + [Checking on deploys](#checking-on-deploys)
    + [Problem emails](#problem-emails)
    + [Deploy emails](#deploy-emails)
    + [When a deploy fails](#when-a-deploy-fails)
    + [Server settings](#server-settings)
    + [The GitHub token](#the-github-token)
  * [Architecture](#architecture)
  * [Configuration](#configuration)
    + [Backend Environment Variables](#backend-environment-variables)
    + [Airtable Schema](#airtable-schema)
  * [Project Structure](#project-structure)
  * [Maintenance](#maintenance)
    + [Logs](#logs)
    + [Restarting Services](#restarting-services)
    + [Health Check](#health-check)
    + [Database Migrations](#database-migrations)
    + [Troubleshooting Authentication](#troubleshooting-authentication)

The web application behind the KALX staff site. It hosts five sub-sites and a home page that
links to the ones the signed-in user can use:

- **Radio Pass Giveaway** (`/pass-giveaway/`), for managing radio station pass giveaways,
  coordinating between music venues, radio DJs, promotions staff, and station staff members
- **KALX Staff Directory** (`/directory/`), where staff look up each other's contact details,
  and each staff member has a profile page. Under construction, so it's only turned on in
  staging (`DIRECTORY_ENABLED`)
- **KALX Workforms** (`/workforms/`), where staff report their monthly work and department heads
  review it. Under construction, so it's only turned on in staging (`WORKFORMS_ENABLED`)
- **KALX Staff Admin** (`/admin/`), the scheduled jobs, audit log, short links and staging
  impersonation for every sub-site
- **KALX Staff Analytics** (`/analytics/`), metrics about every sub-site for a chosen time window

Short Links (`/go/<slug>`) redirect current staff to links that site admins manage in KALX Staff
Admin.

## Before Deploying

Update these values before deploying to production:

1. **`apache/sites/auth.conf`** and **`apache/sites/staff.conf`**
   - Fill in `YOUR_GOOGLE_CLIENT_ID`, `YOUR_GOOGLE_CLIENT_SECRET`
   - Fill in `YOUR_OIDC_CRYPTO_PASSPHRASE` (generate with `openssl rand -base64 32`)
   - The same three values must be set identically in **both** VirtualHost blocks

2. **`backend/.env`**
   - Set `DJ_STUDIO_NETWORK` to your actual DJ studio network CIDR
   - Set `CORS_ORIGINS` to your production domain
   - Configure Airtable credentials for user sync

3. **The server's deploy setup** — see [Deployment](#deployment) and `SETUP_GUIDE.md`

## Overview

The Radio Pass Giveaway sub-site provides three distinct user interfaces:

- **Promotions Staff View** (`/pass-giveaway/promotions`): Manage shows, venues, and pass allocation
- **DJ View** (`/pass-giveaway/dj`): Record pass winners and giveaway attempts during live broadcasts
- **Staff Member View** (`/pass-giveaway/staff`): Browse and claim staff passes to events

The app is mounted at `/pass-giveaway/` on the staff site, managed by the
[`apache/`](apache/) directory in this repo, which owns the Apache VirtualHost. The staff site's
home page at `/` is part of this app too: it links to each sub-site the signed-in user can use.

## Features

The pass giveaway's core workflow — create a show, allocate pass pairs, give them away on-air
or let staff claim them — is only part of what the app does. Some of the more notable features,
grouped by area (the pass giveaway first, then the other sub-sites):

### Show & venue management

- **Artist tagging in event names.** In the show form, promotions staff select any substring of
  the event name (e.g. the band's name inside `"Foo Fighters w/ Death Cab for Cutie"`) and a
  MusicBrainz artist search panel pops up at the selection; picking a result — or pasting a
  MusicBrainz artist URL — tags that exact span with the artist's MusicBrainz ID, type, country,
  and genre tags (`frontend/src/pass-giveaway/components/BandAnnotator.tsx`).
- **Enriched show names.** Anywhere a tagged event name is displayed, the tagged spans become
  clickable: a popup shows a live Wikipedia extract (via MusicBrainz → Wikidata → Wikipedia), the
  artist's genre tags (click one to filter the show list by that genre), icons linking to the
  artist's homepage, Bandcamp, Discogs, lyrics, free streaming and SoundCloud pages (whichever
  MusicBrainz lists), and a MusicBrainz link
  (`frontend/src/pass-giveaway/components/EnrichedShowName.tsx`). If a show has no genre set, the app
  falls back to looking up the artist's MusicBrainz tags automatically.
- **Band tag reminder.** Publishing a show with no bands tagged in its event name stops at a
  warning with a "Publish anyway" button, since untagged shows miss spin matches, feature bin and
  KALX Live! badges. Movie theaters never remind, and a venue or promoter can turn it off.
- **Full show lifecycle** — draft → published → closed — plus soft-delete/undelete for shows,
  venues, and promoters, recoverable from the admin panel.
- **Auto-close scheduling.** A show can be set to close itself automatically at a planned date and
  time; the app emails the venue's guest list at that moment without anyone having to close it by
  hand. Shows that go unclosed past their date get a daily nag email to the venue owners instead.
- **Venue logo upload** with server-side validation, resizing, and re-encoding, optionally with
  the venue's name shown next to the logo on the DJ pages.
- **Promoters** can be a venue's default promoter or be set per show, with their own contacts and
  notification recipients. A show belongs to its promoter's **KALX promotions reps**, or its
  venue's when it has no promoter, and those reps get its emails. A staff Venues page lists each
  venue's reps, searchable by venue, rep name or email, and links to the staff Shows page
  filtered to that venue. A venue's or promoter's contacts are hidden from promotions staff who
  aren't its reps, behind a warning naming the reps to work with. Site admins can restrict them
  further, so only its reps and site admins get them at all.
- **New Show Defaults.** A venue's or promoter's defaults (pass pairs, staff pass adjustment,
  on-air description, caller special instructions, staff instructions, lottery, DJ pre-assignment
  blackout and planned close) are filled into its new shows, the promoter's replacing the venue's.
  Staff instructions are shown only to staff on the staff show page, never to DJs or guests.
  Venues and promoters also hold show sourcing instructions: notes for promotions on how to find
  out which shows they'll give passes for.
- **Movie theaters.** A venue can be a movie theater, whose shows have a movie rating instead of
  an age restriction, and whose new shows get the film genre. Wheelchair accessibility can be
  Unknown.
- **Staff passes on another date.** A venue can set "Days from the on-air show to the staff
  show", so each new show there becomes two: an on-air show with the pass pairs and a staff show
  with the staff passes on the offset date.
- **Passes called in.** A venue or promoter can turn on "Track when I've called in the passes",
  giving a closed show's guest list a Mark Passes Called In button and a reminder until it's
  clicked, for venues where the rep phones the guest list in.
- **Shows lists** sort by show or close date, and keep their filters and scroll position in the
  URL so Back restores them (the venue and promoter lists too).
- **Win frequency limit.** A venue can limit how often the same caller can win there, checked
  against the winner's phone number as soon as the DJ enters its 10th digit. A promoter's limit
  replaces the venue's for its shows. A venue can share another venue's limit, so wins anywhere in
  the venue family count against one limit, and the DJ's warning names the sister venues.
  Promotions can link one caller's phone numbers (Linked Callers on Promotions → Admin, which
  suggests similar names with different numbers, and winners who share a caller ID), so the limit
  checks all of them, or fix a winner's mistyped name, phone number or email there.
- **DJ pre-assignment blackout window** — a venue (or an individual show) can forbid DJs from
  reserving a pass pair within N days of the show's close date, to keep last-minute reservations
  from crowding out the giveaway.
- **Pre-assignment date restricted to the on-air schedule.** Both the staff self-reservation flow
  and promotions' "Pre-assign to DJ" box check the cached Spinitron schedule and restrict the date
  picker to dates the chosen DJ persona (or Specialty Music Show or Talk & Info Show) is actually on
  air, with an override for exceptions and a warning when a picked date doesn't match.
- **"Suggest" a DJ for pre-assignment.** From the "Pre-assign to DJ" box on
  `/promotions/shows/:id`, suggest a DJ by on-air date (reversing the cached Spinitron schedule) or
  by genre (matching Sublist DJs and their Specialty Music Shows against the show's genres, from
  staff's own genre preferences). Accepting a suggestion with a known date auto-saves and advances to the
  next available pass pair.

### Pass allocation

- **Staff pass adjustment.** A show gets one staff pass per pass pair by default; promotions can
  raise or lower that under Advanced on the show form, down to no staff passes.
- **Hand-entered winners.** Under Advanced, promotions can enter on-air and staff winners by hand,
  for carrying winners over from a cancelled, postponed or moved show. They skip the win frequency
  limit and the lottery, and no one is notified.
- **Tabler passes** for the Publicity department at co-announce shows. They come out of the
  show's staff passes (2 by default when Co-Announce is checked), are first come, first served,
  and never have a +1 guest, an alternate list or a lottery. Tablers appear on the guest list as
  "KALX Co-Announce Table". A set number of days before the close, unclaimed tabler passes open
  to all Staffers. A show can require its tablers to be students. The Publicity department heads
  get an email when a tabler claims or releases one, and site admins can release them.
- **Under-21 staff and 21+ shows.** Airtable's birth year (never shown to anyone) keeps staff who
  will be under 21 on the show date from getting staff or tabler passes, lottery entries,
  alternate spots or +1 guests for 21+ shows, and warns those who might be.
- **Staff pass alternate list.** Once every staff pass is held, staff can join an ordered
  alternate list, and freed passes go to the next alternate automatically, with an email. Staff can
  also put their +1 guest on the alternate list, choosing whether they'll still attend if their
  guest has no pass when the show closes. Waiting guests get freed passes behind staff alternates.
- **Leave of absence.** Leave dates synced from Airtable stop staff from claiming a pass, entering
  the lottery or joining the alternate list for a show their leave covers, and warn promotions
  when pre-assigning a pass pair to a DJ on leave.
- **Show close emails.** When a show closes, each person gets one email covering every outcome,
  and staff pass winners get a reminder that they're on the guest list, with the show's time and
  staff instructions. A venue or promoter can have the +1 host and alternate emails held until a
  KALX promotions rep sends them from the show page, giving the rep time to ask the venue for
  more passes first. Auto-closed shows are recorded in the audit log.

### Content safety: non-value-neutral language detection

KALX is a non-commercial station, so on-air copy about a show can state facts but can't praise
the band, promote the show, or tell listeners to go. As promotions staff type the on-air
description, the app flags language that reads as promotional rather than neutral
(`backend/app/pass_giveaway/services/language_analysis_service.py`):

- A curated lexicon catches endorsement words ("legendary," "unforgettable"), comparative/
  superlative claims ("the best," "unrivaled"), calls to action ("don't miss," "grab your"),
  station hype ("we're thrilled"), and a hard rule that it's "passes," never "tickets."
- A VADER sentiment pass catches other positively-charged words the lexicon doesn't list, while
  filtering out band/venue names and ordinary giveaway vocabulary ("free," "winner," "support")
  so they aren't mistaken for opinions.
- All-caps "shouting" and excessive exclamation points are flagged too.
- Every finding is advisory — a suggestion staff can dismiss, never a hard validation error,
  since band names and genre vocabulary can trip the heuristics.

### Lottery system

Shows can allocate passes by lottery instead of first-come giveaway/claiming
(`backend/app/pass_giveaway/services/lottery_service.py`). Staff and DJs enter separately during a configurable
window after the show is published:

- Staff entrants can request to bring a guest, and can mark that they'll only attend *with* that
  guest — in which case, if no guest pass is available, their own pass is returned to the pool for
  someone else.
- DJs enter for a specific on-air shift/date (optionally for a Specialty Music Show; staff
  members of a Talk & Info Show can enter for that show), and winners get their pass pair
  pre-assigned automatically.
- Staff lottery losers join the alternate list in the order they entered, and their result email
  gives their position.
- The draw runs itself the moment the window closes (or can be triggered manually from the admin
  panel), and every entrant gets one of eight distinct outcome emails explaining exactly what
  happened to them and their guest.

### Feature bin (new releases) matching

KALX's "feature bin" — recently added releases — lives in a public Google Sheet. The app syncs it
nightly and fuzzy-matches feature-bin artists against tagged show artists (or, failing that, the
event name itself) so a show gets a **★ Feature Bin** badge when a performer has a new release in
the library, complete with the release's dot-color status and a listen link
(`backend/app/pass_giveaway/services/feature_bin_service.py`).

### KALX Live! matching

KALX Live! — the station's weekly in-studio live band performance — is scheduled on a public
Google Calendar. The app syncs it nightly as an ICS export and fuzzy-matches KALX Live! bands
against tagged show artists (or, failing that, the event name itself), so a show gets a
**🤘🏽 KALX Live!** badge when a performer recently was, or will be, on KALX Live! (within a
two-month lookback, with no limit on future dates), complete with the performance date(s)
(`backend/app/pass_giveaway/services/kalx_live_service.py`).

### DJ on-air tools

- **On-air identity, not a typed DJ name.** The DJ pages work out who is on air from the
  Spinitron schedule and recent spins, show it in a banner (offering an early switch when the next
  DJ starts early), and credit every giveaway, attempt and reservation to that persona or show.
  A pre-recorded slot or no DJ is called out. Promotions, staff and the music show editor pick
  Spinitron personas and shows rather than typing names.
- **On-air giveaways** limited to one pair per show per DJ in a 4-hour shift window, so a single
  shift can't sweep a show's pool. The DJ Shows page dims shows the DJ has already given a pair away for this shift, and warns
  before opening a show whose remaining pairs are all pre-assigned to other DJs. An "available
  passes" filter shows only the shows the DJ can give away a pair for now.
- **Never announced icon.** Shows nobody has given passes away for or pressed Tried on get a 🎙️ on
  the DJ Shows page, with a sort that puts them first, soonest to close at the top.
- **Caller ID.** A studio agent on the DJ studio Mac (`studio-agent/`) reads the two studio phone
  lines. The giveaway page lists each line's latest call from the last 15 minutes, where a tap
  fills in the winner's number and a caller who won there too recently gets a warning. Every DJ
  page names a KALX staff member who's calling. It's off until `CALLER_ID_ENABLED` is on.
- **Abusive callers list.** DJs and admins keep a list of numbers with notes, and the DJ pages
  sound an alert and warn the DJ not to answer when one rings.
- **Station ID notifications.** When a DJ plays an artist KALX has station IDs from, the DJ pages
  list the recordings to find in DAD, the station's automation system, with Legal IDs first. When
  several bands share the name, DJs can say whether it's the same band, and votes from two
  different DJs settle it.
- **Failed-attempt logging** — a DJ can press Tried ("I'm off the mic") to note that they
  announced a show but got no callers, which shows up in the guest-list email to the venue. A DJ
  who leaves the giveaway page without pressing Give Away or Tried is asked whether nobody called
  in.
- **Closed-show notice.** A show that has closed, or is past its planned close time, says "Don't
  announce this show on air" instead of offering the giveaway, even in an old tab.
- **The KALX call-in number** is on the DJ show page, so DJs can read it out.
- **Winner corrections** — the DJ who recorded a winner can correct their name, phone and email
  within 4 hours of the giveaway and before the show closes.
- **Clothespin** reserves one unclaimed pass pair for today under the on-air identity, and
  Release Reservation gives a pre-assigned pair back. Reserved pairs show their reservation date.
- **DJ view preview** — promotions staff away from the DJ studio can see the DJ pages and the
  giveaway form as DJs see them, view only: Give Away and Tried are turned off.
- **Spinitron on-air schedule sync** — the app polls Spinitron's schedule API every hour (12-hour
  lookahead, also refreshed immediately on startup) and caches who's on air and when each show
  changes over, which feeds the on-air identity.
- **Live spin-match notifications** — polling `GET /api/dj/spin-matches` roughly every 30 seconds,
  the DJ view fuzzy-matches recently played Spinitron spins against the tagged bands of shows the
  on-air DJ can still give passes away for (`backend/app/pass_giveaway/services/spin_match_service.py`, reusing the feature bin's rapidfuzz approach)
  and pops up a dismissible toast with the artist, show, date, and a link straight to that show's
  giveaway page — so a DJ can catch a match and give tickets away in the next mic break. The
  Spinitron API itself is only re-polled once the cached spins are over a minute old, and a given
  spin is never surfaced more than once.
- **Winner phone-number lookup**, restricted to the station office network or promotions staff and
  rate-limited per IP, so whoever answers the phone can verify a caller's story and release their
  passes back to the pool if it checks out. Wins from closed shows are listed too, but can't be
  released.

### Staff experience

- Self-service pass claiming with an optional guest, including "only attend with guest" logic and
  a notification email if another staff member's claim bumps a pending guest. Staff can add a
  guest after claiming, or remove their guest while keeping their own pass.
- An "available passes" filter on the staff Shows page that shows only shows with staff passes
  left to claim.
- People who can reserve pass pairs for their on-air shift see the pairs each show has left on the
  staff Shows page, with a filter for them. Reservations keep working when Spinitron is down, from
  the last schedule fetched.
- **My Passes** lists the staff member's passes (for every identity they have, including their
  DJ personas and shows), hiding shows more than 7 days ago behind a control. A show they hold a
  pass for links there, and each claimed pass can be added to Google Calendar or downloaded as an
  `.ics` file, in Pacific time.
- Per-user notification preferences (email on/off), honored by every email the app sends.
- **Genre preferences** — staff can pick the genres they like from their profile, autocompleting
  from genres already in use on shows; used to power promotions' pre-assignment suggestions above.
- Staff pages for Specialty Music Shows (with DJ members) and Talk & Info Shows (with staff
  members, who can reserve on-air pass pairs for the show without being DJs).

### Admin & operations

- **KALX Staff Admin** (`/admin/`) holds the admin tools shared by every staff site: the job
  dashboard, the audit log and user impersonation. Site admins (department heads, Paid Staff and
  anyone in `SITE_ADMIN_EMAILS`) can use all of it. Promotions admins (the Promotions department)
  can see the jobs without running them, and the pass giveaway's audit log entries. Both can use
  the pass giveaway's own admin page. Site admins also manage Short Links and the directory's DJ
  Quiz deadlines there.
- **Job dashboard** for every scheduled task in every staff site (Airtable sync, feature bin sync,
  KALX Live! calendar sync, Spinitron schedule, persona and DJ shift syncs, station ID lookups,
  stale pre-assignment cleanup, unclosed-show notifications, workforms refresh and emails,
  analytics rollup) with manual "run now" buttons. Failing and overdue jobs are marked and listed
  first. The studio agent's caller ID status is shown there too. The pass giveaway's own admin
  page has dashboards of every pending auto-close and lottery job with live countdowns.
- **Promotions → Admin** (the pass giveaway's admin page) also re-credits giveaways to the right
  DJ persona or show, picks who gave away hand-entered winners, and holds Linked Callers and the
  abusive callers list.
- **Station IDs page** (from Promotions → Admin), where admins upload DAD's station ID export, see
  which artists each recording is from, and correct them. Corrections survive later uploads, and
  new names are looked up on MusicBrainz while KALX Overnights is on air.
- **Audit log viewer**, paginated and filterable by event type, area, role, actor and date range —
  every giveaway, release, upload, and email send is logged with full details.
- **User impersonation** (staging only) — an admin can act as another user, or
  simulate the DJ studio network or station office network, to test role-specific views without
  borrowing real credentials.
- **Test-data seeding** (staging only) for populating a staging environment with sample venues and
  shows.
- **In-app feedback / bug report tool** that captures the current page and logged-in user and
  emails it straight to the webmaster.
- **Problem emails** tell the webmaster when a page or scheduled job starts failing, or an outside
  service stays down, and when it recovers (see [Problem emails](#problem-emails)). A public
  [health check](#health-check) lets an outside monitor notice when the site itself is down.
- **Reload after a deploy.** Open tabs, like the one left open in the DJ studio, notice a new
  deploy and reload on the next page change or when idle, offering a Reload button until then.

### KALX Staff Directory

- A searchable, sortable, filterable table of current staff: photo, name, pronouns, DJ name,
  email, phone, departments, status, and titles and roles, all from the nightly Airtable sync.
  The search and filters are kept in the URL so a view can be shared, and each person has a
  shareable page at `/directory/<id>`. DJ names link to Spinitron, and staff on leave are set
  apart.
- **Profile pages** at `/directory/me` (site admins can open anyone's) show more than the
  directory does, the Sublist DJ requirements with their evidence, and a year of workforms. The
  workforms requirement doesn't count until KALX Workforms opens. The edit form writes back to
  Airtable once `AIRTABLE_STAFF_EDIT_ENABLED` is on.

### KALX Workforms

- Staff build each month's workform from entries (hours, description and an optional date) per
  department, choosing from each department's predefined work types, and submit it to the Airtable
  workforms table. It shows whether the 6-hour monthly minimum is met, except in months a leave of
  absence overlaps.
- Department heads approve or deny their department's hours, manage its work types, and see a
  People tab of who has reported hours there recently. Site admins get read-only views of anyone's
  workforms.
- Reminder and review emails, with per-user settings, are sent only when
  `WORKFORMS_EMAILS_ENABLED` is on.

### KALX Staff Analytics

- Pass giveaway, short link and site usage metrics for site admins and promotions admins, for a
  chosen time window (defaulting to This month), each with an explanation of what it measures
  and an ⓘ per table column. Pass giveaway metrics are placed by the show's date. Tabs cover an
  overview, venues, DJs (grouped by persona or show), on-air winners (with per-winner pages and
  win-limit blocks, grouping similar spellings of a name), KALX promotions reps (including who
  posts each venue's shows), short links, studio calls (by line, day and hour, and from abusive
  callers) and usage. Every section has a shareable anchor.
- It tracks signed-in active days, DJ studio and station office sessions, "I'm off the mic" page
  visits, spin match popups, station ID notifications, studio calls and `/go/` redirects, and
  rolls old events up to daily counts after 13 months.

### Short Links

- Site admins manage `/go/<slug>` links in KALX Staff Admin, and only current staff can follow
  them. Someone signed in with a Google account that isn't their KALX one can log out, switch
  accounts and land back on the short link.

### KALX Staff Guide

- Task-by-task help for the staff site at `/guide/`, with short screen-recorded clips of each task.
  Pages on the site have a Help link to their guide page, and DJ studio and station office guests
  can read it without a login. It's a separate static site, built from [`guide/`](guide/README.md).

### Auth & integrations

- Three-tier role model (promotions / staff / DJ) computed from Airtable-sourced staff lifecycle,
  status and department, with two separate trusted-network bypasses (the DJ studio and the station office)
  so those locations don't need Google logins, backed by a defense-in-depth check that rejects any
  request Apache didn't actually authenticate.
- Nightly syncs from **Airtable** (staff directory), **Google Sheets** (feature bin), a **Google
  Calendar** (KALX Live!), and on-demand lookups against **MusicBrainz**, **Wikipedia**, and
  **Spinitron** (on-air DJ personas).
- Email delivery through the server's local SMTP relay that never silently drops a message, with
  staging mail suppressed except to the webmaster so feedback still works during testing.

## Technology Stack

**Backend:**
- Python 3.11+ with FastAPI
- SQLAlchemy ORM with SQLite database
- Uvicorn ASGI server, managed by systemd user service

**Frontend:**
- React 18+ with TypeScript and Vite
- Deployed as static files served by Apache

**Authentication:**
- Apache `mod_auth_openidc` for Google OAuth2 (all users except DJ studio network)
- DJ studio network IPs authenticate by source IP — no Google login required from the studio

**Infrastructure:**
- Apache 2.4+ with SSL (serves frontend, reverse proxies API)
- GitHub Actions for the tests; the server deploys itself with systemd timers

## Local Development

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API docs: http://localhost:8420/docs

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend: http://localhost:3000/pass-giveaway/

### Running Tests

```bash
# Backend
cd backend
TZ=America/Los_Angeles pytest --cov

# Frontend
cd frontend
npm test
```

## Deployment

The server deploys both environments itself, and GitHub has no access to it.
A systemd service, `staff-app-deploy@<environment>`, fetches the code from
GitHub, builds the frontend, installs everything and restarts the backend.
Only what starts it differs:

| Environment | What it deploys | When |
|---|---|---|
| Staging | The newest commit on `main` | Within about 5 minutes of its tests passing (`staff-app-deploy-staging.timer` checks every 5 minutes) |
| Production | The newest release, the one GitHub marks "Latest" | 3:51am Pacific, while no live DJs are using the system (`staff-app-deploy-production.timer`) |

A commit is only deployed once its **Run Backend Tests**, **Run Frontend
Tests** and **Build Staff Guide** checks have passed in GitHub Actions. To release, publish a GitHub
release: it goes live in production the next night.

The design, and the one-time server setup, are in
`docs/deployment/specs/server-side-deploy/plan.md`. The code is in `deploy/`
and the units are in `systemd/`.

### Deploying by hand

SSH into the server as `staff-app`, then:

```bash
# Deploy the newest release to production now, if it isn't live yet
systemctl --user start staff-app-deploy@production

# Redeploy the release that's already live
~/staff-app-deploy/production/fetch.py production --force

# Go back to an older release (the older release's code must work with the
# current database: migrations aren't undone)
~/staff-app-deploy/production/fetch.py production --ref v1.12.2 --force

# Redeploy staging's newest commit, for example after fixing a failed deploy
~/staff-app-deploy/staging/fetch.py staging --force

# Say what would be deployed, without changing anything
~/staff-app-deploy/production/fetch.py production --dry-run
```

Deploying by hand during live DJ hours restarts the backend for everyone on
the site. `systemctl --user start` waits until the deploy finishes and emails
if it fails, like the nightly run. Running `fetch.py` directly shows the
deploy's output on screen instead, and sends no failure email.

### Checking on deploys

```bash
systemctl --user list-timers 'staff-app-deploy-*'      # when each deploy runs next and last ran
journalctl --user -u staff-app-deploy@production       # production deploy logs
journalctl --user -u staff-app-deploy@staging          # staging deploy logs
cat ~/staff-app-production/DEPLOYED_VERSION            # what's live
```

Runs that find nothing to deploy log nothing, apart from systemd's own line
saying the service ran.

### Problem emails

While the app is running, it emails `WEBMASTER_EMAIL` when something starts
going wrong: a page failing, a scheduled job failing or not running, or an
outside service (Spinitron, Airtable, MusicBrainz) being down for about an
hour. There's one reminder a day while it lasts, and an email when it stops.
KALX Staff Admin's Scheduled Jobs shows failing and overdue jobs too.

Any `logger.error` counts, so code that handles a failure only needs to log
it. The rules are in `docs/common/specs/problem-alerts/plan.md`. The app can't
email when it, or the server, is down, so also monitor
[`/api/health`](#health-check) from outside.

### Deploy emails

Deploy emails go to `WEBMASTER_EMAIL` (from that environment's `.env`) through
the server's local SMTP relay.

| Event | Email |
|---|---|
| A deploy fails (either environment) | Yes, with what happened and the end of the log |
| Production deploys a new release | Yes |
| The newest release's tests failed | Yes, each night until a newer release passes |
| The tests never ran for the newest release's commit | Yes, each night until a newer release passes |
| The release marked "Latest" is older than what's live | Yes |
| Production's nightly run can't reach GitHub | Yes |
| GitHub rejects the token | Yes, at most once a day |
| A staging commit's tests failed, or are still running | No (GitHub emails about failed runs) |
| The newest release's tests are still running at 3:51am | No (it deploys the next night) |
| Staging can't reach GitHub | No (it catches up on a later run) |

The same failure isn't emailed again within 12 hours.

### When a deploy fails

- **Production** rolls itself back: it restores the database backup taken just
  before the deploy and puts back the previous code. The failure email says
  whether that worked or production may be down. The nightly run tries the
  release again the next night.
- **Staging** is left as it is, for you to look at. It doesn't try that commit
  again until `main` has a newer commit, or you redeploy it with `--force`.

Every deploy backs up the database first, to
`backend/data/backup_<date>_<time>.db`.

### Server settings

Each environment's settings are in `~/staff-app-<environment>/backend/.env` on
the server, and are edited by hand. Deploys only ever change `APP_VERSION`.
After changing a setting, restart that backend, for example
`systemctl --user restart staff-app-backend-production`. When a release needs a
new setting, add it to production's `.env` before the release deploys.

### The GitHub token

The server uses a read-only GitHub token so GitHub doesn't throttle its checks.
It allows 5,000 API requests an hour instead of 60. When it expires, deploys
carry on without it, and an email says to replace it:

1. In GitHub, make a fine-grained personal access token with **Repository
   access: Public repositories (read-only)** and no permissions added. It can
   only read what anyone can see.
2. On the server, as `staff-app`, run
   `install -D -m 600 /dev/stdin ~/.config/staff-app-deploy/github-token`, paste
   the token, then press Enter and Ctrl-D.

## Architecture

```
Client
  │
  ├─► auth.kalx.berkeley.edu (Apache, port 443)
  │     │  mod_auth_openidc: handles Google OAuth2 callback (/redirect_uri)
  │     │  OIDCCookieDomain .kalx.berkeley.edu: session cookie shared with staff site
  │     └── Redirects direct visits → staff.kalx.berkeley.edu
  │
  └─► staff.kalx.berkeley.edu (Apache, port 443)  [apache/ — this repo]
        │  mod_auth_openidc: validates shared session cookie; initiates login via auth site
        │  Sets X-Forwarded-User header from OIDC email claim
        │
        └── /  [staff-app — this project: one React SPA for the whole site]
              │
              │  /                →  home page linking to each sub-site
              │  /pass-giveaway/  →  Radio Pass Giveaway sub-site
              │  /directory/      →  KALX Staff Directory sub-site
              │
              │  Authentication (Apache layer):
              │    DJ studio network IP  → authenticated without OIDC
              │    No OIDC session + non-DJ IP → redirect to Google login
              │    Valid OIDC session   → authenticated
              │
              │  Passes to backend:
              │    X-Forwarded-User: OIDC email (absent for DJ-network-only requests)
              │    X-Forwarded-For: real client IP (set by mod_proxy)
              │
              ├── Static files  →  /home/staff-app/staff-app-production/frontend/dist/
              │                    (staging: /home/staff-app/staff-app-staging/frontend/dist/)
              │
              └── /api/*  →  Uvicorn (127.0.0.1:8420, staff-app user)
                                (staging: 127.0.0.1:8421)
                                              │  Defense-in-depth: 400 if neither
                                              │  X-Forwarded-User nor DJ network IP present
                                              └── SQLite database
```

**Authentication flow:**
1. Staff/promotions users: `staff.kalx.berkeley.edu` → mod_auth_openidc redirects to Google →
   callback at `auth.kalx.berkeley.edu/redirect_uri` → session cookie on `.kalx.berkeley.edu` →
   redirected back with session accepted.
2. DJ studio IPs: Apache marks request as `IS_DJ_NETWORK` and allows through without OIDC;
   backend verifies IP is in `DJ_STUDIO_NETWORK` via `X-Forwarded-For`.
3. Unauthenticated non-DJ IPs: always redirected to Google OIDC — no anonymous access.

## Configuration

### Backend Environment Variables

| Variable | Description | Default |
|---|---|---|
| `DATABASE_URL` | SQLite path | `sqlite:///./staff-app.db` |
| `DJ_STUDIO_NETWORK` | DJ studio CIDR | `192.168.1.0/24` |
| `AIRTABLE_API_KEY` | Airtable API key | — |
| `AIRTABLE_BASE_ID` | Airtable base ID | — |
| `AIRTABLE_TABLE_NAME` | Staff directory table | `Online Staff App Directory` |
| `STAFF_PHOTO_DIR` | Where the Airtable sync stores resized staff directory photos (relative to `backend/`) | `data/staff_photos` |
| `CORS_ORIGINS` | Allowed CORS origins | `http://localhost:3000` (production: `https://staff.kalx.berkeley.edu`) |
| `EMAIL_FROM_ADDRESS` | From address for notification emails | `noreply@kalx.berkeley.edu` |
| `EMAIL_FROM_NAME` | Display name shown with the From address | `KALX Staff App` |
| `LOCAL_SMTP_HOST` | Hostname of the local SMTP relay that sends notification emails | `localhost` |
| `LOCAL_SMTP_PORT` | Port of the local SMTP relay that sends notification emails | `25` |
| `WEBMASTER_EMAIL` | Recipient for in-app feedback, bug reports, and problem and deploy emails | — |
| `APP_VERSION` | The deployed build, which open tabs compare with their own to know when to reload. Set by the deploy | — (tabs don't check when unset) |
| `SITE_ADMIN_EMAILS` | Comma-separated emails of extra site admins, besides department heads and Paid Staff (they must still be Staffers) | — |
| `FEATURE_BIN_SHEET_ID` | Google Sheet ID for the KALX feature bin (new-arrivals) list | — (feature bin sync is disabled if unset) |
| `FEATURE_BIN_SHEET_GID` | Worksheet `gid` of the sheet's "Currently Active Titles by Date" tab (only releases in the bin now) | — (feature bin sync is disabled if unset) |
| `KALX_LIVE_CALENDAR_ID` | Google Calendar ID for the KALX Live! performance schedule | — (KALX Live! sync is disabled if unset) |
| `CALLER_ID_ENABLED` | Whether the DJ pages on the DJ studio network connect to the studio agent for caller ID. Turn it on once the agent is installed and calibrated (`docs/pass-giveaway/studio-agent.md`) | `false` |

Note: CORS is same-origin in production (frontend and API are both on `staff.kalx.berkeley.edu`), so `CORS_ORIGINS` only matters for local development.

Emails are sent via the OS's local SMTP relay (`LOCAL_SMTP_HOST`/`LOCAL_SMTP_PORT`, e.g. `sendmail`/Postfix listening on `localhost:25`), and every attempt, successful or not, is recorded in the audit log. When `ENVIRONMENT=staging`, emails are logged rather than sent. The one exception is `WEBMASTER_EMAIL`: in staging, emails to the webmaster are always delivered so that feedback submitted via the in-app form reaches the webmaster even during testing.

### Airtable Schema

**Table: Online Staff App Directory**

| Field | Type |
|---|---|
| `Name` | multilineText (used only when `First Name` and `Surname` are blank) |
| `First Name` | singleLineText |
| `Surname` | singleLineText |
| `Pronouns` | singleLineText |
| `Photo` | multipleAttachments |
| `Email address` | email |
| `Phone` | phoneNumber |
| `Titles and Roles` | richText |
| `DJ Name` | richText |
| `Department` | singleLineText |
| `Lifecycle` | singleSelect: `Recruit`, `Staffer`, `Lapsed` or `Alum` (only `Recruit` and `Staffer` records are imported) |
| `Status` | multipleSelects (`Paid Staff`, `Sublist DJ`, `DJ in training` and `On leave` have effects in the app) |
| `LOA start` | date (first day of a leave of absence, inclusive) |
| `LOA end` | date (last day of a leave of absence, inclusive) |

## Project Structure

```
.
├── apache/                     # Staff portal website: Apache VirtualHosts and auth landing pages
│   ├── sites/                  # auth/staff VirtualHost configs (production + staging)
│   ├── confs/                  # Shared variables and secrets, loaded via a2enconf
│   ├── www/html/               # Static auth landing pages (auth, auth.stage)
│   └── README.md
├── backend/                    # Python FastAPI backend
│   ├── app/
│   │   ├── *.py                # Shared core: main, config, database, auth, scheduler
│   │   ├── models/             # All SQLAlchemy models (one shared database)
│   │   ├── common/             # Shared by every sub-site: users, Airtable sync, email
│   │   ├── pass_giveaway/      # Radio Pass Giveaway: routers/, services/, schemas/
│   │   └── directory/          # Staff Directory: routers/, schemas/
│   ├── tests/                  # common/, pass_giveaway/, directory/
│   └── requirements.txt
├── frontend/                   # React TypeScript SPA served at /
│   ├── src/
│   │   ├── App.tsx, subsites.ts  # App shell and the sub-site list
│   │   ├── common/             # Shared by every sub-site: API client, auth, utils
│   │   ├── home/               # Home page at /
│   │   ├── pass-giveaway/      # Radio Pass Giveaway at /pass-giveaway/
│   │   └── directory/          # Staff Directory at /directory/
│   └── package.json
├── deploy/                     # Server-side deploy scripts (fetch, install, notify) and their tests
├── systemd/                    # systemd units: the backends, and the deploy service and timers
├── docs/                       # Specs and how-tos, including deployment/
└── .github/workflows/
    └── tests.yml               # The tests, which every deployed commit must pass
```

## Maintenance

### Logs

```bash
# Backend (as staff-app user)
journalctl --user -u staff-app-backend-production -f
journalctl --user -u staff-app-backend-staging -f

# Apache (requires sudo)
sudo tail -f /var/log/apache2/kalx-auth-error.log
sudo tail -f /var/log/apache2/kalx-staff-error.log
```

### Restarting Services

```bash
# Backend (as staff-app user)
systemctl --user restart staff-app-backend-production
systemctl --user restart staff-app-backend-staging

# Apache (requires sudo)
sudo systemctl reload apache2
```

### Health Check

```bash
curl http://127.0.0.1:8420/health   # production
curl http://127.0.0.1:8421/health   # staging
```

Those only show that the backend is running. To be told when the site is down,
point an uptime monitor outside the server at `https://staff.<domain>/api/health`,
which needs no login. It answers 200 with `{"status":"ok"}`, or 503 when the
database isn't working or the scheduler has stopped running jobs. If the backend
itself is down, Apache answers with a 503.

### Database Migrations

```bash
cd ~/staff-app-production/backend   # or ~/staff-app-staging/backend
source venv/bin/activate
alembic upgrade head
```

Migrations run automatically on each deploy.

### Troubleshooting Authentication

Check that `mod_auth_openidc` is setting the header correctly:

```bash
curl -H "X-Forwarded-User: test@example.com" http://127.0.0.1:8420/api/users/me
```

