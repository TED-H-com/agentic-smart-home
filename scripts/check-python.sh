#!/usr/bin/env bash
# Use the same pinned Core checkout that runs the Marketplace contract test.
set -euo pipefail
cd "$(dirname "$0")/.."
core=$(realpath "${1:-upstream-core}")
test -f "$core/tests/components/marketplace/__init__.py"
mapfile -d '' -t sources < <(git ls-files -z -- '*.py')
"$core/.venv/bin/ruff" check "${sources[@]}"
MYPYPATH="$core" "$core/.venv/bin/mypy" --explicit-package-bases \
  --follow-imports=silent --check-untyped-defs --ignore-missing-imports "${sources[@]}"
