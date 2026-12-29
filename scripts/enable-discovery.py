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
import re
import sys
import time
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "agentic_discovery"
WRITE_CORES = ("2026.12.2", "2026.12.3", "2026.12.4")
STARTUP_SECONDS = 300
INSTALL = (
    "The integration files are not installed. In the Home Assistant terminal run:\n"
    "  cd /tmp && curl -fsSL -O {base}/agentic-discovery.zip -O {base}/SHA256SUMS"
    " && sha256sum -c SHA256SUMS && unzip -o agentic-discovery.zip -d /config"
    " && chmod go-w /config/custom_components"
    " && chmod -R go-w /config/custom_components/agentic_discovery && ha core restart"
)
RELEASE = "https://github.com/TED-H-com/agentic-smart-home/releases/latest/download"


class Stop(Exception):
    """A problem the operator can act on. The message is the whole story."""


class Missing(Stop):
    """Home Assistant does not have what was asked for, or not yet."""


class Unready(Stop):
    """Home Assistant did not answer, or answered that it cannot serve yet."""


class _Stay(HTTPRedirectHandler):
    """Never follow a redirect: it would carry the token to another address."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def settings(path: Path) -> tuple[str, str]:
    """Read HA_URL and HA_TOKEN. The environment wins over the file."""
    values: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, found, value = line.partition("=")
            if found and not key.lstrip().startswith("#"):
                values[key.strip()] = value.split(" #")[0].strip().strip("\"'")
    url = (os.environ.get("HA_URL") or values.get("HA_URL", "")).strip()
    token = (os.environ.get("HA_TOKEN") or values.get("HA_TOKEN", "")).strip()
    if not url.startswith(("http://", "https://")) or not token:
        raise Stop(f"Set HA_URL and HA_TOKEN in {path} (copy .env.example) or in the environment.")
    # Reject values the HTTP client would refuse. Its error would quote them.
    if re.search(r"[\s\x00-\x1f\x7f]", url):
        raise Stop("HA_URL must be one address without spaces or line breaks.")
    if "@" in urlsplit(url).netloc:
        raise Stop("HA_URL must not carry a user name or password.")
    if not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", token):
        raise Stop("HA_TOKEN has characters a token cannot contain. Paste the long-lived token alone.")
    return url.rstrip("/"), token


class Home:
    """Authenticated calls to one Home Assistant. The token is never printed."""

    def __init__(self, url: str, token: str) -> None:
        self.url = url
        self._token = token
        # Talk to the home directly, never through a proxy from the environment.
        self._opener = build_opener(ProxyHandler({}), _Stay())

    def call(self, method: str, path: str, body: Any = None, wait: float = 30) -> Any:
        data = None if body is None else json.dumps(body).encode()
        headers = {"Authorization": "Bearer " + self._token, "Content-Type": "application/json"}
        what = f"{method} /api/{path}"
        try:
            request = Request(f"{self.url}/api/{path}", data=data, method=method, headers=headers)
            with self._opener.open(request, timeout=wait) as response:
                payload = response.read()
        except HTTPError as error:
            if error.code in (401, 403):
                raise Stop(
                    f"{what}: not allowed. HA_TOKEN must be a long-lived token of an administrator."
                ) from None
            if 300 <= error.code < 400:
                raise Stop(
                    f"{self.url} redirects to another address. The token is not sent there. "
                    "Set HA_URL to the address Home Assistant itself answers on."
                ) from None
            if error.code == 404:
                raise Missing(f"{what}: HTTP 404") from None
            kind = Unready if error.code >= 500 else Stop
            raise kind(f"{what}: HTTP {error.code}") from None
        except (URLError, OSError, HTTPException) as error:
            raise Unready(f"Cannot reach {self.url}: {getattr(error, 'reason', error)}") from None
        except ValueError:
            # The client quotes the offending header or address. Do not repeat it.
            raise Stop("The request could not be built. Check HA_URL and HA_TOKEN.") from None
        try:
            return json.loads(payload) if payload else None
        except ValueError:
            raise Stop(f"{what}: the answer is not JSON. Is HA_URL a Home Assistant address?") from None


def entry(home: Home) -> dict[str, Any] | None:
    found = home.call("GET", f"config/config_entries/entry?domain={DOMAIN}")
    return found[0] if found else None


def preflight(home: Home) -> dict[str, Any]:
    # During a restart Core refuses connections, then answers 5xx, then
    # answers before it has finished starting. A wrong token fails at once.
    deadline = time.monotonic() + STARTUP_SECONDS
    told = False
    while True:
        try:
            config = home.call("GET", "config")
            if config.get("state") == "RUNNING":
                break
            waiting = f"Home Assistant is still {config.get('state')}"
        except Unready as problem:
            waiting = str(problem)
        if time.monotonic() > deadline:
            raise Stop(f"{waiting}. Try again when Home Assistant has started.")
        if not told:
            print(f"...  waiting up to {STARTUP_SECONDS // 60} minutes for Home Assistant to start ({waiting})")
            told = True
        time.sleep(2)
    print(f"OK   Home Assistant Core {config['version']} is running")
    if config["version"] not in WRITE_CORES:
        print(f"NOTE adding devices is only enabled on Core {', '.join(WRITE_CORES)}; this home stays read-only")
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


def add(home: Home) -> str:
    """Create the entry with nothing approved and return its id."""
    flow = home.call("POST", "config/config_entries/flow", {"handler": DOMAIN})
    if flow.get("type") != "form":
        raise Stop(f"Home Assistant did not open the setup form: {flow.get('reason') or flow.get('type')}")
    try:
        # An empty list approves no device family. Nothing can be added yet.
        result = home.call("POST", "config/config_entries/flow/" + quote(flow["flow_id"]), {"domains": []})
    except Stop as problem:
        # The answer can be lost after Home Assistant already made the entry.
        raise Stop(f"{problem}. Run again with --status to see whether the entry exists, or --rollback.") from None
    if result.get("type") != "create_entry":
        raise Stop(f"Setup did not finish: {result.get('reason') or result.get('errors') or result.get('type')}")
    print("OK   integration added with no device family approved")
    return result["result"]["entry_id"]


def remove(home: Home, entry_id: str) -> None:
    """Take back the entry this run added. Never hides the first problem."""
    try:
        home.call("DELETE", "config/config_entries/entry/" + quote(entry_id))
    except Stop as problem:
        print(f"NOT ROLLED BACK ({problem}). Remove the entry with --rollback.", file=sys.stderr)
    else:
        print("ROLLED BACK the entry this run added", file=sys.stderr)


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
        # One lookup decides. An entry is only created after the backup.
        if (existing := entry(home)) is not None:
            print("OK   integration is already added; nothing changed")
            check(home, existing["entry_id"], fresh=False)
        else:
            if args.no_backup:
                print("NOTE backup skipped on request")
            else:
                backup(home, config)
            entry_id = add(home)
            checked = False
            try:
                check(home, entry_id, fresh=True)
                checked = True
            finally:
                # Also on an interrupt or an answer that cannot be read.
                if not checked:
                    remove(home, entry_id)
    except Stop as problem:
        print(f"STOP {problem}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("STOP interrupted", file=sys.stderr)
        return 130
    except (LookupError, TypeError, AttributeError) as problem:
        # An answer without the expected fields. No traceback: it helps nobody here.
        print(f"STOP Home Assistant gave an answer this command cannot read ({type(problem).__name__}).", file=sys.stderr)
        return 1
    print("DONE Open Settings → Devices & services → Agentic Home Discovery to choose device families.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
