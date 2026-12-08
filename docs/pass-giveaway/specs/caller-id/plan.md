# Implementation Plan: Studio Caller ID

## Overview

Listeners call the DJ studio on two phone lines. Each line also goes into a
modem plugged into the DJ studio Mac (`/dev/cu.usbmodem*`, 115200 baud). With
caller ID turned on (`AT+VCID=1`), a modem sends `RING` for each ring and,
after the first ring, a block like:

```
DATE = 1207
TIME = 0647
NMBR = 4155555555
```

`NMBR` can also be `P` (private) or `O` (out of area), and some lines add
`NAME = …`.

This feature gets that caller ID onto the DJ pages, with low latency as the
top priority:

1. **Abusive callers**: a list of prohibited numbers, with dated notes, that
   triggers a large warning when one of them rings.
2. **Giveaway page**: a tray of recent calls that fills Winner Phone with a
   tap, and a notice when a caller would break the venue's win frequency
   limit.
3. **Staff callers**: a notice on any DJ page when a current staff member
   calls.
4. **Winners' caller ID**: recorded with the winner and used for linked-caller
   suggestions.
5. **Call log and analytics**, including abusive calls.

Design agreed 2026-12-07.

## How caller ID reaches the page

A small **studio agent** runs on the studio Mac. It reads both modems and
serves a WebSocket on `wss://localhost:8765`, which the DJ pages (in Safari)
connect to directly. Events are pushed to the page as soon as the modem sends
them; nothing polls the staff server for calls. The cert comes from a CA the
agent controls, trusted in the Mac's keychain.

Rejected alternatives, and why:

- **Agent posts to the backend, pages poll it**: adds a server round trip and
  fast polling of the staff server for every studio window.
- **Web Serial in the browser**: Safari doesn't support it, and only one tab
  could hold the modems.
- **Plain `http`/`ws` to localhost**: mixed content from an HTTPS page.
- **Listening on the Mac's static (public, firewalled) IP**: no faster than
  loopback, and reachable from other machines inside the campus firewall.
- **A publicly trusted cert (ACME DNS-01 plus `/etc/hosts`)**: needs DNS API
  access for a zone, which KALX is unlikely to get.

## Decisions

| # | Question | Decision |
|---|---|---|
| 1 | Agent language and home | Go, in `studio-agent/` in this repo. Python isn't installed on the Mac. |
| 2 | What the agent sends | Raw events only: `ringing`, `caller_id`, `ended`, `status`. It holds no credential and no staff data. The page asks the backend about a number. |
| 3 | How calls reach the backend | The DJ pages report each call, with the agent's call ID; the backend stores each call ID once. Calls while no DJ page is open aren't recorded. |
| 4 | Where caller ID is active | `CallerIdProvider` in `DJLayout`, so every `/pass-giveaway/dj/*` page, connecting only when `is_dj_network` is true. Prohibited and staff notices on every DJ page; tray and frequent-caller notice only on `/dj/shows/:id/giveaway`. |
| 5 | Prohibited list model | One entry per number, plus a list of dated notes, each credited to its author. |
| 6 | Who manages the list | Studio DJs add numbers and notes (credited to the on-air identity). Removal is a soft delete, audit-logged and restorable. Site admins and promotions admins manage everything, on a new page under Promotions → Admin. |
| 7 | Prohibited warning (DJ pages other than giveaway) | Large red/amber overlay centered over a dimmed page: line, formatted number, latest note with its date and time, note count. Closes when the call ends; also has Dismiss and "Add a note". Plays a short alert sound. |
| 8 | Calibration | `studio-agent calibrate`: "Call line 1 now…", then line 2. Modems are identified by USB serial number, or else device path. An unrecognized modem is "Line ?". |
| 9 | Caller ID down | No indicator on the DJ pages. Status changes are written to the audit log and emailed (see 14). |
| 10 | Autofill (giveaway page) | A recent calls tray. A tap fills Winner Phone; nothing fills it automatically, and the number stays editable. Private/unavailable calls have no fill button. |
| 11 | Testing without phones | `--simulate` mode and `studio-agent fake-call --line 2 --number 4155555555`. A frontend test double of the agent connection. The agent accepts the production and staging origins, plus any `http://localhost` origin in simulate mode. |
| 12 | Language | Go. |
| 13 | Install and update | An install script downloads the right binary (Intel or Apple silicon) from GitHub Releases with `curl` (no Gatekeeper quarantine), sets up the CA and keychain trust, writes a **LaunchAgent** plist (runs only while a user is logged in) and starts it. Updating means running the script again. No self-update. |
| 14 | Status reporting | DJ pages report agent unreachable, modem disconnected, agent too old, and the agent's version. The backend stores the current state; a change that lasts 5 minutes writes one audit log entry and sends one email to `webmaster_email`, and the same when it changes back. |
| 15 | Prohibited warning on the giveaway page | No overlay and no banner (a banner at the top pushed the form down, partly off the screen): the tray row is red, "🚫 Abusive caller", with no fill button. Same alert sound. |
| 16 | Frequent-caller notice | Amber, next to the tray, from `check-winner` with the incoming number: "⚠️ Line 1: Jane Doe won passes to *Band X at The Venue* (Nov 30). Not eligible here until Dec 30." "(linked number)" when the win was under a linked number. The name is from the most recent winning record. Stays while the call is in the tray; the row gets a ⚠️ badge. Never blocks; the form's own ineligible warning and override still apply. |
| 17 | Staff callers | Current staff only (Active or 🆕). Blue corner toast, "👤 Line 1: Alex Kim (DJ Alexa), KALX staff", closing when the call ends. The lookup returns only the name and DJ names, never contact details, and only to the DJ studio network (guest allowlist and `SECURITY.md`). |
| 18 | Winners' caller ID | Recorded when the DJ filled Winner Phone from the tray (kept even if they then edit the number), or when a typed number exactly matches a call in the tray. Otherwise empty. |
| 19 | Linked callers | New suggestion reason "same caller ID": one winner's caller ID matches another's caller ID or winner phone. Never linked automatically. |
| 20 | Call log and analytics | Every call: line, time, number (or private/unavailable), prohibited flag, call ID. Raw rows kept 13 months, then daily counts only. A new "Calls" tab in KALX Staff Analytics (existing analytics access): calls per day and hour by line, prohibited calls per day and per number, share of private/unavailable calls, winners filled from the tray. Raw numbers appear only in the per-number prohibited table. |
| 21 | DJs adding prohibited numbers | "🚫 Mark as abusive" (with a required note) on tray rows (not on staff callers' rows or toasts: staff aren't abusive callers), and a new "Abusive callers" DJ page: list with notes, add a number by hand, add notes, remove (soft delete). |
| 22 | Agent releases | Agent tests run only when `studio-agent/` changes. A `studio-agent-v*` tag builds both macOS binaries and attaches them to a GitHub Release (the repo is public). The agent has its own changelog in `studio-agent/`, separate from `CHANGELOG.md`. |
| 23 | Compatibility | Messages carry a protocol version. The page accepts the same major version and ignores unknown fields. A different major version is treated as caller ID off and reported as "agent too old". The agent stays a simple pipe; the 8-second call end stays in the agent because it's about the modems. The backend holds the agent version it expects; KALX Staff Admin shows when an update is available. |
| 24 | Recent calls across pages | The agent keeps the last 15 minutes of calls in memory and sends them to each page on connect, so every window and reload shows the same tray. |
| 25 | Tray details | Each line's latest call from the last 15 minutes, newest first: a new call on a line replaces the older ones (calls on an uncalibrated "Line ?" modem all stay, up to 5). Shows `NAME` as "Caller ID name" when present. Directly above Winner Phone, inside the winner form. Hidden when the agent isn't connected. |
| 26 | Several windows, several calls | Dismissing applies to every window (`BroadcastChannel`). Overlay cards stack by line; staff toasts stack in their corner; on the giveaway page, frequent-caller notices stack next to the tray. |
| 27 | DJ note editing | DJs can edit or delete notes written by their current on-air identity. |
| 28 | Expiry and matching | Entries never expire. US numbers stored as 10 digits (a leading `1` stripped); other numbers matched exactly. The admin page shows each entry's call count and last call (from slice 4). |
| 29 | Staging | Works with the agent. Its status changes write the audit log but never email. Its call log is staging data. |
| 30 | Order | Four slices, below. |
| 31 | What counts as a DJ's own note | A note belongs to the on-air identity that wrote it, persona or specialty show; any DJ with that current identity can edit or delete it. Changing an entry's number is admin-only. Deleting the last note removes the entry (soft delete). |
| 32 | Cert renewal | The install script creates a 10-year CA; its private key stays in the agent's Application Support folder, readable only by the logged-in user. The agent issues itself an 800-day `localhost` cert (macOS's 825-day limit) and replaces it 30 days before expiry. Reinstalling keeps the CA, so no second keychain prompt. |
| 33 | Turning it on | `CALLER_ID_ENABLED` (off by default) decides whether the DJ pages connect to the agent, so releases can go out before the agent is installed. Turned on in production by editing `.env` at the studio, once the agent works. The abusive callers list, Calls tab and Studio Caller ID don't depend on it. |
| 33 | Call counts on the admin page | Added in slice 4, with the call log. |

## Studio agent (`studio-agent/`)

- **Modems**: open each `/dev/cu.usbmodem*` at 115200, send `AT+VCID=1` on
  every open, and reopen after a disconnect (USB replug, modem power cycle).
- **Call lifecycle**: the first `RING` on a line starts a call with a new call
  ID (`ringing`). The caller ID block produces `caller_id` (number, or
  private/unavailable, plus `NAME` if present). No `RING` for about 8 seconds
  produces `ended`. A ring with no caller ID block stays a call with an
  unknown number.
- **Status**: per modem, connected or not and calibrated line number; sent on
  connect and on change.
- **Server**: `wss://localhost:8765`, bound to loopback only. Rejects any
  `Origin` other than the production and staging staff sites (and any
  `http://localhost` origin in simulate mode). On connect it sends its version,
  protocol version, status and the last 15 minutes of calls.
- **Commands**: `run` (what the LaunchAgent starts), `calibrate`,
  `--simulate`, `fake-call`.
- **Install script**: downloads the latest `studio-agent-v*` release for the
  Mac's architecture, creates the CA if missing and trusts it in the keychain,
  writes and loads the LaunchAgent plist.
- **Docs**: install, calibrate and troubleshoot, in `docs/pass-giveaway/`
  (for whoever maintains the studio Mac, not the Staff Guide).

## Web app

- **`CallerIdProvider`** (`pass-giveaway/dj/`, in `DJLayout`): connects only
  on the DJ studio network, reconnects, checks the protocol version, and gives
  pages the current and recent calls. It looks each number up once per call:
  prohibited (preloaded list, no request), staff (lookup endpoint) and, on the
  giveaway page, `check-winner` for the show.
- **Notices**: overlay (7), giveaway tray row (15), frequent-caller notice (16),
  staff toast (17), stacking and shared dismissal (26).
- **Tray** (10, 25): in `PassGiveawayForm`, above Winner Phone. Remembers which
  call filled the field, for 18.
- **Guest access**: every new endpoint the studio uses without a login (the
  prohibited list for DJs, staff lookup, call reports, status reports) is open
  only to the DJ studio network, uses `GuestRedactingRoute`, and is added to
  `test_guest_access.py` and `SECURITY.md`.

## Slices

Each slice includes its Staff Guide pages and capture scripts, recorded with
the agent's simulate mode.

1. **Agent and live page**: the agent (simulate mode, calibration, install
   script, release workflow), `CallerIdProvider`, the tray with autofill, the
   frequent-caller notice and the staff toast.
2. **Prohibited list**: the model, the DJ "Abusive callers" page, the
   Promotions → Admin page, the overlay and red giveaway tray row, and "Mark as
   abusive".
3. **Winners' caller ID**: the new `on_air_winners` columns (18) and the "same
   caller ID" linked-caller suggestions (19).
4. **Call log and status**: the call log, the Calls analytics tab, the admin
   page's call count and last call columns, and status reporting with audit
   entries and email (14).
