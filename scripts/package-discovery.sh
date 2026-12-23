#!/usr/bin/env bash
# Write a config-root ZIP of the committed integration. One commit always gives
# the same bytes, so a release asset can be compared with the CI artifact.
# Usage: scripts/package-discovery.sh [commit] > agentic-discovery.zip
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -t 1 ]]; then
  echo "Redirect output to agentic-discovery.zip" >&2
  exit 2
fi
source=candidates/haos_discovery/custom_components/agentic_discovery
if ! commit=$(git rev-parse --verify --quiet "${1:-HEAD}^{commit}"); then
  echo "Unknown commit: ${1:-HEAD}" >&2
  exit 2
fi
# Uncommitted edits are not part of HEAD. Refuse instead of shipping a tree
# that differs from the one on disk.
if [[ $# -eq 0 && -n "$(git status --porcelain -- "$source")" ]]; then
  echo "Commit or discard the changes under $source first" >&2
  exit 2
fi
cd candidates/haos_discovery
# Entries take the commit time in UTC and are stored without compression, so
# neither the clock, the time zone nor the local zlib changes the result.
TZ=UTC exec git archive --format=zip -0 "$commit" custom_components/agentic_discovery
