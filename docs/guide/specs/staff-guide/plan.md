# Implementation Plan: KALX Staff Guide

## Overview

A new documentation site, the **KALX Staff Guide**, at `/guide/`: task pages
("Create a show", "Claim a staff pass", "Give away a pass pair on air") for
the people who use the staff app, each with a short animated recording of the
task, numbered steps and what the app does next on its own. It covers every
sub-site plus the things that apply to the whole site (signing in, roles,
short links, feedback).

Operator and developer documentation (deploys, Apache, Airtable schema,
specs) stays where it is: `README.md`, `SECURITY.md`, `docs/`.

Two constraints shape the design:

- **Claude's context.** The guide is a lot of text. Future Claude sessions
  must not load it unless the task is about the guide or changes something
  people can see. Only `CLAUDE.md` and memory load automatically, so the
  guide gets about three lines in `CLAUDE.md`, and its conventions live in
  `guide/README.md`, read only when working on the guide.
- **Staying current.** Every change people can see updates the guide in the
  same commit, and a test fails when an app route has no guide page.

## Agreed decisions (from grilling session, 2026-11-29)

| # | Decision |
|---|----------|
| Q1 | Built with **Starlight** (Astro), as a static site served by Apache. Not an SPA sub-site, so it stays out of the SPA bundle and the backend's guest-access rules. |
| Q2 | Audience: people who use the site (staff, promotions reps, DJs, department heads, site and promotions admins). Not operators or developers. |
| Q3 | Behind the Google login, except that the DJ studio and station office networks can read it without signing in. Recordings only ever show seeded fake data. |
| Q4 | Recordings are short **MP4** clips (H.264, muted, `playsinline`, a poster frame). Changed after phase 1 (2026-11-30): a clip plays once when it scrolls into view, with a progress bar, and stops on its last frame with a Replay button, because a loop made it hard to tell where the task started. Click to pause. A fake cursor with click ripples, and a highlight ring (dimming the rest of the page) on whatever the steps point to. Zoom only when something would be unreadable otherwise, always after pointing and highlighting (also changed 2026-11-30). No captions in the video: the numbered steps are in the page text, beside the clip, so they're searchable. A still screenshot where motion adds nothing. |
| Q5 | Source in a top-level `guide/` folder (not `docs/`, which holds developer specs). `CLAUDE.md` gets about three lines; no project skill, and no deny rule on reading `guide/`. Built output (`guide/dist/`) is gitignored. |
| Q6 | Clips and stills are committed to git. Re-record only the clips whose flow changed. |
| Q7 | Kept current by (a) a `CLAUDE.md` rule that a change people can see updates its guide pages and re-records its clips, and (b) a route coverage test (Q15). No Playwright in CI. |
| Q8 | Organized by sub-site, plus a "Start here" page per role listing that role's tasks. |
| Q9 | Contextual "?" help links from app pages to guide pages come in a later phase (4), once page URLs are stable, with a test that every link's page exists. |
| Q10 | Phased (see Phases). |
| Q11 | A deterministic guide seed: invented people, plausible real Bay Area venue names. |
| Q12 | URL `/guide/`, name "KALX Staff Guide". In-app links say "Help". |
| Q13 | `guide/` has its own `package.json`. The deploy builds it with a second build step in `deploy/install.py` and snapshots `guide/dist` with the frontend. Apache serves it with an `Alias /guide/` in both `staff.conf` and `staff.stage.conf`. |
| Q14 | `CLAUDE.md`: "`guide/` is the KALX Staff Guide; a change people can see updates the guide pages that cover the routes it touches and re-runs the capture scripts that visit them; read `guide/README.md` first." Every convention (page shape, recording how-to, front matter) is in `guide/README.md`. |
| Q15 | Coverage test in the frontend vitest suite (so it gates deploys): every `<Route path>` in every `*App.tsx`, as a full URL, must be in some guide page's `covers:` front matter, except an explicit, commented exemption list (`/`, `*`, redirects, `/unauthorized`, and Directory and Workforms as "pending" until phase 5). A new **"Build Staff Guide"** CI job runs `astro build` with `starlight-links-validator`, failing on broken internal links. |
| Q16 | Capture scripts in `guide/capture/`, one per clip, on a helper library: `click()` (fake cursor and ripple), `type()` at a human pace, `zoomTo(selector)` / `zoomOut()` (CSS zoom on the live page, eased over ~400 ms), `pause(ms)`, `still()`. `npm run capture -- <name>` (or `--all`) seeds a scratch database, starts the backend and Vite, records, and converts the WebM to MP4 and a poster with `ffmpeg`, from the `ffmpeg-static` npm package (system `apt` installs aren't possible in the sandbox). The capture tooling has its own `guide/capture/package.json`, so the deploy's `npm ci` in `guide/` never downloads Playwright or ffmpeg. The script is the single source of truth for a clip. |
| Q17 | Every clip is recorded at desktop (1280×800) and phone (~390×844, touch) sizes. |
| Q18 | Starlight themed with the app's accent colors, logo and favicon; light and dark modes. Clips get a thin border so light-mode video doesn't glare in dark mode. |
| Q19 | Both the coverage test and the "Build Staff Guide" job gate deploys: `deploy/fetch.py` requires the new check alongside "Run Backend Tests" and "Run Frontend Tests". |
| Q20 | Each page's front matter has `roles: [...]`, shown as badges under the title. The "Start here" role pages are generated from them. |
| Q21 | Voice: second person, imperative, bold UI labels, short sentences. Every task page has: what it's for (the use case), who can do it, the clip, numbered steps, "What happens next" (emails, auto-close…), related tasks. |
| Q22 | Capture scripts run once per viewport and branch on `isPhone` where the UI differs. A script can opt out with `viewports: ['desktop']` (Admin, Analytics, promotions admin pages). The page shows a **Desktop \| Phone** toggle, defaulting to the visitor's screen width and remembered across pages, hidden when there's only one. Steps are written once, for desktop, with an inline "On a phone: …" where the phone flow differs. |
| Q23 | Each capture script declares `routes: [...]` it visits, so Claude finds the scripts to re-run by searching `guide/capture/` for a route. No "recorded on" date on clips. |
| Q24 | A capture-only backend launcher, `backend/scripts/run_guide_backend.py`, freezes server time with `time-machine` at a fixed date (Thursday 2026-03-12), and Playwright's `page.clock` freezes the browser at the same moment. `TESTING` is set, so the scheduler is off. Production code never imports it. |
| Q25 | General pages, including signing in with the wrong Google account (Q29, page 2). |
| Q26 | A home page card for every signed-in user (a plain link, not a `SUBSITE_APPS` entry) and a "Help" link in the pass giveaway nav, guests included. |
| Q27 | One branch per phase; I draft every page and record every clip, the user reviews the built site, and changes are staged for the user to commit. |
| Q28 | The README's Features section was brought up to date first (2026-11-29), as the source for the outline. |
| Q29 | The page outline below. |
| Q35 | Leave out impersonation and Seed Test Data (staging-only tools). |

## Phases

1. **The site and tooling**: `guide/` with Starlight, theme, search, the
   Desktop | Phone clip component, role badges and generated role pages; the
   coverage test; the "Build Staff Guide" CI job and `fetch.py`'s required
   checks; `install.py` build and snapshot; Apache `Alias` and access rules in
   both `staff` configs; the guide seed, `run_guide_backend.py` and the capture
   library; `guide/README.md` and the `CLAUDE.md` lines; the home page card and
   the pass giveaway "Help" link; the general pages (1–10).
2. **The pass giveaway** (pages 11–54).
3. **KALX Staff Admin, KALX Staff Analytics and Short Links** (pages 55–63).
4. **In-app contextual help links**, with a test that each link's page exists.
   Built 2026-11-30: `frontend/src/common/guideLinks.ts` maps each route to
   the guide page about what people mostly do there (with its title), and
   `GuideHelpLink` shows it as **Help** in the pass giveaway's menu and in the
   "Staff sites" header of Admin, Analytics, the Directory and Workforms.
   Pages with no guide page yet (the Directory and Workforms) go to the
   guide's home page. `frontend/src/guideLinks.test.ts` fails on a route with
   no entry, an entry for a route that's gone, or an entry whose guide page
   is missing or retitled.
5. **KALX Staff Directory and KALX Workforms**, once those sites settle,
   including the DJ Quiz deadlines section of KALX Staff Admin.

## Page outline

Each line is one task page. Pages marked ⏱ probably need only a still.

### General (phase 1)

1. Sign in to the staff site.
2. Signed in with the wrong Google account: what you see (the unauthorized
   page, short links that won't open), and how to switch to your KALX one.
3. Roles: who can use what (Active vs 🆕, promotions, department heads, site
   and promotions admins). ⏱
4. Get around: the home page and the sub-sites. ⏱
5. Use the site from the DJ studio or station office without signing in.
6. Follow a short link (`/go/…`).
7. Set your email and genre preferences (`/promotions/profile`,
   `/staff/profile`).
8. "A new version is available". ⏱
9. Report a bug or send feedback.
10. Glossary. ⏱

### Pass giveaway: promotions, venues and promoters (phase 2)

11. Add a venue that gives KALX passes (logo, guest list requirements).
12. Set a venue's New Show Defaults.
13. Limit how often one caller can win at a venue, or share a limit with
    sister venues.
14. Add a promoter and make it a venue's default.
15. Find a venue or promoter and its reps (and the warning on another rep's
    contacts).

### Pass giveaway: promotions, shows

16. Create a show.
17. Tag the bands in a show's name, and why it matters (spin matches, badges,
    popups).
18. Write a neutral on-air description (the language flags).
19. Give passes by lottery instead of first come, first served.
20. Set up a co-announce show with tabler passes.
21. Give more or fewer staff passes.
22. Give staff passes for a different date than the on-air passes. *Use case:
    very small venues that run the same event several nights, putting on-air
    winners on one night and staff on another because they have so few
    seats.*
23. Carry winners over from a cancelled or postponed show.
24. Publish a show (and the band tag reminder).
25. Schedule a show to close itself.
26. Close a show and send the guest list.
27. Ask the venue for more passes before sending the +1 and alternate emails.
28. Record that you've called in the passes. *Use case: for reps whose
    workflow needs it, to keep track, after a show closes, of whether they've
    already given the winners' names to the venue. Off by default because
    most reps don't need it.*
29. Reopen, edit, delete or restore a show.
30. Find shows (filters, sort by close date).
31. Pre-assign a pass pair to a DJ (suggestions, on-air dates, blackout
    window, leave).
32. Fix a guest's name on the guest list. *(Built in the staff section: it's
    the staff member who claimed the pass who fixes it.)*
33. Re-credit a giveaway to the right DJ (Promotions → Admin).
34. Link a caller's phone numbers (Linked Callers).
35. Check upcoming auto-closes and lottery draws. ⏱
36. Practise the DJ giveaway form away from the studio (DJ view preview).
    *Use case: both checking how a show looks to DJs, and training.*

### Pass giveaway: staff

37. Find shows with staff passes (Feature Bin, KALX Live! and 21+ badges).
38. Claim a staff pass and bring a +1.
39. Enter a staff pass lottery.
40. Join the alternate list, or put your +1 on it.
41. Give back your pass or drop your guest.
42. See your passes and add them to your calendar.
43. Claim a tabler pass (Publicity).
44. Reserve an on-air pass pair for your Specialty Music Show or Talk & Info
    Show. *Talk & Info Shows give them away on air, just like music DJs.*
45. Manage your Specialty Music Show's DJs and Spinitron link.
46. Enter a lottery as a DJ for your shift.

### Pass giveaway: DJ studio

47. Check who the site thinks is on air, and switch early.
48. Give away a pass pair on air.
49. Nobody called in: press Tried.
50. A spin match popped up.
51. Fix a winner's details.
52. Hold today's pair with Clothespin, or release a reservation.
53. See the passes reserved for you (`/dj/my-passes`).

### Station office

54. Look up a winner by phone number. *Use case: a winner calls to say they
    can no longer go, and the passes are released so someone else can win
    them.*

### KALX Staff Admin, KALX Staff Analytics and Short Links (phase 3)

55. See scheduled jobs and run one now.
56. Search the audit log.
57. Create and manage short links.
58. Analytics: pick a time window and read the ⓘs.
59. How each venue's giveaways are going.
60. How DJs are giving passes away.
61. On-air winners and repeat winners.
62. Promotions reps' workload.
63. Short link clicks and site usage.

### Directory and Workforms (phase 5)

Outlined when they launch.
