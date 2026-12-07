# Studio Agent Changelog

The studio agent's releases, separate from the staff app's `CHANGELOG.md`.
Each `studio-agent-v<version>` tag needs a section here; the release
workflow publishes it as the release notes.

## [0.1.0]

- First release: reads caller ID from the DJ studio's two phone line modems
  and sends each call to the Radio Pass Giveaway's DJ pages over
  `wss://localhost:8765` (protocol 1.0).
- `install`, `calibrate`, `uninstall`, and `run --simulate` with `fake-call`
  for testing without phones.
