#!/usr/bin/env bash
# Exercise the built image against the exact local release in an empty tmpfs.
set -euo pipefail
cd "$(dirname "$0")/.."
scripts/package-discovery.sh | docker run --rm -i --network none \
    --tmpfs /homeassistant:rw,noexec,nosuid,nodev,size=8m \
    --entrypoint python3 "${1:-agentic-installer:ci}" -B -c '
import sys
from pathlib import Path
import install as app

root = Path("/homeassistant")
config = root / "configuration.yaml"
config.write_text("default_config: {}\n")
payload = sys.stdin.buffer.read()
app.fetch = lambda: payload
assert "Ready" in app.run(root, "check")
app.run(root, "install")
assert app.inspect(root / app.PREFIX) == app.PIN["files"]
assert "Already" in app.run(root, "install")
app.run(root, "restore")
assert not (root / app.PREFIX).exists()
assert config.read_text() == "default_config: {}\n"
print("PASS: offline app checked, installed, skipped duplicate and restored the packaged integration")
'
