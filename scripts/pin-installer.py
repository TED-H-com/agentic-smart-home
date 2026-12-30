"""Refresh installer pins after changes to the tracked Discovery component."""
import hashlib
import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
base = root / "candidates/haos_discovery/custom_components/agentic_discovery"
paths = subprocess.check_output(["git", "ls-files", "."], cwd=base, text=True).splitlines()
pin = {
    "version": json.loads((base / "manifest.json").read_bytes())["version"],
    "files": {path: hashlib.sha256((base / path).read_bytes()).hexdigest() for path in paths},
}
(root / "agentic_installer/payload.json").write_text(json.dumps(pin, indent=2) + "\n")
