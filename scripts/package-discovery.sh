#!/usr/bin/env bash
# Write a config-root ZIP from the staged integration. Exclude local caches and lab code.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -t 1 ]]; then
  echo "Redirect output to agentic-discovery.zip" >&2
  exit 2
fi
tree=$(git write-tree)
exec git archive --format=zip "$tree:candidates/haos_discovery" custom_components/agentic_discovery
