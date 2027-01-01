# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Common Changelog](https://common-changelog.org/).

---

## [1.28.0] - 2027-01-01

### Changed

- Show people who can reserve pass pairs for their on-air shift the pairs each show has left on the staff shows page, with a "Shows With Pass Pairs to Reserve" filter. For them, a show is greyed out only when it has neither staff passes nor pairs left ([3b43388](https://github.com/kalx-berkeley/staff-app/commit/3b43388))
- Hide "I'm off the mic" on a show's DJ page after Tried is clicked, until the show is opened again, and show the Caller Special Instructions after Give Away so the DJ can finish telling the winner the details ([d232e97](https://github.com/kalx-berkeley/staff-app/commit/d232e97))
- Keep the column headers of the show, venue and promoter lists in view while scrolling, except the show lists on phones ([1fbf719](https://github.com/kalx-berkeley/staff-app/commit/1fbf719))
- Start KALX Staff Admin's audit log on yesterday and today ([70c81c4](https://github.com/kalx-berkeley/staff-app/commit/70c81c4))
- Log staff members' email addresses in the Apache access logs instead of Google's opaque IDs ([09ba228](https://github.com/kalx-berkeley/staff-app/commit/09ba228))

### Added

- Mark shows nobody has given passes away for or clicked Tried on with a microphone icon on the DJ shows page, explained on mouseover, and add a sort that puts them first, soonest to close at the top ([f188cab](https://github.com/kalx-berkeley/staff-app/commit/f188cab)), ([3224def](https://github.com/kalx-berkeley/staff-app/commit/3224def))
- Email the webmaster when a page or scheduled job starts failing, a job stops running, or an outside service stays down, with a daily reminder while it lasts and an email when it stops. KALX Staff Admin's Scheduled Jobs marks failing and overdue jobs and lists them first ([76a0654](https://github.com/kalx-berkeley/staff-app/commit/76a0654))
- Add a public health check at `/api/health` for an uptime monitor outside the server ([7be98df](https://github.com/kalx-berkeley/staff-app/commit/7be98df))
- Let promotions admins correct a winner's email address, as well as their name and phone number, with the Fix button in Promotions → Admin's linked callers ([07f8fc7](https://github.com/kalx-berkeley/staff-app/commit/07f8fc7))
- Show the date and time of each abusive caller's calls on KALX Staff Analytics' Calls tab ([725c8c2](https://github.com/kalx-berkeley/staff-app/commit/725c8c2))
- Add a Cards/List switch to the Promoters page, like the Venues page's ([1fbf719](https://github.com/kalx-berkeley/staff-app/commit/1fbf719))
- Add a "#" link that copies a section's address to the sections of KALX Staff Admin, Promotions → Admin, the Station IDs page and the promotions show pages ([dfbf17d](https://github.com/kalx-berkeley/staff-app/commit/dfbf17d))

### Fixed

- Stop slow MusicBrainz lookups from freezing the show form. When MusicBrainz is busy, the form says so and keeps trying for about a minute instead of showing no matches ([a1bdd13](https://github.com/kalx-berkeley/staff-app/commit/a1bdd13)), ([ce50d7f](https://github.com/kalx-berkeley/staff-app/commit/ce50d7f))
- Keep pass pair reservations working when Spinitron is down, using the last schedule fetched ([2e065d6](https://github.com/kalx-berkeley/staff-app/commit/2e065d6))
- Fetch Spinitron's upcoming schedule a week at a time, since asking for 8 weeks at once made Spinitron return errors ([1c88150](https://github.com/kalx-berkeley/staff-app/commit/1c88150))
- Stop DJ page requests from failing when several arrive at once just after a new playlist starts ([a3884fe](https://github.com/kalx-berkeley/staff-app/commit/a3884fe))
- Stop show lists with only a few shows from cutting off their tooltips ([b9f4371](https://github.com/kalx-berkeley/staff-app/commit/b9f4371))

## [1.27.0] - 2026-12-21

### Changed

- Ask DJs for the winner's phone number before their name, and check the venue's win frequency limit as soon as the 10th digit is entered. At venues with a limit, the giveaway page warns DJs not to hang up before entering the number ([d56ec1e](https://github.com/kalx-berkeley/staff-app/commit/d56ec1e))
- Leave workforms out of the directory's Sublist DJ requirements until KALX Workforms opens. The requirement is greyed out and marked as not required yet ([59eee4c](https://github.com/kalx-berkeley/staff-app/commit/59eee4c))

### Added

- Add a "Tablers must be students" setting to co-announce shows, so only staff whose Airtable Status includes "Student" can claim or be given a tabler pass. Turning it on releases tabler passes held by non-students, after a confirmation, and emails them why ([23103cc](https://github.com/kalx-berkeley/staff-app/commit/23103cc))
- Add a Fix button to each win in Promotions → Admin's linked caller suggestions, to correct a winner's mistyped name or phone number instead of linking the numbers. The win then counts under the corrected number for win frequency limits and KALX Staff Analytics ([a08bc9d](https://github.com/kalx-berkeley/staff-app/commit/a08bc9d))
- Let station office guests open the home page without a login. It shows them the pass giveaway and the KALX Staff Guide, with a link to sign in for the rest of the site ([c3512de](https://github.com/kalx-berkeley/staff-app/commit/c3512de))

### Fixed

- Let station office guests open the pass giveaway without being sent to the Google login, and make staging's Apache trust staging's own guest networks instead of production's ([c3512de](https://github.com/kalx-berkeley/staff-app/commit/c3512de))

## [1.26.0] - 2026-12-10

### Changed

- Decide who is current staff from Airtable's "Lifecycle" field (Recruit or Staffer) instead of the 🆕 and Active statuses. Recruits are in their first 3 months and keep the access 🆕 staff had, and Staffers keep what Active staff had, including staff passes. The directory shows, searches and filters by Recruit and Staffer, with a "Recruit" badge in place of "🆕 New" ([0a2f0b4](https://github.com/kalx-berkeley/staff-app/commit/0a2f0b4))
- Make `backend/scripts/enrich_station_ids.py` faster by looking up several artists in each MusicBrainz search, and don't slow down when MusicBrainz is busy for everyone ([c7f324d](https://github.com/kalx-berkeley/staff-app/commit/c7f324d))

### Added

- Show a station ID notification on the DJ pages when a DJ plays an artist KALX has station IDs from, listing the recordings to find in DAD, Legal first. When several bands share the name, it asks whether it's the same band. DJs can also say a station ID isn't from an artist, and votes from two different DJs settle it ([92279dd](https://github.com/kalx-berkeley/staff-app/commit/92279dd))
- Add a Station IDs page to Promotions → Admin, where site and promotions admins upload DAD's station ID export, see which artists each recording is from, and correct artists and titles. Corrections are kept when a newer export is uploaded, and new names are looked up on MusicBrainz while KALX Overnights is on air ([ab34fd6](https://github.com/kalx-berkeley/staff-app/commit/ab34fd6))
- Count the station ID notifications shown on DJ studio computers, in total and per day, on KALX Staff Analytics' DJs tab ([0bbd8d0](https://github.com/kalx-berkeley/staff-app/commit/0bbd8d0))

## [1.25.0] - 2026-12-08

### Added

- Show caller ID for the two studio phone lines on the DJ pages, from a new studio agent on the DJ studio Mac. A show's giveaway page lists each line's latest call from the last 15 minutes above Winner Phone, where a tap fills in the number and a caller who won here too recently gets an amber notice. A box on every DJ page names a KALX staff member who's calling. Caller ID stays off until the new `CALLER_ID_ENABLED` setting is turned on, so it can be switched on once the agent is installed ([dbb236f](https://github.com/kalx-berkeley/staff-app/commit/dbb236f)), ([be5c138](https://github.com/kalx-berkeley/staff-app/commit/be5c138)), ([69fcfda](https://github.com/kalx-berkeley/staff-app/commit/69fcfda)), ([167f454](https://github.com/kalx-berkeley/staff-app/commit/167f454))
- Add an abusive callers list. When a number on it rings, the DJ pages warn the DJ not to answer (on the giveaway page, the caller is red in Recent calls instead), DJs can mark a caller as abusive and add notes, and site and promotions admins keep the list in Promotions → Admin ([5028ffa](https://github.com/kalx-berkeley/staff-app/commit/5028ffa)), ([69fcfda](https://github.com/kalx-berkeley/staff-app/commit/69fcfda))
- Record the number each winner called from, and suggest linking winners who share a caller ID in Promotions → Admin's linked callers ([5215198](https://github.com/kalx-berkeley/staff-app/commit/5215198))
- Add a Calls tab to KALX Staff Analytics (calls per day and hour by line, abusive callers' calls, private and unavailable numbers, and winners filled in from caller ID), show the studio agent's status in KALX Staff Admin, and email the webmaster when caller ID stops working for 5 minutes ([1838c19](https://github.com/kalx-berkeley/staff-app/commit/1838c19))
- Let site admins restrict a venue's or promoter's contacts to its promotions reps and site admins. Everyone else gets no contacts and can't change them or its reps ([d8e9ad3](https://github.com/kalx-berkeley/staff-app/commit/d8e9ad3))
- Filter KALX Staff Admin's audit log by role ([dadd6cb](https://github.com/kalx-berkeley/staff-app/commit/dadd6cb))
- Let site admins try caller ID on staging with the studio agent's simulated phone lines, by impersonating the DJ studio network ([4da8378](https://github.com/kalx-berkeley/staff-app/commit/4da8378))
- Add a KALX Staff Guide page on the DJ studio's Dock icons that set up browser windows ([45c102c](https://github.com/kalx-berkeley/staff-app/commit/45c102c))

### Changed

- Retry MusicBrainz 5xx errors in `backend/scripts/enrich_station_ids.py`, slow every request after a failure, and base its time-left estimate on recent titles ([d52ae2a](https://github.com/kalx-berkeley/staff-app/commit/d52ae2a)), ([2ef1e21](https://github.com/kalx-berkeley/staff-app/commit/2ef1e21))

## [1.24.0] - 2026-12-04

### Changed

- Place every pass giveaway metric in KALX Staff Analytics by its show's date, and open on a new "This month" window, with each "This …" window running to the end of its period. Every table column gets an ⓘ, section anchors can be shared, and lead times are shown in whole days ([a3cb409](https://github.com/kalx-berkeley/staff-app/commit/a3cb409)), ([9e684fd](https://github.com/kalx-berkeley/staff-app/commit/9e684fd))
- Hide a venue's or promoter's contacts from promotions reps who aren't its rep behind a "Show contacts" section, which asks them to work with its reps instead of contacting the people themselves ([87cc4ca](https://github.com/kalx-berkeley/staff-app/commit/87cc4ca))
- Show closed-show winners in Winner Search, after the shows whose passes can still be released, with a notice that their passes can't be released, so a winner calling to ask which show they won can be told ([9a3dfc2](https://github.com/kalx-berkeley/staff-app/commit/9a3dfc2))
- Make navigation buttons on the venue, promoter, show and Specialty Music Show pages real links, so Ctrl-click or middle-click opens them in a new tab ([957486a](https://github.com/kalx-berkeley/staff-app/commit/957486a))
- Hide the feedback button from signed-out guests in the DJ studio and station office, since feedback needs a login. The on-air description check no longer moves the show form's buttons out from under a click, the delete-show dialog says the show can be restored from Promotions → Admin, and on phones spin-match pop-ups drop in at the top instead of covering "I'm off the mic" ([b2bba7e](https://github.com/kalx-berkeley/staff-app/commit/b2bba7e))
- Check for new staging deploys every 5 minutes instead of every 2 ([2c70265](https://github.com/kalx-berkeley/staff-app/commit/2c70265))

### Added

- Add the KALX Staff Guide at `/guide/`, task-by-task help for the staff site with short screen-recorded clips of each task, covering the basics, the pass giveaway, KALX Staff Admin and KALX Staff Analytics. Each page of the site has a Help link to its guide page, and DJ studio and station office guests can read it too ([de76396](https://github.com/kalx-berkeley/staff-app/commit/de76396)), ([eba0ca3](https://github.com/kalx-berkeley/staff-app/commit/eba0ca3)), ([8c13cf8](https://github.com/kalx-berkeley/staff-app/commit/8c13cf8)), ([6fbf480](https://github.com/kalx-berkeley/staff-app/commit/6fbf480)), ([7b9c554](https://github.com/kalx-berkeley/staff-app/commit/7b9c554)), ([537636a](https://github.com/kalx-berkeley/staff-app/commit/537636a)), ([8638d40](https://github.com/kalx-berkeley/staff-app/commit/8638d40))
- Remind promotions reps to tag bands when publishing a show (or updating a published one) with no bands tagged in its event name, with a "Publish anyway" button. Movie theaters never remind, and venues and promoters can turn the reminder off ([3089e8e](https://github.com/kalx-berkeley/staff-app/commit/3089e8e))
- Give promoters a win frequency limit and New Show Defaults (pass pairs, staff pass adjustment, on-air description, caller and staff instructions, lottery, DJ self-assignment restriction and planned close), which replace the venue's for that promoter's shows ([aacb8d4](https://github.com/kalx-berkeley/staff-app/commit/aacb8d4))
- Add an On-air winners tab to KALX Staff Analytics, with a page per winner showing their wins, win-limit blocks and what happened next, plus "announced on air" metrics on the overview, venues, venue page and Promotions reps tabs, and a "Given away + tried" column on the DJs tab ([a3cb409](https://github.com/kalx-berkeley/staff-app/commit/a3cb409))
- Show promotions reps' phone numbers on the Venues pages ([a963b4c](https://github.com/kalx-berkeley/staff-app/commit/a963b4c))
- Add `backend/scripts/enrich_station_ids.py`, which looks up the artists behind the automation system's station IDs on MusicBrainz, ahead of station ID spin notifications. It caches every response so it can be stopped and re-run, and waits out MusicBrainz being busy before exiting with a message saying where it stopped ([3824e54](https://github.com/kalx-berkeley/staff-app/commit/3824e54)), ([a660369](https://github.com/kalx-berkeley/staff-app/commit/a660369))
- Download the KALX Staff Guide's clips, which are stored in Git LFS, during deploys ([986fd67](https://github.com/kalx-berkeley/staff-app/commit/986fd67))

### Removed

- Remove the "Top DJs by pass pairs given away" and "Utilization by promoter" metrics from KALX Staff Analytics ([a3cb409](https://github.com/kalx-berkeley/staff-app/commit/a3cb409))

## [1.23.0] - 2026-11-28

### Changed

- Stop treating Spinitron's automation flag as "no live DJ". Live DJs' playlists are often created by the station's automation system, so they were shown as a pre-recorded show and their giveaways went unattributed. A slot now counts as no one only when its persona is a placeholder, such as KALX Overnights. The directory's Sublist DJ shift check no longer leaves out automated playlists, and says it can't tell live shifts from pre-recorded ones ([2741395](https://github.com/kalx-berkeley/staff-app/commit/2741395))

### Added

- Add an "Add to Calendar" button (Google Calendar link or .ics file, in Pacific time) to the staff show page of a show the staff member has claimed a staff pass for ([d73d1ff](https://github.com/kalx-berkeley/staff-app/commit/d73d1ff)), ([4e9cb66](https://github.com/kalx-berkeley/staff-app/commit/4e9cb66))
- Show who posts each venue's shows on KALX Staff Analytics' Promotions reps tab, with each person's share, plus a collapsed list of venues with no shows posted in the window ([e8c258e](https://github.com/kalx-berkeley/staff-app/commit/e8c258e))
- Autocomplete the event type and actor email filters in KALX Staff Admin's audit log ([2895a0f](https://github.com/kalx-berkeley/staff-app/commit/2895a0f))

## [1.22.0] - 2026-11-24

### Changed

- Ask about a +1 guest's fallback as two questions: whether the staff member goes to the show without their guest, and whether a bumped guest goes on the alternate list or the staff member is told right away. A summary line says what the chosen answers do ([a66715b](https://github.com/kalx-berkeley/staff-app/commit/a66715b))
- Start a new show's genre as film when its venue is a movie theater ([14a9176](https://github.com/kalx-berkeley/staff-app/commit/14a9176))
- Count claimed staff passes, not available ones, in the promotions show page's Staff Passes heading, and drop its "Remove guest" button ([030d882](https://github.com/kalx-berkeley/staff-app/commit/030d882))
- Only offer "Fix guest name" when the venue requires guest names ([029e7dd](https://github.com/kalx-berkeley/staff-app/commit/029e7dd))

### Added

- Ask DJs who leave the giveaway page without Give Away or Tried whether nobody called in, so they can record Tried from the show page ([9ed1ccf](https://github.com/kalx-berkeley/staff-app/commit/9ed1ccf))
- Link to My Passes from the staff show page of a show the staff member has a staff or tabler pass for ([67aa2c4](https://github.com/kalx-berkeley/staff-app/commit/67aa2c4))

### Fixed

- Keep staff signed in when they follow a link into the site from somewhere else (Gmail, Slack, Airtable, …), instead of sending them to the Google account chooser. The login session cookie now stays SameSite=Lax when mod_auth_openidc extends it ([4c19b6a](https://github.com/kalx-berkeley/staff-app/commit/4c19b6a))

## [1.21.0] - 2026-11-22

### Changed

- Show the first contact's fields on the venue and promoter forms without clicking Add Contact ([2c306ae](https://github.com/kalx-berkeley/staff-app/commit/2c306ae))
- Refresh the DJ show list, show page and giveaway page every minute while they're showing and when the DJ comes back to the tab, so a tab left open notices when a show closes ([7dff130](https://github.com/kalx-berkeley/staff-app/commit/7dff130))

### Added

- Let promotions link an on-air caller's phone numbers in a new Linked Callers section on Promotions → Admin, which suggests similar-name winners with different numbers and links, merges, unlinks or dismisses them, all recorded in the audit log. The venue win-frequency check covers every linked number, the DJ warning says when the earlier win was under a linked number without showing it, and KALX Staff Analytics counts a linked caller as one repeat winner ([5516e15](https://github.com/kalx-berkeley/staff-app/commit/5516e15))
- Record auto-closed shows in the audit log ([8ae84d7](https://github.com/kalx-berkeley/staff-app/commit/8ae84d7))

### Fixed

- Tell DJs "Don't announce this show on air" on the DJ show and giveaway pages for a show that's closed or past its planned close time, in place of "I'm off the mic", the winner form and Tried. DJs could reach these pages from an old tab, Back or the greyed-out View button, announce passes and only find out on Tried. Tried is now also refused after the planned close time, like giveaways ([7dff130](https://github.com/kalx-berkeley/staff-app/commit/7dff130))

## [1.20.0] - 2026-11-21

### Changed

- Drop the typed DJ names from passes, on-air winners, attempts, lottery entries, Specialty Music Show DJs and analytics, now that each is credited to a persona or show. The name matching and `backend/scripts/spinitron_identity_report.py` go too ([9d27689](https://github.com/kalx-berkeley/staff-app/commit/9d27689))
- Match spins, feature-bin releases and KALX Live! bands against a show's tagged bands only, never its show name, so the DJ show page only pops up matches the on-air DJ can give passes away for. Back on the DJ show page returns to the page the DJ came from, and one show's page state no longer carries over to the next ([3ad315e](https://github.com/kalx-berkeley/staff-app/commit/3ad315e))
- Open co-announce tabler passes to all Active staff a set number of days before the close (7 by default, set on the show form) ([0c4355c](https://github.com/kalx-berkeley/staff-app/commit/0c4355c))
- Treat "DJ in training" staff as DJs, like Sublist DJs ([4e4c9a8](https://github.com/kalx-berkeley/staff-app/commit/4e4c9a8))
- Hide shows more than 7 days ago on `/staff` My Passes, with a My/All button pair to show them ([acb825b](https://github.com/kalx-berkeley/staff-app/commit/acb825b)), ([95c8e34](https://github.com/kalx-berkeley/staff-app/commit/95c8e34))
- Say when the on-air slot is a pre-recorded show, instead of that no DJ is in the schedule ([775680c](https://github.com/kalx-berkeley/staff-app/commit/775680c))
- Sync the Spinitron on-air schedule every hour instead of every 6 hours ([d944927](https://github.com/kalx-berkeley/staff-app/commit/d944927))
- Group similar spellings of a caller's name in KALX Staff Analytics' on-air winner metrics ([c322796](https://github.com/kalx-berkeley/staff-app/commit/c322796))
- Keep the venue and promoter lists' filters in the URL, so Back restores them ([257edd9](https://github.com/kalx-berkeley/staff-app/commit/257edd9))
- Clear typed text in the DJ/show picker that isn't a real DJ or show ([d39e836](https://github.com/kalx-berkeley/staff-app/commit/d39e836))
- Log an error for each unknown `.env` setting at startup instead of failing to start ([feb334b](https://github.com/kalx-berkeley/staff-app/commit/feb334b))

### Added

- Keep staff who must be under 21 on the show date from claiming staff or tabler passes, entering the lottery, joining the alternate list or bringing a +1 guest to 21+ shows, and warn staff who might be. The birth year comes from Airtable and is never shown. The staff show list badges affected shows, and staff already holding a pass get a warning to release it ([ecbd409](https://github.com/kalx-berkeley/staff-app/commit/ecbd409))
- Email the Publicity department heads when a tabler claims or releases their tabler pass ([4a0f3d1](https://github.com/kalx-berkeley/staff-app/commit/4a0f3d1))
- Let promotions sort the shows list by close date ([4ec65e0](https://github.com/kalx-berkeley/staff-app/commit/4ec65e0))
- Show the reservation date on reserved on-air pass pairs ([2631072](https://github.com/kalx-berkeley/staff-app/commit/2631072))
- Show the exact time when hovering a scheduled job's Last Run or Next Run in KALX Staff Admin ([868739a](https://github.com/kalx-berkeley/staff-app/commit/868739a))

### Removed

- Remove Legacy Import, and the DJ name autocomplete it was the last user of ([feb334b](https://github.com/kalx-berkeley/staff-app/commit/feb334b))

### Fixed

- Credit a FREEFORM playlist to its persona on the DJ pages, instead of treating it as no one on air, which left those DJs unattributed and hid their pre-assigned passes ([3ddd68a](https://github.com/kalx-berkeley/staff-app/commit/3ddd68a))

## [1.19.0] - 2026-11-17

### Changed

- Work out who's on air from the Spinitron schedule and recent spins, and show that persona or show on the DJ pages instead of asking for a DJ name. The giveaway page and "Your pre-assigned shows" name who's on air, with "If this isn't you, create your Spinitron playlist", and in the last 10 minutes of a slot offer to switch early to the next DJ or show. A DJ running over keeps the credit until the next DJ logs a track, and a sub takes over once their own playlist has a track. The schedule is also re-synced 10 minutes before each slot ([208bb10](https://github.com/kalx-berkeley/staff-app/commit/208bb10)), ([517b071](https://github.com/kalx-berkeley/staff-app/commit/517b071))
- Credit giveaways, attempts and reservations made on the DJ pages to the persona or show on air, decided by the server. When no one is on air the page warns but still allows the giveaway, which is recorded as unattributed ([6b63c88](https://github.com/kalx-berkeley/staff-app/commit/6b63c88))
- Show every giveaway under its persona's or show's current name. Every past giveaway, attempt and KALX Staff Analytics event is linked to a persona or show from its DJ name ([373ef06](https://github.com/kalx-berkeley/staff-app/commit/373ef06))
- Show the on-air persona's or show's giveaways on the DJ My Passes page, and every persona and show a staff member belongs to on the `/staff` My Passes history, which is now open to talk show members who aren't Sublist DJs ([517b071](https://github.com/kalx-berkeley/staff-app/commit/517b071)), ([a6193dc](https://github.com/kalx-berkeley/staff-app/commit/a6193dc))
- Group KALX Staff Analytics' DJs tab by persona and by show (a giveaway during a music show counts for the show), with an "Unattributed" row ([a6193dc](https://github.com/kalx-berkeley/staff-app/commit/a6193dc))
- Pick who gave away a winner entered on the show form from the persona and show list. Leaving it blank records the winner as unattributed instead of "Unknown" ([9eb0d6e](https://github.com/kalx-berkeley/staff-app/commit/9eb0d6e))
- Match DJ names in `backend/scripts/spinitron_identity_report.py` against the nightly copy of Spinitron's persona directory, so its online and `--offline` reports agree ([1fa0465](https://github.com/kalx-berkeley/staff-app/commit/1fa0465))

### Added

- Add a Giveaway Credit section to Promotions → Admin, which lists recent giveaways (unattributed ones by default) and lets promotions re-credit any of them to a persona or show. Each change is recorded in the audit log ([9eb0d6e](https://github.com/kalx-berkeley/staff-app/commit/9eb0d6e))

### Fixed

- Find the Spinitron persona in Airtable DJ Name links that end at the persona ID, with no trailing slash ([3cc028b](https://github.com/kalx-berkeley/staff-app/commit/3cc028b))

## [1.18.0] - 2026-11-16

### Changed

- Pick a DJ persona or a show from a list, instead of typing a DJ name, when promotions pre-assign a pass pair, when staff reserve on-air pass pairs or enter the DJ lottery, and when editing a Specialty Music Show's DJs. Promotions can pick any current staff member's persona or any music or talk show, each labelled by kind, and "suggest by date" and "suggest by genre" suggest them too. Staff pick from their own personas and the shows they're members of, starting with the persona scheduled on the pass's date. Pre-assigning a persona on a day the schedule doesn't show them warns but still saves. When a staff member has several personas, those with no playlist in the last 6 months are hidden unless already assigned ([ef99dad](https://github.com/kalx-berkeley/staff-app/commit/ef99dad))
- Make Specialty Music Show membership follow the DJ's Spinitron persona rather than their typed name. Existing DJs are linked to their persona automatically; a DJ who can't be linked yet stays on the show, marked as not linked ([ef99dad](https://github.com/kalx-berkeley/staff-app/commit/ef99dad))

### Added

- Sync Spinitron persona names, and the date of each staff persona's last playlist, every night. Site admins can also run the sync from KALX Staff Admin ([ef99dad](https://github.com/kalx-berkeley/staff-app/commit/ef99dad))
- Add a `fix` command to `backend/scripts/spinitron_identity_report.py`, which corrects a stored DJ name in every table (or only a given column or show), after showing what it would change and asking, and records the change in the audit log ([9f504e3](https://github.com/kalx-berkeley/staff-app/commit/9f504e3))

## [1.17.0] - 2026-11-15

### Changed

- Rename Specialty Shows to Specialty Music Shows ([ead58d4](https://github.com/kalx-berkeley/staff-app/commit/ead58d4))
- Put each winner's name first in the guest list ([8269426](https://github.com/kalx-berkeley/staff-app/commit/8269426))
- Send notification emails from "KALX Staff App <noreply@kalx.berkeley.edu>" instead of the bare address. `EMAIL_FROM_NAME` sets the name ([75899c5](https://github.com/kalx-berkeley/staff-app/commit/75899c5))
- Format the winner's phone number as it's typed or pasted on the DJ giveaway form and the DJ's winner edit form ([1176414](https://github.com/kalx-berkeley/staff-app/commit/1176414))
- Keep the shows lists' scroll position when going back from a show, on the staff, DJ and promotions shows pages ([3862de5](https://github.com/kalx-berkeley/staff-app/commit/3862de5))

### Added

- Add Talk & Info Shows, managed by staff at Staff → Talk & Info Shows. Their members are staff members rather than DJ names, and they can reserve on-air pass pairs and enter the DJ lottery for the show without being Sublist DJs ([ead58d4](https://github.com/kalx-berkeley/staff-app/commit/ead58d4))
- Show the KALX call-in number on the DJ show page so DJs can announce it ([d141cbf](https://github.com/kalx-berkeley/staff-app/commit/d141cbf))
- Add `backend/scripts/spinitron_identity_report.py`, which lists the stored DJ names that don't match a Spinitron persona or show, and lets them be mapped by hand to a persona, a show or no one, ahead of the move to Spinitron personas ([27bb7fb](https://github.com/kalx-berkeley/staff-app/commit/27bb7fb))

### Fixed

- Fix the DJ giveaway page's show info overflowing its box in narrow windows ([9271ca9](https://github.com/kalx-berkeley/staff-app/commit/9271ca9))

## [1.16.0] - 2026-11-14

### Changed

- Group every venue setting that pre-fills new shows in a "New Show Defaults" box on the venue form, separate from the guest list requirements, which apply to every show at close ([746090d](https://github.com/kalx-berkeley/staff-app/commit/746090d))
- Mark tagged bands with no MusicBrainz match more faintly, and don't open an empty popup for them ([15b71b0](https://github.com/kalx-berkeley/staff-app/commit/15b71b0))
- Return to the short link after logging out to switch Google accounts from the short link error page, instead of landing on the home page ([f01dd50](https://github.com/kalx-berkeley/staff-app/commit/f01dd50))
- Record an audit log entry for every tabler pass release, including tabler passes released by lowering a show's tabler pass count ([9e51064](https://github.com/kalx-berkeley/staff-app/commit/9e51064))

### Added

- Let venues set a default Staff Pass Adjustment, which new shows at the venue start with, for venues that always give more or fewer staff passes than one per pass pair ([746090d](https://github.com/kalx-berkeley/staff-app/commit/746090d))
- Link each venue to the staff shows page filtered to that venue: a Shows button on the promotions Venues page, and the venue name on the staff Venues page. The shows page opens its filters when the link sets one ([7aad79e](https://github.com/kalx-berkeley/staff-app/commit/7aad79e))
- Show the venue logo's size on the venue form, with a note when an upload will be scaled down, and let new venues have a logo ([41c987e](https://github.com/kalx-berkeley/staff-app/commit/41c987e))
- Let site admins release anyone's tabler pass. The tabler is emailed with the admin's name ([9e51064](https://github.com/kalx-berkeley/staff-app/commit/9e51064))

## [1.15.0] - 2026-11-13

### Changed

- Show every date and time in Pacific time, to the minute, in emails and on every page. Emails no longer print raw UTC times, and times the browser used to read as local time are now correct ([0e5ed62](https://github.com/kalx-berkeley/staff-app/commit/0e5ed62))
- Restyle the show information on the staff and promotions show pages as labelled fields in a grid that fits the screen width, with shaded boxes for descriptions and instructions, genre tags, and rep cards with phone and email links ([0e4f1dc](https://github.com/kalx-berkeley/staff-app/commit/0e4f1dc))
- Style the specialty show page, profile, promoter and venue forms and add-guest form to match the rest of the site, and use the page font in form controls instead of the browser's monospace ([a510bbf](https://github.com/kalx-berkeley/staff-app/commit/a510bbf))
- Sort venues ignoring a leading "The" and case everywhere venues are listed, including pickers, the deleted venues list and the analytics venue tables ([83a46f1](https://github.com/kalx-berkeley/staff-app/commit/83a46f1))
- Say "no callers" instead of "failed" for on-air giveaway attempts on the show page and in KALX Staff Analytics ([48a1c14](https://github.com/kalx-berkeley/staff-app/commit/48a1c14))
- Keep the shows pages' filters in the URL, so Back returns to the same filtered list ([0eafdf5](https://github.com/kalx-berkeley/staff-app/commit/0eafdf5))
- Show cached band popup info straight away, even when it has expired, and refresh it in the background. Saving a show's band tags now caches each artist's info, so the popup only waits for artists that were never looked up ([d33e8ba](https://github.com/kalx-berkeley/staff-app/commit/d33e8ba))
- Show the DJ Name box's name on DJ studio guests' log lines, and the page each tab is on (and for how long) on the version and spin-match polls in the access logs ([10b3d62](https://github.com/kalx-berkeley/staff-app/commit/10b3d62)), ([bfc80fc](https://github.com/kalx-berkeley/staff-app/commit/bfc80fc))

### Added

- Let venues and promoters turn on "Track when I've called in the passes". A closed show's guest list then has a Mark Passes Called In button, a reminder until it's clicked, and a "called in" line with the time, the rep's name and Undo. Re-opening the show clears it ([572361a](https://github.com/kalx-berkeley/staff-app/commit/572361a))
- Let a venue give staff passes for a different date than the on-air pass pairs ("Staff show's date, in days after the on-air show" on the venue form). Each new single-day show there becomes an on-air show with the pass pairs and a staff show with the staff passes, whose date, time and close the rep can adjust. Shows can now have 0 pass pairs; the DJ view hides those, and the staff view hides shows with no staff passes ([cc116b2](https://github.com/kalx-berkeley/staff-app/commit/cc116b2)), ([a6db228](https://github.com/kalx-berkeley/staff-app/commit/a6db228))
- Log an audit event when a DJ clicks Tried on a giveaway ([4804470](https://github.com/kalx-berkeley/staff-app/commit/4804470))

## [1.14.0] - 2026-11-12

### Changed

- Rename the show page's "Promotions Contact" heading to "KALX Promotions Rep" ([0140ddf](https://github.com/kalx-berkeley/staff-app/commit/0140ddf))
- Label the on-air and staff sections of the venue guest list ([cc5217d](https://github.com/kalx-berkeley/staff-app/commit/cc5217d))
- Ignore a leading "The" when sorting shows by venue name ([3f409b9](https://github.com/kalx-berkeley/staff-app/commit/3f409b9))
- Separate the DJ giveaway form's winner fields from the Tried button. The winner fields are grouped with Give Away under "Caller won", Tried and an explanation of what it does sit below, and the form uses the page's DJ Name box (now marked required) instead of asking for the DJ name a second time ([b208a28](https://github.com/kalx-berkeley/staff-app/commit/b208a28))
- Show how many pass pairs are left on the DJ giveaway page instead of a "waiting" row for each one ([02af9a5](https://github.com/kalx-berkeley/staff-app/commit/02af9a5))
- Mark the selected view in the view switcher with an arrow, a thicker accent bar and bold text under a "Switch view" heading, instead of a "Current" tag that read as "DJ Current" ([2d8fe8e](https://github.com/kalx-berkeley/staff-app/commit/2d8fe8e))
- Let promotions staff previewing the DJ view away from the DJ studio use the giveaway form, checks included. Give Away and Tried only pretend to save, and a pretend giveaway lasts for the browser tab, so the rest of the DJ view behaves as it does after a real one. Who gets the preview now depends on whether the backend would accept the giveaway, not on their role ([83323db](https://github.com/kalx-berkeley/staff-app/commit/83323db))
- Warn a DJ before showing a show they already gave a pair away for this DJ shift not to announce it, since they can't record a winner, and stop offering Clothespin for it ([83323db](https://github.com/kalx-berkeley/staff-app/commit/83323db))
- Delete old pre-deploy database backups after each deploy's backup, keeping 7 days on staging and 30 on production, and always at least the newest 5 and 10 ([172f7f8](https://github.com/kalx-berkeley/staff-app/commit/172f7f8))

### Added

- Add tabler passes for the Publicity department at co-announce shows. They come out of the show's staff passes (2 by default when Co-Announce is checked), are first come, first served, and never have a +1 guest, an alternate list or a lottery. Promotions can assign one to any current staff member, and tablers appear on the guest list as "KALX Co-Announce Table" ([e179a5c](https://github.com/kalx-berkeley/staff-app/commit/e179a5c))
- Add a staff Venues page listing each venue's KALX promotions reps, searchable by venue, rep name or rep email. The promotions Venues page shows and searches the reps too ([d6be5a8](https://github.com/kalx-berkeley/staff-app/commit/d6be5a8))
- Add "available passes" filters: the staff Shows page can show only shows with staff passes left to claim, and the DJ Shows page only shows the DJ can give away a pair for now. Both leave out shows past their planned close time ([105d9cc](https://github.com/kalx-berkeley/staff-app/commit/105d9cc))
- Let a venue share another venue's win frequency limit ("Shares a win frequency limit with" on the venue form), so a caller's wins at any venue in the family count against one limit. The DJ banner and warning name the sister venues ([25dc9fd](https://github.com/kalx-berkeley/staff-app/commit/25dc9fd))
- Add staff instructions to shows, which only staff see on the staff show page, never the DJ view or guests. A venue's default is filled into its new shows ([9db73ba](https://github.com/kalx-berkeley/staff-app/commit/9db73ba))
- Email staff pass winners a reminder that they're on the guest list when a show closes, with the show's time, staff instructions and link, unless the close already emails them ([34547ad](https://github.com/kalx-berkeley/staff-app/commit/34547ad))
- Add a tooltip beside each "View" button on the DJ Shows page saying why the show has no "Give Away" ([83323db](https://github.com/kalx-berkeley/staff-app/commit/83323db))

### Removed

- **Breaking:** remove smtp2go email support. Email is always sent through the local SMTP relay (`LOCAL_SMTP_HOST`/`LOCAL_SMTP_PORT`), and `SMTP2GO_API_KEY` is ignored ([486e752](https://github.com/kalx-berkeley/staff-app/commit/486e752))

### Fixed

- Fix shows being flagged for releases that have left the feature bin, by reading the sheet's "Currently Active Titles by Date" tab instead of "Current Active A-Z". This takes setting `FEATURE_BIN_SHEET_GID` on the server to that tab's `gid` ([e9f359e](https://github.com/kalx-berkeley/staff-app/commit/e9f359e))
- Fix the DJ show page thanking the DJ for a giveaway after they clicked Tried. It now says the attempt was recorded and the pass is still available ([43ecfcf](https://github.com/kalx-berkeley/staff-app/commit/43ecfcf))
- Fix DJ names not matching when they differ in case or surrounding spaces, in the DJ's giveaway history and the one-pair-per-show-per-shift check ([83323db](https://github.com/kalx-berkeley/staff-app/commit/83323db))
- Fix tooltips closing straight after a tap on Android ([83323db](https://github.com/kalx-berkeley/staff-app/commit/83323db))

## [1.13.3] - 2026-11-11

### Fixed

- Fix staging deploys failing for every commit after the first. Staging copied the newest commit on `main` out of the server's copy of the repository without fetching it first, so it couldn't find it. Production deploys weren't affected ([e4bed78](https://github.com/kalx-berkeley/staff-app/commit/e4bed78))

## [1.13.2] - 2026-11-11

### Changed

- Deploy from the server instead of GitHub Actions, so deploys start on time and GitHub has no access to the server. A systemd timer deploys the newest commit on `main` to staging within about 2 minutes of its tests passing, and the newest release to production at 3:51am Pacific. A failed production deploy rolls back to what was live, and failed deploys and production deploys are emailed to `WEBMASTER_EMAIL`. Each environment's settings now live only in its `.env` on the server ([b36e13a](https://github.com/kalx-berkeley/staff-app/commit/b36e13a))
- Run the tests on every push to `main`, including docs-only pushes, since a commit is only deployed once its tests have passed ([b36e13a](https://github.com/kalx-berkeley/staff-app/commit/b36e13a))

### Removed

- Remove the GitHub Actions deploy, including its nightly scheduled run, and `scripts/deploy-staging.sh` ([b36e13a](https://github.com/kalx-berkeley/staff-app/commit/b36e13a))

### Fixed

- Fix the nightly deploy waiting forever, without saying so, for a release whose tests never ran. It now emails instead. This happened to v1.13.1, whose commit only changed the changelog, so v1.13.1 was never deployed to production; this release includes its changes ([9ca7008](https://github.com/kalx-berkeley/staff-app/commit/9ca7008))
- Fix every deploy warning that it couldn't delete leftover backend folders holding only Python caches. Those folders are now removed ([31bf2ad](https://github.com/kalx-berkeley/staff-app/commit/31bf2ad))

## [1.13.1] - 2026-11-11

### Changed

- Dim a show on the DJ shows page, and offer View instead of Give Away Passes, once the DJ has given away a pass pair for it this DJ shift, since they can't give away another ([0ef0580](https://github.com/kalx-berkeley/staff-app/commit/0ef0580))
- Warn a DJ before showing a show whose remaining pass pairs are all pre-assigned to other DJs, naming those DJs and their airdates, and offer to pick a different show ([0ef0580](https://github.com/kalx-berkeley/staff-app/commit/0ef0580))

### Fixed

- Fix late-starting scheduled production deploys restarting production during live DJ hours. A scheduled run that starts outside 3:05–5:50am Pacific now deploys nothing, and the release waits for the next night. Manual deploys still deploy right away ([ea2dd32](https://github.com/kalx-berkeley/staff-app/commit/ea2dd32))

## [1.13.0] - 2026-11-10

### Added

- Add KALX Staff Analytics at `/analytics/` for site admins and promotions admins. It shows pass giveaway, short link and site usage metrics for a chosen time window, with an explanation of each metric. It tracks signed-in active days, DJ studio and station office sessions, "I'm off the mic" page visits, spin match popups and `/go/` redirects, and rolls them up to daily counts after 13 months ([#18](https://github.com/kalx-berkeley/staff-app/pull/18))
- Let promotions enter on-air and staff winners by hand when creating or editing a show, under Advanced, for carrying winners over from a cancelled, postponed or moved show. These winners skip the venue's win frequency limit and the lottery, and no one is notified ([a37ac1d](https://github.com/kalx-berkeley/staff-app/commit/a37ac1d))
- Let the on-air DJ correct the name, phone and email of a pass pair winner they recorded, within 4 hours of the giveaway and before the show closes ([0b17b50](https://github.com/kalx-berkeley/staff-app/commit/0b17b50))
- Link to a band's homepage, Bandcamp, Discogs, lyrics, free streaming and SoundCloud pages from its popup, whichever MusicBrainz lists ([aeaae3b](https://github.com/kalx-berkeley/staff-app/commit/aeaae3b))

### Changed

- Show a success message instead of the "already given away" warning right after a DJ gives away a pass pair ([92e3f41](https://github.com/kalx-berkeley/staff-app/commit/92e3f41))

## [1.12.2] - 2026-11-07

### Added

- List an existing show's recorded on-air winners and staff claims on the legacy import page, each with a Release button. Releasing promotes alternates and sends emails as usual ([585893c](https://github.com/kalx-berkeley/staff-app/commit/585893c))

## [1.12.1] - 2026-11-07

### Added

- Let promotions staff enter staff pass alternates, in queue order and with any +1 guests, on the legacy import page, for new and existing shows. As in the app, staff must hold every staff pass first, with none held for a +1 guest. Imported alternates aren't emailed

## [1.12.0] - 2026-11-07

### Changed

- Deploy production releases at 4am Pacific instead of as soon as they're published, so production doesn't restart while live DJs are using the system. A manual workflow run can still deploy the newest release right away ([44b33ef](https://github.com/kalx-berkeley/staff-app/commit/44b33ef))
- Read department names from the Department Heads table, since the All departments table is gone. The existing departments are kept if no record has a usable name ([4dd2cbf](https://github.com/kalx-berkeley/staff-app/commit/4dd2cbf))

### Added

- Reload open tabs after a deploy, so a tab left open, like the one in the DJ studio, doesn't keep running old code against the new backend. A tab reloads on the next page change or after 10 idle minutes, or after an idle hour if something was typed on the page, and offers a Reload button until then ([0668cc4](https://github.com/kalx-berkeley/staff-app/commit/0668cc4))

### Fixed

- Fix a page that fails to render or load leaving a blank screen. It now shows an error with a Retry button, and a tab asking for page code that a deploy removed reloads itself ([0668cc4](https://github.com/kalx-berkeley/staff-app/commit/0668cc4))

## [1.11.0] - 2026-11-05

### Changed

- Replace Extra Staff Passes on the show form with a Staff Pass Adjustment, which raises or lowers a show's staff passes from the standard one per pass pair. A show can have no staff passes, which also blocks staff lottery entry ([b077e95](https://github.com/kalx-berkeley/staff-app/commit/b077e95))
- Send each person one email when a show closes, instead of a separate email for each outcome ([#13](https://github.com/kalx-berkeley/staff-app/pull/13))
- List a show's staff passes by claim time: staff claims oldest first, then guest holds, then available passes ([e495246](https://github.com/kalx-berkeley/staff-app/commit/e495246))
- Set lottery winners' claim times to when they entered, so a winner cut by a pass reduction rejoins the alternate list by entry time instead of behind every lottery loser ([e495246](https://github.com/kalx-berkeley/staff-app/commit/e495246))
- Count only the pass pairs a DJ can give away on the DJ shows page, and offer View Show instead of Give Away when every pair left is pre-assigned to another DJ ([2882ff7](https://github.com/kalx-berkeley/staff-app/commit/2882ff7))
- Stack list view row actions on phones on the DJ shows page, and scroll the table sideways instead of clipping its buttons ([0af699a](https://github.com/kalx-berkeley/staff-app/commit/0af699a))
- Name the signed-in user, or `not-logged-in` for guests, along with the IP address on backend log lines, so limit who can read the journal accordingly ([1741f33](https://github.com/kalx-berkeley/staff-app/commit/1741f33))
- Cache directory photos for a year, using URLs that change when the photo or its format does ([04cb8e9](https://github.com/kalx-berkeley/staff-app/commit/04cb8e9))

### Added

- Let staff put their +1 guest on the alternate list when claiming a pass, entering the lottery or joining the alternate list. Two new options choose whether the staff member still attends if their guest has no pass when the show closes. Waiting guests get freed passes behind staff alternates and are listed in their own section. Existing claims, entries and alternates keep the choice they already made ([#13](https://github.com/kalx-berkeley/staff-app/pull/13), [3331d1d](https://github.com/kalx-berkeley/staff-app/commit/3331d1d))
- Let staff add a guest after claiming a pass, and remove their guest while keeping their own pass ([#13](https://github.com/kalx-berkeley/staff-app/pull/13))
- Let venues and promoters hold the emails telling +1 hosts and alternates the outcome when a show closes, until a KALX promotions rep sends them from the show page. This gives a rep time to ask the venue for more passes, reopen and re-close the show before anyone is told. Held emails are dropped once the show date passes ([4b373c5](https://github.com/kalx-berkeley/staff-app/commit/4b373c5))
- Add Clothespin to the DJ shows page, which reserves one unclaimed pass pair for today under a current DJ or specialty show name, and Release Reservation for a pre-assigned pair ([0af699a](https://github.com/kalx-berkeley/staff-app/commit/0af699a))
- Show alternates' contact details and queue times to promotions staff, and list a closed show's alternates below its guest list ([b8559a1](https://github.com/kalx-berkeley/staff-app/commit/b8559a1), [98da000](https://github.com/kalx-berkeley/staff-app/commit/98da000))

### Fixed

- Fix deleting a show leaving its lottery entries in place with no notice to the entrants. They're now emailed and their entries removed ([f32afd3](https://github.com/kalx-berkeley/staff-app/commit/f32afd3))
- Fix a direct staff claim bumping the guest on whichever card was clicked, which could bump an earlier claimer's guest. It now always bumps the newest guest ([e495246](https://github.com/kalx-berkeley/staff-app/commit/e495246))
- Fix a restart auto-closing a show that a rep reopened after its planned close time ([4b373c5](https://github.com/kalx-berkeley/staff-app/commit/4b373c5))
- Fix validation errors from schema validators returning a 500 instead of a 422 ([b077e95](https://github.com/kalx-berkeley/staff-app/commit/b077e95))
- Fix DJs' My Giveaways missing pre-assigned pairs whose name differs only in case ([0af699a](https://github.com/kalx-berkeley/staff-app/commit/0af699a))

## [1.10.0] - 2026-11-01

### Changed

- Make a show belong to its own promoter's KALX promotions reps, or its venue's when it has no promoter. A venue's default promoter now only pre-fills new shows. My Shows, show emails and promotions contacts follow this rule, and a show with a promoter uses the promoter's guest list requirements ([267f093](https://github.com/kalx-berkeley/staff-app/commit/267f093))
- Call a staff member and their guest a pair of passes on guest lists, and stop the auto-close email listing the guest hold as a second pass ([267f093](https://github.com/kalx-berkeley/staff-app/commit/267f093))
- Explain on the show form that any genre can be typed, separated by commas ([267f093](https://github.com/kalx-berkeley/staff-app/commit/267f093))
- Explain the venue form's Win Frequency Limit in a tooltip ([a71570a](https://github.com/kalx-berkeley/staff-app/commit/a71570a))

### Added

- Let venues and promoters include only staff pass winners' email addresses in the guest list, without DJs asking on-air winners for one. Venues and promoters that required email addresses still collect them from all winners ([267f093](https://github.com/kalx-berkeley/staff-app/commit/267f093))

## [1.9.1] - 2026-10-23

### Fixed

- Fix `/go/` short links telling staff in the station office to sign in without letting them. The station office network now goes through the Google login for short links like the rest of the site; only DJ studio computers, which can't sign in, skip it and are told to open the link elsewhere. Apache's `staff.conf` and `staff.stage.conf` must be updated when this is deployed ([d185836](https://github.com/kalx-berkeley/staff-app/commit/d185836))
- Fix station office guests on pass giveaway pages having no way to sign in. Staff whose session ran out now get a "Staff? Sign in" link that signs them in and returns them to the page ([d185836](https://github.com/kalx-berkeley/staff-app/commit/d185836))
- Fix staff whose session expired in an open tab getting an error instead of being asked to sign in again, and the expired session being logged as a possible bypass of Apache ([d185836](https://github.com/kalx-berkeley/staff-app/commit/d185836))

## [1.9.0] - 2026-10-22

### Changed

- Let 🆕 (new, not yet Active) staff use the staff app with the same roles and access as Active staff. The Airtable sync now imports them too. Only Active staff can claim staff passes, enter the staff pass lottery, join the alternate list, be site admins or use the Sublist DJ actions. The directory marks 🆕 staff with a badge ([eff5d69](https://github.com/kalx-berkeley/staff-app/commit/eff5d69))
- Stop telling staff pass lottery and alternate winners that they and their guest are on the guest list before the show closes. The emails now explain that a guest pass is only held until then, and that another staff member can still take it ([a93ec43](https://github.com/kalx-berkeley/staff-app/commit/a93ec43))
- Require a Spinitron link for each specialty show, and let promotions staff and a show's owners retire specialty shows and make them current again ([9bc3352](https://github.com/kalx-berkeley/staff-app/commit/9bc3352))
- Call venue and promoter owners "KALX promotions reps" in the pass giveaway, so they aren't mistaken for the venue's owners ([c1a458f](https://github.com/kalx-berkeley/staff-app/commit/c1a458f))
- Warn about a venue address's state or zip code only when it's at the end of the address, so house numbers no longer trigger the warning ([0d8078d](https://github.com/kalx-berkeley/staff-app/commit/0d8078d))
- Turn off the KALX Staff Directory in production while it's under construction, with the new `DIRECTORY_ENABLED` setting (off by default; deploys turn it on in staging only). When off, its API, scheduled jobs and profile page aren't registered, and the sub-site and its KALX Staff Admin section are hidden ([775f659](https://github.com/kalx-berkeley/staff-app/commit/775f659))
- Refresh KALX Workforms from Airtable nightly instead of every 15 minutes ([3176ceb](https://github.com/kalx-berkeley/staff-app/commit/3176ceb))

### Added

- Let venues be movie theaters. Shows at a movie theater have a movie rating (G, PG, PG-13, R, NC-17 or Not Rated) instead of an age restriction, and movie theaters have a default movie rating ([ef0e965](https://github.com/kalx-berkeley/staff-app/commit/ef0e965))
- Let wheelchair accessibility be Unknown for shows and venues ([adf2a17](https://github.com/kalx-berkeley/staff-app/commit/adf2a17))
- Add an option for venues with a logo to show their name next to the logo on the DJ show and giveaway pages. It's off by default, so existing venues still show only their logo ([67757a8](https://github.com/kalx-berkeley/staff-app/commit/67757a8))
- Add a profile page to the KALX Staff Directory at `/directory/me`, which site admins can open for anyone. It shows more than the directory does, the Sublist DJ requirements with their evidence, and a year of workforms. It also has an edit form, where a DJ name can be added from a Spinitron DJ or playlist link. Only the person and Active Paid Staff can save changes, and saving stays off until the new `AIRTABLE_STAFF_EDIT_ENABLED` setting is turned on. Site admins also get read-only views of anyone's workforms and set DJ Quiz deadlines in KALX Staff Admin ([9bc3352](https://github.com/kalx-berkeley/staff-app/commit/9bc3352), [1c38d7b](https://github.com/kalx-berkeley/staff-app/commit/1c38d7b), [ac009cb](https://github.com/kalx-berkeley/staff-app/commit/ac009cb))
- Add a People tab for KALX Workforms department heads, which lists who reported hours in their department in N of the last M months (2 of 3 by default). Heads can add people to their department from it once `AIRTABLE_STAFF_EDIT_ENABLED` is on ([1890ece](https://github.com/kalx-berkeley/staff-app/commit/1890ece), [31db04e](https://github.com/kalx-berkeley/staff-app/commit/31db04e))
- Add a Work types tab where KALX Workforms department heads offer predefined types of work for their departments, and choose whether staff can also describe other work in their own words (the default) ([99637ce](https://github.com/kalx-berkeley/staff-app/commit/99637ce))

### Fixed

- Fix closing a show during its lottery window leaving every lottery entrant without a pass. Its lottery is now drawn first ([492892b](https://github.com/kalx-berkeley/staff-app/commit/492892b))
- Fix reopening a show with the lottery on returning an error, and publishing a show with the lottery on drawing it about 7 hours late ([46291e0](https://github.com/kalx-berkeley/staff-app/commit/46291e0))
- Fix emptying a show's on-air description or caller special instructions, or a venue's win frequency, keeping the old value ([5e56327](https://github.com/kalx-berkeley/staff-app/commit/5e56327))
- Keep the KALX Workforms review card on screen while the list scrolls, and make clear that department heads don't need to submit a workform ([1890ece](https://github.com/kalx-berkeley/staff-app/commit/1890ece))

## [1.8.0] - 2026-10-18

### Changed

- Turn off the KALX Workforms sub-site in production while it's under construction, with the new `WORKFORMS_ENABLED` setting (off by default; deploys turn it on in staging only). When off, its API, scheduled jobs and Airtable syncs aren't registered and the sub-site is hidden ([51bf3a1](https://github.com/kalx-berkeley/staff-app/commit/51bf3a1))
- Suggest switching Google accounts on the `/go/` link page shown to people who aren't active staff, like the rest of the site's access page ([ea78cfb](https://github.com/kalx-berkeley/staff-app/commit/ea78cfb))

## [1.7.0] - 2026-10-17

### Changed

- Move scheduled jobs, the audit log and staging impersonation out of the pass giveaway's Admin page into the new KALX Staff Admin sub-site at `/admin/`. Sub-sites register their own scheduled jobs, so the KALX Workforms jobs are listed there too, and the Directory and Workforms get a button to end an impersonation ([8b4e7ae](https://github.com/kalx-berkeley/staff-app/commit/8b4e7ae), [2e88cd2](https://github.com/kalx-berkeley/staff-app/commit/2e88cd2))
- Split admins into two groups, both checked against the real signed-in user rather than anyone they're impersonating. Site admins (department heads, Paid Staff and the emails in the new `SITE_ADMIN_EMAILS` setting, all Active) can use everything. Promotions admins (the Promotions department) can use the pass giveaway's Admin page, see scheduled jobs without running them, and see only the pass giveaway's audit log entries. Every audit log entry now records which area it belongs to ([79880b7](https://github.com/kalx-berkeley/staff-app/commit/79880b7))
- Default the audit log to the last 7 days ([f1eae25](https://github.com/kalx-berkeley/staff-app/commit/f1eae25))
- Rename "Pass Call Instructions" to "call-in instructions" on the venue and promoter forms, and correct the help text, which said DJs see them ([1a5ec07](https://github.com/kalx-berkeley/staff-app/commit/1a5ec07))
- Clarify the venue and promoter form fields for show sourcing, default pass pairs and guest list requirements, and add tooltips to the promoter form's instruction fields ([cac344b](https://github.com/kalx-berkeley/staff-app/commit/cac344b), [e7996f5](https://github.com/kalx-berkeley/staff-app/commit/e7996f5))
- Simplify the staff and DJ My Passes pages: hide passes for shows more than 3 days past, drop winners' names and phone numbers from Given Away, and list only published shows under Pre-assigned to You ([8ef21da](https://github.com/kalx-berkeley/staff-app/commit/8ef21da), [b87b346](https://github.com/kalx-berkeley/staff-app/commit/b87b346), [8baeedb](https://github.com/kalx-berkeley/staff-app/commit/8baeedb))
- Leave FREEFORM and OVERNIGHTS out of DJ name suggestions and autocompletes (configurable with `SPINITRON_NON_DJ_SHOW_TITLES`) ([8ef21da](https://github.com/kalx-berkeley/staff-app/commit/8ef21da))
- Show staff +1 guest holds as guest holds, not second claims, on the promotions show page ([8ef21da](https://github.com/kalx-berkeley/staff-app/commit/8ef21da))
- Open the new show's page after publishing it, and open the next pass pair with a blank pre-assign form after saving a suggestion ([8ef21da](https://github.com/kalx-berkeley/staff-app/commit/8ef21da))
- Show the Winner Phone tooltip only for venues with a win frequency limit ([8ef21da](https://github.com/kalx-berkeley/staff-app/commit/8ef21da))
- Limit the show close date picker to dates up to the show date ([f1eae25](https://github.com/kalx-berkeley/staff-app/commit/f1eae25))
- Put the cursor in the staff directory search box when the page opens ([c16ca5c](https://github.com/kalx-berkeley/staff-app/commit/c16ca5c))
- Compress JSON, web manifests, icons and fonts with Apache's mod_deflate. Apache's `staff.conf` and `staff.stage.conf` must be updated and `a2enmod deflate` run when this is deployed ([8ef21da](https://github.com/kalx-berkeley/staff-app/commit/8ef21da))

### Added

- Add the KALX Workforms sub-site at `/workforms/`, marked as under construction and not yet the official way to submit workforms. Staff build each month's workform from entries (hours, description and an optional date) per department and submit it to the Airtable workforms table; it shows whether the 6-hour monthly minimum is met, except in months a leave of absence overlaps. Department heads, from the Airtable "Department Heads" table, approve or deny each department's hours. Reminder and review emails, with per-user email settings, are sent only when `WORKFORMS_EMAILS_ENABLED` is set, which defaults to off ([1e9a35d](https://github.com/kalx-berkeley/staff-app/commit/1e9a35d), [1850c44](https://github.com/kalx-berkeley/staff-app/commit/1850c44), [58544d5](https://github.com/kalx-berkeley/staff-app/commit/58544d5))
- Add Short Links: site admins manage `/go/<slug>` links in KALX Staff Admin, and only active staff can follow them. Apache's `staff.conf` and `staff.stage.conf` must be updated when this is deployed, to proxy `/go/` to the backend ([0089a82](https://github.com/kalx-berkeley/staff-app/commit/0089a82))
- Let promotions add extra staff passes to a show, beyond the usual one per pass pair, under Advanced on the show form ([fa3ed68](https://github.com/kalx-berkeley/staff-app/commit/fa3ed68))
- Add a default on-air description and caller special instructions to venues, which a new show at that venue starts with. Changing the show's venue replaces the text only if it's empty or still the previous venue's default. The venue's on-air description gets the same value-neutral language check as the show form's ([8c83912](https://github.com/kalx-berkeley/staff-app/commit/8c83912))
- Add show sourcing instructions to venues and promoters: notes for promotions staff on how to find out which shows a venue or promoter will give passes for, and how many ([ad18335](https://github.com/kalx-berkeley/staff-app/commit/ad18335))
- Warn DJs on the show page when they've already given away a pair for that show this shift ([bfbee8f](https://github.com/kalx-berkeley/staff-app/commit/bfbee8f))
- Add an email link for promotions contacts on the staff show page ([8ef21da](https://github.com/kalx-berkeley/staff-app/commit/8ef21da))
- Add a Tag button for band selections made by touch or keyboard ([8ef21da](https://github.com/kalx-berkeley/staff-app/commit/8ef21da))
- Add staff name autocomplete to Legacy Import's claimant fields and to staging impersonation, and DJ name autocomplete and field tooltips to Legacy Import ([313e019](https://github.com/kalx-berkeley/staff-app/commit/313e019), [8ef21da](https://github.com/kalx-berkeley/staff-app/commit/8ef21da))
- Apply the value-neutral description check and the venue's winner email and guest name rules in Legacy Import ([8ef21da](https://github.com/kalx-berkeley/staff-app/commit/8ef21da))

### Fixed

- Fix emptying a venue's or promoter's call-in instructions keeping the old text ([ad18335](https://github.com/kalx-berkeley/staff-app/commit/ad18335))
- Fix every edit to a published auto-close show rescheduling its auto-close job; the job now changes only when the show's status or close settings do ([3f954cc](https://github.com/kalx-berkeley/staff-app/commit/3f954cc))
- Fix restarts re-running already-drawn lotteries and logging a "deadline already passed" warning for each ([24de2a5](https://github.com/kalx-berkeley/staff-app/commit/24de2a5))
- Widen the KALX Staff Admin page so the audit log's Details column fits ([2e88cd2](https://github.com/kalx-berkeley/staff-app/commit/2e88cd2))

## [1.6.1] - 2026-10-10

### Changed

- Remove contact details that DJ studio and station office guests (no Google login) don't need from pass giveaway responses: staff phones and emails, winner emails, and promotions, venue and specialty-show owner contacts for every guest, plus winner phones for station office guests outside winner search ([6d85e14](https://github.com/kalx-berkeley/staff-app/commit/6d85e14))
- Limit viewing promoters to promotions staff ([6d85e14](https://github.com/kalx-berkeley/staff-app/commit/6d85e14))

### Removed

- Remove the unauthenticated `/api/users/debug/headers` endpoint ([6d85e14](https://github.com/kalx-berkeley/staff-app/commit/6d85e14))

### Fixed

- Fix the Airtable staff sync storing record IDs as departments (and so revoking department-based roles) now that the "Department" column links to the "All departments" table. The IDs are looked up there, and if any can't be found, that person's departments are left as they were and an error is reported ([d36141f](https://github.com/kalx-berkeley/staff-app/commit/d36141f))

## [1.6.0] - 2026-10-05

### Changed

- Sync staff from the "Online Staff App Directory" Airtable table instead of "KALX Active Staff Directory" by default (`AIRTABLE_TABLE_NAME` still overrides it) ([266bca8](https://github.com/kalx-berkeley/staff-app/commit/266bca8))
- Import only Airtable records whose Status includes "Active"; the new table also lists people who aren't active yet ("🆕"), and anyone listed but no longer Active loses access as if they'd left the table. `backend/scripts/delete_inactive_staff.py` removes the staff rows an earlier sync created for them ([3fd0c71](https://github.com/kalx-berkeley/staff-app/commit/3fd0c71))
- Take staff names from Airtable's "First Name" and "Surname" columns and pronouns from "Pronouns", instead of parsing them out of "Name" (which is still used as-is when both name columns are blank) ([997c221](https://github.com/kalx-berkeley/staff-app/commit/997c221))
- Simplify the page shown to Google accounts without access: a short note for people who aren't KALX staff, and three steps for staff signed in with the wrong Google account, with a link to the sign-in guide ([6d20991](https://github.com/kalx-berkeley/staff-app/commit/6d20991))

### Added

- Add the KALX Staff Directory at `/directory/`, where active staff can look up other active staff's photo, name, pronouns, DJ name, email, phone, departments, status, and titles and roles. Search, department and status filters, and sorting are kept in the URL so a view can be shared, and each person has a shareable detail page at `/directory/<id>`, with a "My record" shortcut to your own. Each DJ name links to its own Spinitron profile, and department and status tags link to the directory filtered on that value ([ab785dc](https://github.com/kalx-berkeley/staff-app/commit/ab785dc), [0b457bd](https://github.com/kalx-berkeley/staff-app/commit/0b457bd), [ed0261f](https://github.com/kalx-berkeley/staff-app/commit/ed0261f))
- Sync each staff member's pronouns, titles and roles, photo, and Airtable record ID from Airtable; photos (including iPhone HEIC/HEIF photos) are downloaded and resized only when they change, and an email address changed in Airtable now updates the existing staff record instead of creating a new one ([ab785dc](https://github.com/kalx-berkeley/staff-app/commit/ab785dc), [275b5a9](https://github.com/kalx-berkeley/staff-app/commit/275b5a9))
- Sync each staff member's leave of absence from Airtable's "LOA start" and "LOA end" columns. Staff can't claim a staff pass, enter the staff pass lottery, or join the alternate list for a show their leave covers; lottery entries and alternates whose leave covers the show are skipped when passes are handed out. Pre-assigning a pass pair to a DJ for a date during their leave shows a warning, promotions sees an "On leave" label on claimed passes and genre suggestions, and the directory sets apart staff on leave and shows the dates in their detail panel ([997c221](https://github.com/kalx-berkeley/staff-app/commit/997c221))
- In the directory, show the first line of each person's titles and roles under their name. DJ names of staff who can't sub for DJ shifts (not a Sublist DJ, or on leave by their leave dates or an "On leave" status) are greyed out and unlinked in the table, and their detail panel says why. The detail panel of anyone with an "On leave" status shows their leave dates, even past ones, or says none are on record ([61262d4](https://github.com/kalx-berkeley/staff-app/commit/61262d4))

## [1.5.0] - 2026-09-29

### Changed

- Serve the whole staff site from the app so it can host more sub-sites than the Radio Pass Giveaway: the frontend is served from the site root, and the API moves from `/pass-giveaway/api/` to `/api/`. Apache's `staff.conf` and `staff.stage.conf` must be updated when this is deployed ([1055355](https://github.com/kalx-berkeley/staff-app/commit/1055355))
- Replace the static staff portal landing page with a home page at `/` that shows a card for each sub-site you can use; Google accounts without access see the access help page there ([1055355](https://github.com/kalx-berkeley/staff-app/commit/1055355))
- Rename the browser tab and installed web app from "Radio Pass Giveaway" to "KALX Staff" outside the pass giveaway pages ([1055355](https://github.com/kalx-berkeley/staff-app/commit/1055355))

### Added

- Add links to the KALX Staff Portal home page and the other sub-sites at the top of the pass giveaway navigation ([1055355](https://github.com/kalx-berkeley/staff-app/commit/1055355))

## [1.4.0] - 2026-09-29

### Changed

- Rename the app's infrastructure from "promotions-app" to "staff-app" now that it is the KALX Staff App rather than only the pass giveaway: systemd units `staff-app-backend-{production,staging}`, deploy paths `~/staff-app-{production,staging}`, and database `staff-app.db`. The deploy migrates the server automatically; the Apache `Alias` and `<Directory>` paths must be updated to match ([35a1a49](https://github.com/kalx-berkeley/staff-app/commit/35a1a49))
- Cut the newest guest holds and then the newest staff claims (instead of random ones) when a show's pass count is reduced, and move cut claimers to the top of the alternate list ([839b714](https://github.com/kalx-berkeley/staff-app/commit/839b714))
- Link to the show's page from the email sent when a staff pass is released because its +1 guest was bumped ([839b714](https://github.com/kalx-berkeley/staff-app/commit/839b714))
- Only let staff release their own staff pass: the Release button now appears only on your own claim, and the API rejects staff releasing someone else's (promotions staff can still release any claim) ([839b714](https://github.com/kalx-berkeley/staff-app/commit/839b714))
- Keep users signed in for up to 7 days and across browser restarts, instead of ending every session within 8 hours; a session still ends after 24 hours without use ([a4967a7](https://github.com/kalx-berkeley/staff-app/commit/a4967a7))
- Make the DJ giveaway page a read-only preview for promotions staff: recording a giveaway or attempt now requires the DJ studio network (or, in staging, an active Sublist DJ) ([11de9d6](https://github.com/kalx-berkeley/staff-app/commit/11de9d6))
- Open My Passes to all staff and promotions members, showing their claimed staff passes and pending lottery entries; Sublist DJs still also see their giveaway history ([169a1a8](https://github.com/kalx-berkeley/staff-app/commit/169a1a8))
- Restyle the Legacy Import page to use the app's shared form styles ([d23f5bf](https://github.com/kalx-berkeley/staff-app/commit/d23f5bf))
- Improve mobile layouts: stack page headers above their buttons, let button rows wrap, and keep button labels on one line; shorten "Create New …" buttons to "New …" and "View Details" to "View" ([2d28edf](https://github.com/kalx-berkeley/staff-app/commit/2d28edf))

### Added

- Add a staff-pass alternate list: once every staff pass is held by a staff member, staff can join an ordered alternate list (with the same +1 guest options as a claim), and freed passes are assigned to the next alternate automatically with an email notification ([839b714](https://github.com/kalx-berkeley/staff-app/commit/839b714))
- Queue staff lottery losers as alternates in the order they entered, and state their alternate position in the lottery result email ([839b714](https://github.com/kalx-berkeley/staff-app/commit/839b714))
- Show alternates under a show's staff pass claims, and on My Passes, in amber with an "Alternate #N" label; promotions staff can remove alternates, who are emailed ([839b714](https://github.com/kalx-berkeley/staff-app/commit/839b714))
- Email alternates when a show closes without them getting a pass, when a reopened show puts them back in line, and when a show is deleted ([839b714](https://github.com/kalx-berkeley/staff-app/commit/839b714))
- Email staff pass holders when a show is deleted ([839b714](https://github.com/kalx-berkeley/staff-app/commit/839b714))
- Email staff whose pass is removed by a pass-count reduction, with their new alternate position ([839b714](https://github.com/kalx-berkeley/staff-app/commit/839b714))
- Add an "Add to Existing Show" mode to Legacy Import that backfills on-air winners and staff claims onto a show already created in the app, publishing it if it was still a draft ([d23f5bf](https://github.com/kalx-berkeley/staff-app/commit/d23f5bf))
- Let active Sublist DJ staff use the DJ view in staging without being on the DJ studio or station office network ([daf7372](https://github.com/kalx-berkeley/staff-app/commit/daf7372))
- Add a "Hide already closed shows" option, on by default, to the auto-close schedule on the Admin page ([d56d24d](https://github.com/kalx-berkeley/staff-app/commit/d56d24d))

### Fixed

- Show claim and giveaway times in Pacific time on the staff show page, staff and DJ My Passes, and the staff lottery deadline, matching the promotions and DJ show pages instead of the viewer's browser timezone ([839b714](https://github.com/kalx-berkeley/staff-app/commit/839b714))
- Fix the "log out and switch accounts" link on the unauthorized page, which didn't end the session, and always show Google's account chooser on sign-in so a wrong account isn't silently reused ([e560518](https://github.com/kalx-berkeley/staff-app/commit/e560518))
- Stop browsers from showing a cached copy of a sign-in-protected page after logout ([e560518](https://github.com/kalx-berkeley/staff-app/commit/e560518))
- Only schedule auto-close jobs while a show is published, so draft shows no longer appear on the Admin page's auto-close schedule ([2b3b7cf](https://github.com/kalx-berkeley/staff-app/commit/2b3b7cf))

## [1.3.0] - 2026-09-19

### Changed

- Show names instead of raw emails for users and owners across the staff app UI — the impersonate-user dropdown, owner lists (now mailto-linked), and the navigation pane's current/impersonated user display ([7aa4b64](https://github.com/kalx-berkeley/staff-app/commit/7aa4b64))
- Return every current spin/show match on each DJ poll instead of marking it delivered the moment it's computed, and let the DJ view dismiss each match explicitly per show ([8ab9b83](https://github.com/kalx-berkeley/staff-app/commit/8ab9b83))
- Highlight only DJ pre-assigned shows airing today; other pre-assigned shows render dimmed ([31202ed](https://github.com/kalx-berkeley/staff-app/commit/31202ed))
- Standardize button styling (primary/secondary/danger) across staff and promotions views ([d420cf5](https://github.com/kalx-berkeley/staff-app/commit/d420cf5))
- Move the "cannot pre-assign to own DJ name" error message to a clearer spot on the page ([66eb792](https://github.com/kalx-berkeley/staff-app/commit/66eb792))
- Show which tagged band a KALX Live! appearance is for and update the badge icon ([53be60b](https://github.com/kalx-berkeley/staff-app/commit/53be60b))
- Move `KALX_LIVE_CALENDAR_ID` from a GitHub Actions secret to a variable ([d63d680](https://github.com/kalx-berkeley/staff-app/commit/d63d680))

### Added

- Add a KALX Live! badge and popup that matches show artists against the public KALX Live! performance calendar via a nightly sync ([a7aad0f](https://github.com/kalx-berkeley/staff-app/commit/a7aad0f))
- Add the number of days until or since a KALX Live performance ([847f14a](https://github.com/kalx-berkeley/staff-app/commit/847f14a))
- Allow tagging show-name artists that have no MusicBrainz match ([147a558](https://github.com/kalx-berkeley/staff-app/commit/147a558))
- Add a shared `PersonAutocomplete` component and use it for owner fields on the venue form, promoter form, and specialty show detail ([7bfdb5c](https://github.com/kalx-berkeley/staff-app/commit/7bfdb5c))
- Add read-only viewing of specialty shows for non-owner staff, with a DJ badge and owner-email autocomplete ([f6155ae](https://github.com/kalx-berkeley/staff-app/commit/f6155ae))
- Add a specialty shows section, with Owner/DJ badges, to staff and promotions profile pages via a new `GET /api/specialty-shows/mine` endpoint ([fe2b8e4](https://github.com/kalx-berkeley/staff-app/commit/fe2b8e4))
- Add a current-view indicator to the navigation UI so users can see which of Promotions, Staff, or DJ they're in ([efe4943](https://github.com/kalx-berkeley/staff-app/commit/efe4943))
- Add a page indicator to the navigation pane highlighting the active page within a view ([f7fd7a9](https://github.com/kalx-berkeley/staff-app/commit/f7fd7a9))
- Give each page a descriptive browser tab title ([d6b7789](https://github.com/kalx-berkeley/staff-app/commit/d6b7789))
- Tag staging email subjects and bodies with `[STAGING]` when `ENVIRONMENT=staging` ([be414ef](https://github.com/kalx-berkeley/staff-app/commit/be414ef))
- Add a `--dj-name` argument to `test_user.py` ([a3e4f25](https://github.com/kalx-berkeley/staff-app/commit/a3e4f25))
- Add a `--sublist-dj` flag to `test_user.py create` ([4495218](https://github.com/kalx-berkeley/staff-app/commit/4495218))
- Add a script to create and delete staging test users ([72df53c](https://github.com/kalx-berkeley/staff-app/commit/72df53c))
- Add a script to mask phone numbers in staging ([4073263](https://github.com/kalx-berkeley/staff-app/commit/4073263))

### Fixed

- Fix staff pass guest-hold bumping and allow only one staff pass per show per staff member; the Claim button now disables once the current user already holds a pass ([205542d](https://github.com/kalx-berkeley/staff-app/commit/205542d))
- Exclude deactivated staff from the impersonation dropdown and the venue/promoter owner pickers ([5e4b0ac](https://github.com/kalx-berkeley/staff-app/commit/5e4b0ac))
- Fix the wrong domain in auto-close notification links, which pointed at a `kalx.berkeley.edu` fallback the app is never served from ([be414ef](https://github.com/kalx-berkeley/staff-app/commit/be414ef))
- Fix "past" mislabeling of scheduled lottery and auto-close jobs, and stop startup job restoration from skipping shows with no entries yet ([ff5bf41](https://github.com/kalx-berkeley/staff-app/commit/ff5bf41))
- Fix closed shows showing guest-hold staff passes as "Available" and allowing DJ pass-pair pre-assignment after the show closed ([4ef7670](https://github.com/kalx-berkeley/staff-app/commit/4ef7670))
- Refresh lottery status immediately after publish, unpublish, or reopen instead of showing stale status until the next full page load ([580cdcc](https://github.com/kalx-berkeley/staff-app/commit/580cdcc))
- Deactivate staff who are removed from Airtable instead of leaving their access in place indefinitely ([9165e4a](https://github.com/kalx-berkeley/staff-app/commit/9165e4a))
- Fix single-word artist and band names (e.g. "Trough") being silently excluded from KALX Live! and feature-bin matching, and extend the fix to Spinitron spin matching via a shared fuzzy-matching module ([5deab07](https://github.com/kalx-berkeley/staff-app/commit/5deab07))

## [1.2.0] - 2026-09-12

### Changed

- Replace native `<input type="date">` app-wide with a shared `react-day-picker` component; allows free-text date entry.
- Eliminate remaining full-page reloads on staff pass actions (claim, release, lottery enter/withdraw, pre-assign, remove) in favor of silent/local-state refreshes.
- Extend Spinitron forward-search window from 4 to 8 weeks; schedule lookups now consult both `/shows` and `/playlists` to catch pre-provisioned slots that `/shows` still shows as a placeholder DJ.
- Upgrade backend and frontend dependencies (pytest/httpx migration, vitest 4→5, testing-library 6→7, npm audit fix); hold TypeScript and jsdom back pending compatible tooling.
- Deduplicate near-identical code in `UserService`, `SpinitronService` pagination, and `SpecialtyShowDetail`'s save handlers.
- Improve Spinitron user-agent string, spin-match popup UI, and feature-bin fuzzy matching.

### Added

- Feature bin flags — shows are flagged on promotions/staff/DJ views when a performing artist has a new release in KALX's "feature bin," synced nightly from a Google Sheet, with a badge popup showing album/date/listen link.
- Spinitron-backed on-air awareness:
  - Auto-fills, validates, and auto-advances the DJ Name field from the live on-air schedule.
  - Restricts pass-pair reservation dates to a DJ's/specialty show's actual on-air schedule (with override).
  - Notifies DJs on-air when a played song matches a giveaway show, via a polled spin-matches endpoint.
  - Autocompletes for specialty show names and DJ history when building a roster.
  - Admin "Scheduled Jobs" panel can now manually clear/refresh the cached Spinitron schedule.
- Genre preferences & DJ suggestions — staff can set genre preferences; promotions gets a "Suggest DJ" flow on pre-assignment, by on-air date or by genre match.
- Content warnings — flags non-value-neutral language (praise, calls to action, "ticket" vs. "pass") in on-air descriptions.
- Add a LICENSE file and document app features in the README.
- Add a deploy script for faster test deployments.

### Fixed

- Sublist DJ status was missing from promotions-role staff responses, silently hiding the pass-pair reservation section for those users.
- 500 error on specialty-show DJ history lookback (was querying `/shows`, which rejects dates >1hr in the past; now uses `/playlists`).
- Several DJ pre-assignment schedule bugs: timezone bucketing (UTC vs. Pacific calendar day), redundant duplicate requests, and date-picker UX.
- Pre-assign close-date bound used the wrong date field (`show_date` instead of `planned_close_date`).
- `act()` warnings in tests rendering `DjNameInput`/`ShowForm`.
- Impersonation identity resolution was inconsistent across genre/notification preferences, show visibility, and pre-assignment audit attribution; also fixed `GenreTagInput` losing focus after each addition.

## [1.1.0] - 2026-09-10

### Changed

- Unified profile settings — promotions and staff profile pages now share a single `ProfileSettings` component (previously two near-duplicate implementations), removing ~270 lines of duplicated code.
- DJ pass-pair lottery calendar — date pickers for DJ pass-pair reservations now enforce the lottery blackout window (`dj_preassign_prohibition_days` before the planned close date) directly as the date input's max value, instead of only showing a warning after the fact. The lottery reservation form was also restyled to match the pass-card layout used elsewhere.

### Added

- Notification audit trail — email audit log entries on `/promotions/admin` now record whether a send actually succeeded, plus the mail server's response details (status code, request ID, email ID for smtp2go; host/port/refused recipients for local SMTP) or the specific error on failure. Previously, failed sends left no audit trail at all.
- Build info link — every layout (staff, DJ, promotions) now shows a link to build/version information, later moved from the top nav to the bottom of the page for less clutter.
- Notification preferences explainer — the profile page's email-notification toggle now lists exactly what it covers (lottery results, entry cancellations, venue-owner alerts) so users know what they're opting out of.
- MusicBrainz search feedback — the band annotator's MusicBrainz search now shows a loading indicator so users know a search is in progress rather than looking frozen.

### Fixed

- Staging nav scrolling — fixed a scrolling bug in the navigation bar on the staging site.

## [1.0.0] - 2026-09-10

_Initial production release._

[1.28.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.27.0...v1.28.0
[1.27.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.26.0...v1.27.0
[1.26.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.25.0...v1.26.0
[1.25.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.24.0...v1.25.0
[1.24.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.23.0...v1.24.0
[1.23.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.22.0...v1.23.0
[1.22.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.21.0...v1.22.0
[1.21.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.20.0...v1.21.0
[1.20.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.19.0...v1.20.0
[1.19.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.18.0...v1.19.0
[1.18.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.17.0...v1.18.0
[1.17.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.16.0...v1.17.0
[1.16.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.15.0...v1.16.0
[1.15.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.14.0...v1.15.0
[1.14.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.13.3...v1.14.0
[1.13.3]: https://github.com/kalx-berkeley/staff-app/compare/v1.13.2...v1.13.3
[1.13.2]: https://github.com/kalx-berkeley/staff-app/compare/v1.13.1...v1.13.2
[1.13.1]: https://github.com/kalx-berkeley/staff-app/compare/v1.13.0...v1.13.1
[1.13.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.12.2...v1.13.0
[1.12.2]: https://github.com/kalx-berkeley/staff-app/compare/v1.12.1...v1.12.2
[1.12.1]: https://github.com/kalx-berkeley/staff-app/compare/v1.12.0...v1.12.1
[1.12.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.11.0...v1.12.0
[1.11.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.10.0...v1.11.0
[1.10.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.9.1...v1.10.0
[1.9.1]: https://github.com/kalx-berkeley/staff-app/compare/v1.9.0...v1.9.1
[1.9.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.6.1...v1.7.0
[1.6.1]: https://github.com/kalx-berkeley/staff-app/compare/v1.6.0...v1.6.1
[1.6.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/kalx-berkeley/staff-app/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/kalx-berkeley/staff-app/releases/tag/v1.0.0
