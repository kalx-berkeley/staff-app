# The Studio Agent (caller ID)

The studio agent is a small program on the DJ studio Mac. It reads caller ID
from the two phone line modems and sends each call to the Radio Pass
Giveaway's DJ pages in Safari, over a WebSocket on `wss://localhost:8765`.
The design is in `specs/caller-id/plan.md`; the code is in `studio-agent/`.

It runs as a LaunchAgent, so only while someone is logged in to the Mac. It
listens on loopback only and accepts connections only from the staff site
(production and staging), so other computers and other websites can't read
callers' numbers.

## Installing or updating

On the studio Mac, logged in as the account the DJs use, open Terminal and
run (replacing the suffix with the staff site's, the part after `staff.`):

```sh
curl -fsSL https://raw.githubusercontent.com/kalx-berkeley/staff-app/main/studio-agent/install.sh \
  | sh -s -- --domain-suffix example.edu
```

The script downloads the latest release for the Mac, checks its checksum,
then:

1. Saves the allowed origins (`https://staff.<suffix>` and
   `https://staff.stage.<suffix>`) in the agent's config.
2. The first time only, creates the agent's own certificate authority (CA)
   and adds it to the login keychain. macOS asks for the account's password.
   The CA's key never leaves
   `~/Library/Application Support/KALX Studio Agent/`.
3. Issues a `localhost` cert from the CA. The agent replaces it by itself 30
   days before it expires (every 800 days), with no keychain prompt.
4. Installs and starts the LaunchAgent
   (`~/Library/LaunchAgents/edu.berkeley.kalx.studio-agent.plist`).

Then open `https://localhost:8765/` in Safari. It should say "KALX Studio
Agent … is running." with no certificate warning. A warning means the CA
isn't trusted: run the installed agent with `install --trust-ca`.

Updating is the same command. It keeps the CA, the config and the
calibration. `--domain-suffix` can be left out after the first install.

## Turning caller ID on

The DJ pages connect to the agent only when `CALLER_ID_ENABLED=true` is in
the environment's `backend/.env` (off by default), so a release can go out
before the agent is installed. With it off, the pages never connect to
`localhost` and report nothing, so there's no "agent unreachable" email. The
abusive callers list works either way.

The first time, at the studio:

1. Install the agent (above) and calibrate the lines (below).
2. Try it on staging, where it's on: open a show's giveaway page on the
   studio Mac and call each line. The calls show in **Recent calls**, and
   staging's KALX Staff Admin → **Studio Caller ID** says it's working.
3. Add `CALLER_ID_ENABLED=true` to production's `backend/.env`, restart its
   backend (`systemctl --user restart staff-app-backend-production`), and
   reload the DJ pages.

To turn it off again, set it to `false` and restart the backend.

## Calibrating the lines

The agent needs to know which modem is line 1 and which is line 2. With
both modems plugged in:

```sh
~/Library/Application\ Support/KALX\ Studio\ Agent/studio-agent calibrate
```

It stops the running agent, asks for a call to line 1 and then line 2 from
another phone, records which modem rang each time, and starts the agent
again. Modems are recognized by their USB serial number, so they can move
between USB ports. A modem without a unique serial number is recognized by
its device path (`/dev/cu.usbmodem14101`), which changes when it moves to
another USB port: calibrate again after moving one. Until it's calibrated, a
modem's calls show as "Line ?".

## Troubleshooting

- **Log**: `~/Library/Logs/KALX Studio Agent.log`. It records modems
  connecting and disconnecting and each call's progress, never callers'
  numbers.
- **Is it running?** `launchctl print gui/$(id -u)/edu.berkeley.kalx.studio-agent`
- **Restart it**: `launchctl kickstart -k gui/$(id -u)/edu.berkeley.kalx.studio-agent`
- **Remove it**: `studio-agent uninstall`. This keeps the data folder and
  the CA in the keychain.
- **No calls showing**: check both modems appear as `/dev/cu.usbmodem*`. The
  agent sends `AT+VCID=1` every time it opens a modem, so unplugging and
  replugging one is safe.

## What the DJ pages report

The agent has no credential for the staff site, so the DJ pages on the
studio Mac report for it:

- **Each call**, once it stops ringing, to the call log behind KALX Staff
  Analytics' Calls tab (`POST /api/pass-giveaway/analytics/studio-calls`).
  Every open window reports it; it's stored once. Calls while no DJ page is
  open aren't recorded.
- **Its health**, on every change and once a minute
  (`POST /api/dj/caller-id-status`): working, the agent unreachable (for 30
  seconds), a calibrated modem disconnected (or no modems at all), or the
  agent too old for the page's protocol. KALX Staff Admin's **Studio Caller
  ID** shows the latest, and the agent version against the one the web app
  expects (`STUDIO_AGENT_VERSION` in
  `backend/app/pass_giveaway/services/studio_agent.py`, which a test keeps in
  step with `studio-agent/version.go`).

A change that lasts 5 minutes is audit-logged (`studio_agent_status_changed`)
and, on production, emailed to `WEBMASTER_EMAIL` once, and again when it
changes back. Staging only writes the audit log.

## Developing without phones

Run the agent with simulated modems (line 1 and line 2). In simulate mode
it also accepts any `http://localhost` or `http://127.0.0.1` origin, for the
Vite dev server and the Staff Guide's capture tool:

```sh
cd studio-agent
go run . run --simulate --data-dir /tmp/studio-agent
go run . fake-call --data-dir /tmp/studio-agent --line 2 --number 4155555555 --name "SMITH JOHN"
```

`--number` can also be `P` (private) or `O` (unavailable), or left out for
no caller ID. A simulated call has caller ID 1.5 seconds after its first
ring and rings every 6 seconds (`--rings`, default 3), like a real line.

The browser has to trust the CA in `--data-dir` (`ca.pem`). Playwright's
`ignoreHTTPSErrors` covers it for the Staff Guide's capture scripts.

## Trying it on staging

A site admin can try caller ID on the staging site from their own computer,
with the simulated lines (staging's `backend/.env` needs
`CALLER_ID_ENABLED=true`):

1. Run the agent with simulated modems, allowing the staging site (replace
   the suffix), and trust its CA once so the browser accepts
   `wss://localhost:8765`:

   ```sh
   cd studio-agent
   go run . run --simulate --data-dir /tmp/sa --allow-origin https://staff.stage.example.edu
   security add-trusted-cert -r trustRoot -k ~/Library/Keychains/login.keychain-db /tmp/sa/ca.pem
   ```

   (Or, after a release, run the downloaded `studio-agent` binary the same
   way.)
2. In staging's KALX Staff Admin, impersonate the DJ studio network. The DJ
   pages then connect to the agent, as they do in the studio.
3. Ring a line: `go run . fake-call --data-dir /tmp/sa --line 2 --number 4155555555`.
   Use a staff member's number for the staff toast, a number on the abusive
   callers list for the warning, or a recent winner's for the frequent-caller
   notice.

Everything on the DJ pages works this way, but the call log and the status
reports only count the real studio network, so the Calls tab and KALX Staff
Admin's Studio Caller ID don't change. Remove the CA afterwards in Keychain
Access ("KALX Studio Agent local CA"), or keep it for next time.

## Releasing

1. Bump `Version` in `studio-agent/version.go` and `STUDIO_AGENT_VERSION`
   in `backend/app/pass_giveaway/services/studio_agent.py`, and add its section to
   `studio-agent/CHANGELOG.md`. Bump `ProtocolVersion` too if the messages
   changed (see its comment), and the frontend's
   `pass-giveaway/dj/callerId/protocol.ts` to match.
2. Commit, then tag and push: `git tag studio-agent-v0.2.0 && git push origin studio-agent-v0.2.0`.
3. The "Studio Agent" workflow tests, builds both Mac binaries and publishes
   the release. Then run the install command on the studio Mac.

## Messages

Every message is JSON with a `type`. Pages ignore types and fields they
don't know.

- `hello`, on connect: `agent_version`, `protocol`, `status`, and `calls`
  (every call from the last 15 minutes, oldest first).
- `call`, whenever a call starts or changes: `call`.
- `status`, when a modem connects or disconnects: `status`.

A call is `{id, line, started_at, ended_at, rings, number, number_status,
name}`. `line` is null for an uncalibrated modem. `number_status` is
`pending` (ringing, no caller ID yet), `known`, `private`, `unavailable`, or
`none` (ended without caller ID). A call ends 8 seconds after its last ring:
the modem can't tell answered from hung up. `status` is `{modems: [{id,
device, line, connected}]}`.
