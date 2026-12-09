# KALX Staff Guide

The task-by-task guide to the staff site, served at `/guide/`. It's a
[Starlight](https://starlight.astro.build/) (Astro) site, built by the deploy
(`deploy/install.py`) and served by Apache (`apache/sites/staff*.conf`). The
design is in `docs/guide/specs/staff-guide/plan.md`.

It's for people who use the site. Developer and operator documentation stays
in the repo's other Markdown files.

## Keeping it current

A change people can see on the staff site updates the guide in the same
commit:

1. Find the pages that cover the routes you changed: search
   `guide/src/content/docs/` for the route (each page lists its routes in
   `covers:`).
2. Update their steps and "What happens next".
3. Find the clips that show those routes: search `guide/capture/scripts/` for
   the route (each script lists its routes in `routes:`). Update the scripts
   if the flow changed, and re-record them (below).

`frontend/src/guideCoverage.test.ts` fails when a route in a sub-site's
`*App.tsx` has no guide page, or a page covers a route that no longer exists.

Each page of the site also has a **Help** link to the guide page about what
people mostly do there, set in `frontend/src/common/guideLinks.ts`. A new page
needs an entry there too: `frontend/src/guideLinks.test.ts` fails when a route
has none, and when an entry's guide page is missing or has been retitled (so
renaming or moving a guide page means updating its entries).
The "Build Staff Guide" CI check fails on a broken link inside the guide, or
a page whose clip hasn't been recorded. Both stop a deploy.

## Running it

```bash
cd guide
npm install
npm run dev     # http://localhost:4321/guide/
npm run build   # what CI and the deploy run
```

## Pages

Pages are Markdown (`.md`), or MDX (`.mdx`) when they show a clip, in
`src/content/docs/<section>/`. Sections are listed, in sidebar order, in
`src/sections.ts`. A new section needs adding there.

Front matter:

```yaml
---
title: Claim a staff pass and bring a +1     # the task, as an instruction
description: One sentence, for search results.
sidebar:
  order: 2                                   # its place in the section
roles: [active-staff]                        # who can do it: see src/roles.ts
covers: ['/pass-giveaway/staff/shows/:id']   # the routes it documents
---
```

`roles` become badges under the title and put the page on the "Start here"
pages (generated, in `src/content/docs/start-here/`). `covers` are full paths,
with the sub-site prefix and the route's own `:params`.

### How a task page reads

Every task page has the same shape:

1. **What it's for**: a sentence or two on why someone does this (the use
   case), before any steps.
2. **The clip** (`<Clip name="…" alt="…" />`), or a still.
3. **Steps**: a numbered list. Second person, imperative ("Click **New
   Show**"), short sentences, UI labels in bold exactly as the site shows
   them. Where a phone does it differently, add
   `<span class="phone-note">On a phone: tap ☰ first.</span>` to that step.
   Write the steps for desktop; never write a second set for phones.
4. **What happens next**: what the site does on its own afterwards (emails,
   auto-close, who's notified). This is often the most useful part.
5. **Related**: links to the tasks people do before or after.

Link to other guide pages with their full path (`/guide/basics/roles/`), and
to the staff site with a path outside `/guide/` (`/pass-giveaway/`).

## Clips

Each clip is recorded by a script in `capture/scripts/<name>.mjs`, and saved
to `public/clips/<name>/` as `desktop.mp4` and `phone.mp4` with `.jpg`
posters (or `.png` stills). The recordings are committed. On the page, a
clip plays once when it scrolls into view, with a progress bar, and stops on
its last frame with a Replay button; it never loops. Show one with:

```mdx
import Clip from '../../../components/Clip.astro';

<Clip name="create-show" alt="What the clip shows, for screen readers." />
```

### Recording

```bash
cd guide/capture
npm install              # once: Playwright and ffmpeg (see below)
npm run capture -- create-show           # one clip, desktop and phone
npm run capture -- create-show --phone   # just the phone recording
npm run capture -- --all                 # every clip
```

Each recording starts the backend on a fresh database seeded by
`backend/scripts/seed_guide.py`, with the clock frozen at Thursday 12 March
2026, 3:30pm Pacific (`backend/scripts/run_guide_backend.py`), and the Vite
dev server. It needs `backend/venv` and `frontend/node_modules`. A script that
fails leaves `capture/failed-<name>-<viewport>.png` showing where it stopped.
`GUIDE_KEEP_FRAMES=1` keeps a recording's raw frames, and says where, for
checking what a clip shows frame by frame.

Playwright needs Chromium: `npx playwright install chromium` in `capture/`
(not needed in the Claude sandbox, which has it). If `npm install` warns that
it skipped `ffmpeg-static`'s install script, run
`npm install-scripts approve ffmpeg-static` and install again.

### Writing a capture script

```js
// One line on what the clip shows.
export default {
  as: 'promotions',            // who: a key of USERS or NETWORKS in lib/config.mjs
  routes: ['/pass-giveaway/promotions/shows/new'],  // every route it visits
  viewports: ['desktop'],      // optional: leave out for desktop and phone
  still: false,                // optional: true for a PNG instead of a clip
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/shows');   // recording starts here
    await s.click(page.getByRole('link', { name: 'New Show' }));
    await s.type(page.getByLabel('Event Name'), 'Juniper Wade');
    await s.highlight(page.getByText('Pass Pairs'));     // ring what the steps mention
    await s.point(page.getByRole('button', { name: 'Save' }));  // point without clicking
  },
};
```

- `s.click`, `s.type`, `s.point` and `s.highlight` move a visible cursor (a
  tap on phones). `s.select(locator, label)` picks an option in a select,
  `s.check(locator)` ticks a box, `s.selectText(locator, text)` drags across
  some text (as when tagging a band), and `s.nav(name)` clicks a link in the
  pass giveaway's menu, opening it first on a phone.
- `s.card(name)` is a venue, promoter or show card in a list, by its name.
- `lib/flows.mjs` has shared steps: `showId(name)` for a seeded show's ID,
  `startNewShow(s, {...})` and `openAdvanced(s)`. `lib/fakes.mjs` answers
  for outside services the recording can't reach, such as
  `fakeMusicBrainz(page, artists)`.
- Browser confirmations (`confirm()`) are accepted automatically.
- The seeded spin match only pops up in scripts with `spinMatches: true`,
  and the seeded station ID notifications only in scripts with
  `stationIds: true`; elsewhere they would cover the bottom of the DJ pages.
- Scripts with `callerId: true` get the studio agent (`studio-agent/`) with
  two simulated phone lines, which needs Go. `await s.fakeCall({ line: 2,
  number: '5105550177', name: 'REYES DAKOTA', rings: 3 })` rings one. Caller
  ID arrives 1.5 seconds after the first ring, it rings every 6 seconds, and
  a line is free again 8 seconds after its last ring. Seeded staff phones
  are `510-555-01NN`, by their place in `seed_guide.py`'s `PEOPLE`.
- `s.highlight(locator)` rings an element and dims the rest of the page for a
  moment. Use it on whatever the page's text points the reader to, so they
  know where to look.
- Zoom (`s.zoomTo(locator)` then `s.zoomOut()`) only when something would be
  too small to read in the clip otherwise, which is rare at these sizes. It
  points at and rings the element first, so the zoom has a visible reason.
  Never zoom just for emphasis: that's what `s.highlight` is for.
- End on the result of the task: the last frame is what the clip stops on.
- `s.isPhone` is true for the phone recording; branch on it where the phone
  layout differs, e.g. opening the menu with
  `page.getByRole('button', { name: 'Open navigation' })`.
- Use `page.route(...)` to fake what the seed can't give, such as an email
  being sent. Match URLs with a regular expression when they have a query
  string.
- Need data the seed doesn't have? Add it to `seed_guide.py`. Everything in
  it is invented except the venues, which are real Bay Area venues. Never put
  a real person in it.
- Keep clips short: one task, 10–30 seconds.
- Run one capture at a time: two would share the app's ports, and it
  refuses to start while another is running.
