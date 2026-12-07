package main

// Version is this agent's release version. Bump it, and add a CHANGELOG.md
// entry, before pushing a studio-agent-v<Version> tag; the release workflow
// checks that the two match.
const Version = "0.1.0"

// ProtocolVersion is the version of the messages the agent sends. DJ pages
// accept any agent with the same major version and ignore fields they don't
// know, so adding a field only bumps the minor version. Changing or removing
// one bumps the major version, and pages then treat caller ID as off until
// the agent is updated.
const ProtocolVersion = "1.0"
