#!/usr/bin/env bash
# Write a config-root ZIP of the committed integration. The time zone, the
# line-ending conversion and the large-file threshold are fixed here, so
# computers that differ in those settings rebuild the same bytes from one
# commit, and a release asset can be compared with the CI artifact.
# Usage: scripts/package-discovery.sh [commit] > agentic-discovery.zip
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -t 1 ]]; then
  echo "Redirect output to agentic-discovery.zip" >&2
  exit 2
fi
source=candidates/haos_discovery/custom_components/agentic_discovery
# An empty argument, as from an unset variable, must not quietly mean HEAD.
if [[ $# -gt 1 || ( $# -eq 1 && -z "$1" ) ]]; then
  echo "Usage: scripts/package-discovery.sh [commit] > agentic-discovery.zip" >&2; exit 2
fi
if ! commit=$(git rev-parse --verify --quiet "${1:-HEAD}^{commit}"); then echo "Unknown commit: ${1:-HEAD}" >&2; exit 2; fi
if [[ $# -eq 0 ]]; then
  # Name every new file, whatever status.showUntrackedFiles says.
  if ! changes=$(git status --porcelain --untracked-files=all -- "$source"); then
    echo "Cannot read the state of $source" >&2; exit 2
  fi
  if [[ -n "$changes" ]]; then echo "Commit or discard the changes under $source first" >&2; exit 2; fi
fi
cd candidates/haos_discovery
# The bytes are those of the commit: no line-ending conversion from local
# settings. A low core.bigFileThreshold would store the same files with other
# ZIP headers, so Git's default threshold is set here.
TZ=UTC exec git -c core.autocrlf=false -c core.eol=lf -c core.bigFileThreshold=512m archive --format=zip -0 "$commit" custom_components/agentic_discovery
