#!/bin/sh
# Installs or updates the KALX studio agent on the DJ studio Mac.
#
#   curl -fsSL https://raw.githubusercontent.com/kalx-berkeley/staff-app/main/studio-agent/install.sh \
#     | sh -s -- --domain-suffix <the staff site's domain suffix>
#
# Downloads the latest studio-agent-v* release for this Mac (or the one in
# STUDIO_AGENT_VERSION, such as 0.1.0), checks its checksum, then runs
# `studio-agent install` with these arguments. Downloading with curl, not a
# browser, means macOS doesn't quarantine the binary. See
# docs/pass-giveaway/studio-agent.md.
set -eu

REPO=kalx-berkeley/staff-app
DIR="$HOME/Library/Application Support/KALX Studio Agent"

case "$(uname -m)" in
  arm64) ARCH=arm64 ;;
  x86_64) ARCH=amd64 ;;
  *) echo "Unsupported Mac: $(uname -m)" >&2; exit 1 ;;
esac

if [ -n "${STUDIO_AGENT_VERSION:-}" ]; then
  TAG="studio-agent-v$STUDIO_AGENT_VERSION"
else
  # Releases come newest first; app releases may be among them
  TAG=$(curl -fsSL "https://api.github.com/repos/$REPO/releases?per_page=100" \
    | grep -o '"tag_name": *"studio-agent-v[^"]*"' \
    | head -n 1 \
    | sed 's/.*"\(studio-agent-v[^"]*\)"/\1/')
  if [ -z "$TAG" ]; then
    echo "No studio agent release found" >&2
    exit 1
  fi
fi

BASE="https://github.com/$REPO/releases/download/$TAG"
FILE="studio-agent-darwin-$ARCH"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

echo "Downloading $TAG for $ARCH..."
curl -fsSL -o "$TMP/$FILE" "$BASE/$FILE"
curl -fsSL -o "$TMP/SHA256SUMS" "$BASE/SHA256SUMS"
(cd "$TMP" && grep " $FILE\$" SHA256SUMS | shasum -a 256 -c -)

mkdir -p "$DIR"
chmod 700 "$DIR"
chmod +x "$TMP/$FILE"
mv "$TMP/$FILE" "$DIR/studio-agent"

exec "$DIR/studio-agent" install "$@"
