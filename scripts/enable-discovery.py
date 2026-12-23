#!/usr/bin/env python3
"""Enable Agentic Home Discovery on a running Home Assistant with one command.

Copy .env.example to .env, fill in HA_URL and HA_TOKEN, then run:

    python3 scripts/enable-discovery.py

In order: check the token and the installed files, create a backup, add the
integration with no device family approved, then run a read-only check. No
device is added and Core is not restarted or upgraded. If the check fails,
the integration entry is removed again.

    python3 scripts/enable-discovery.py --status     read-only check
    python3 scripts/enable-discovery.py --rollback   remove the entry
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "agentic_discovery"
WRITE_CORES = ("2026.12.2", "2026.12.3")
STARTUP_SECONDS = 300
INSTALL = (
    "The integration files are not installed. In the Home Assistant terminal run:\n"
    "  cd /tmp && curl -fsSL -O {base}/agentic-discovery.zip -O {base}/SHA256SUMS"
    " && sha256sum -c SHA256SUMS && unzip -o agentic-discovery.zip -d /config && ha core restart"
)
RELEASE = "https://github.com/TED-H-com/agentic-smart-home/releases/latest/download"


class Stop(Exception):
    """A problem the operator can act on. The message is the whole story."""


class Missing(Stop):
    """Home Assistant does not have what was asked for, or not yet."""


def settings(path: Path) -> tuple[str, str]:
    """Read HA_URL and HA_TOKEN. The environment wins over the file."""
    values: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, found, value = line.partition("=")
            if found and not key.lstrip().startswith("#"):
                values[key.strip()] = value.split(" #")[0].strip().strip("\"'")
    url = os.environ.get("HA_URL") or values.get("HA_URL", "")
    token = os.environ.get("HA_TOKEN") or values.get("HA_TOKEN", "")
    if not url.startswith(("http://", "https://")) or not token:
        raise Stop(f"Set HA_URL and HA_TOKEN in {path} (copy .env.example) or in the environment.")
    return url.rstrip("/"), token


class Home:
    """Authenticated calls to one Home Assistant. The token is never printed."""

    def __init__(self, url: str, token: str) -> None:
        self.url = url
        self._token = token
        # Talk to the home directly, never through a proxy from the environment.
        self._opener = build_opener(ProxyHandler({}))

    def call(self, method: str, path: str, body: Any = None, wait: float = 30) -> Any:
        data = None if body is None else json.dumps(body).encode()
        headers = {"Authorization": "Bearer " + self._token, "Content-Type": "application/json"}
        request = Request(f"{self.url}/api/{path}", data=data, method=method, headers=headers)
        try:
            with self._opener.open(request, timeout=wait) as response:
                payload = response.read()
        except HTTPError as error:
            if error.code in (401, 403):
                raise Stop(
                    f"{method} /api/{path}: not allowed. HA_TOKEN must be a long-lived token of an administrator."
                ) from None
            kind = Missing if error.code == 404 else Stop
            raise kind(f"{method} /api/{path}: HTTP {error.code}") from None
        except (URLError, TimeoutError, OSError) as error:
            raise Stop(f"Cannot reach {self.url}: {getattr(error, 'reason', error)}") from None
        return json.loads(payload) if payload else None


def entry(home: Home) -> dict[str, Any] | None:
    found = home.call("GET", f"config/config_entries/entry?domain={DOMAIN}")
    return found[0] if found else None


def preflight(home: Home) -> dict[str, Any]:
    # Right after a restart Core answers before it has finished starting.
    deadline = time.monotonic() + STARTUP_SECONDS
    told = False
    while (config := home.call("GET", "config")).get("state") != "RUNNING":
        if time.monotonic() > deadline:
            raise Stop(f"Home Assistant is still {config.get('state')}. Try again when it has started.")
        if not told:
            print("...  waiting for Home Assistant to finish starting")
            told = True
        time.sleep(2)
    print(f"OK   Home Assistant Core {config['version']} is running")
    if config["version"] not in WRITE_CORES:
        print(f"NOTE adding devices is only enabled on Core {' and '.join(WRITE_CORES)}; this home stays read-only")
    if DOMAIN not in home.call("GET", "config/config_entries/flow_handlers"):
        raise Stop(INSTALL.format(base=RELEASE))
    print("OK   integration files are installed")
    return config


def backup(home: Home, config: dict[str, Any]) -> None:
    name = "before-agentic-discovery-" + time.strftime("%Y%m%d-%H%M%S")
    components = config["components"]
    print("...  creating a backup first; this can take several minutes")
    if "hassio" in components:
        home.call("POST", "services/hassio/backup_full", {"name": name}, wait=3600)
        print(f"OK   full backup created by the Supervisor: {name}")
    elif "backup" in components:
        home.call("POST", "services/backup/create", {}, wait=3600)
        print("OK   backup created by Home Assistant (Settings → System → Backups)")
    else:
        raise Stop("No backup service on this system. Make a backup yourself, then rerun with --no-backup.")


def add(home: Home) -> tuple[str, bool]:
    """Return the entry id and whether this run created it."""
    if (existing := entry(home)) is not None:
        print("OK   integration is already added; nothing changed")
        return existing["entry_id"], False
    flow = home.call("POST", "config/config_entries/flow", {"handler": DOMAIN})
    if flow.get("type") != "form":
        raise Stop(f"Home Assistant did not open the setup form: {flow.get('reason') or flow.get('type')}")
    # An empty list approves no device family. Nothing can be added yet.
    result = home.call("POST", "config/config_entries/flow/" + quote(flow["flow_id"]), {"domains": []})
    if result.get("type") != "create_entry":
        raise Stop(f"Setup did not finish: {result.get('reason') or result.get('errors') or result.get('type')}")
    print("OK   integration added with no device family approved")
    return result["result"]["entry_id"], True


def check(home: Home, entry_id: str, fresh: bool) -> None:
    """Read-only acceptance. Raises Stop when something is not as expected."""
    # A new entry registers its diagnostics a moment after it is created.
    deadline = time.monotonic() + 30
    while True:
        try:
            data = home.call("GET", "diagnostics/config_entry/" + quote(entry_id))["data"]
            break
        except Missing:
            if time.monotonic() > deadline:
                raise
            time.sleep(1)
    if data.get("entry_state") != "loaded":
        raise Stop(f"The integration is {data.get('entry_state')}, not loaded. See Settings → System → Logs.")
    if fresh and (data.get("approved_families") or data.get("external_tools")):
        raise Stop("A new entry must start with nothing approved.")
    reply = home.call("POST", "conversation/process", {"text": "scan home", "language": "en", "agent_id": entry_id})
    speech = reply["response"]["speech"]["plain"]["speech"]
    if reply["response"].get("response_type") == "error":
        raise Stop(f"The local assistant answered with an error: {speech}")
    discovery = data.get("discovery", {})
    print("OK   integration is loaded and the local assistant answers")
    print(f"     approved families: {', '.join(data.get('approved_families') or []) or 'none'}")
    print(f"     external AI tools (Preview): {'on' if data.get('external_tools') else 'off'}")
    print(f"     discovered {discovery.get('discovered')}, ready {discovery.get('ready')},"
          f" unapproved {discovery.get('unapproved') or {}}")
    print(f"     assistant: {speech}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true", help="read-only check of an enabled integration")
    mode.add_argument("--rollback", action="store_true", help="remove the integration entry")
    parser.add_argument("--no-backup", action="store_true", help="skip the backup; only after making one yourself")
    parser.add_argument("--env", type=Path, default=ROOT / ".env", help="settings file (default: .env)")
    args = parser.parse_args()
    try:
        home = Home(*settings(args.env))
        config = preflight(home)
        if args.rollback:
            if (existing := entry(home)) is None:
                print("OK   nothing to remove")
                return 0
            home.call("DELETE", "config/config_entries/entry/" + quote(existing["entry_id"]))
            print("OK   integration entry removed. Devices added through other integrations stay as they are.")
            return 0
        if args.status:
            if (existing := entry(home)) is None:
                raise Stop("The integration is not added yet. Run without --status to enable it.")
            check(home, existing["entry_id"], fresh=False)
            return 0
        created = False
        if entry(home) is None:
            if args.no_backup:
                print("NOTE backup skipped on request")
            else:
                backup(home, config)
        entry_id, created = add(home)
        try:
            check(home, entry_id, fresh=created)
        except Stop:
            if created:
                home.call("DELETE", "config/config_entries/entry/" + quote(entry_id))
                print("ROLLED BACK the entry this run added", file=sys.stderr)
            raise
    except Stop as problem:
        print(f"STOP {problem}", file=sys.stderr)
        return 1
    print("DONE Open Settings → Devices & services → Agentic Home Discovery to choose device families.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
