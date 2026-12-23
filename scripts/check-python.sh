#!/usr/bin/env bash
# Lint and type-check every tracked Python module. The rules live in
# pyproject.toml; the tools and the Home Assistant types come from a pinned
# Core checkout whose virtualenv is prepared (see the release gate workflow).
# Usage: scripts/check-python.sh [Core checkout, default upstream-core]
set -euo pipefail
cd "$(dirname "$0")/.."
core=$(realpath "${1:-upstream-core}")
test -f "$core/tests/components/marketplace/__init__.py"
mapfile -d '' -t sources < <(git ls-files -z -- '*.py')
"$core/.venv/bin/ruff" check "${sources[@]}"
MYPYPATH="$core" "$core/.venv/bin/mypy" "${sources[@]}"
