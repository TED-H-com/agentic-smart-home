"""Stage only the exact checked-in candidate and fixed lab source packages."""

import base64
import hashlib
import io
import json
import os
import re
import socket
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path("candidates/haos_integration")
DOMAIN = "agentic_smart_home"
LAB = "agentic_candidate_lab"
FILES = ("__init__.py", "config_flow.py", "manifest.json", "translations/en.json",
         "translations/zh-Hant.json")

SEED_FILES = ("__init__.py", "config_flow.py", "manifest.json", "translations/en.json")


def source_files(include_lab):
    yield DOMAIN, ROOT / "custom_components" / DOMAIN, FILES
    if include_lab:
        yield LAB, ROOT / "acceptance" / "seed_components" / LAB, SEED_FILES


def candidate_data(folder, file, update):
    """Produce synthetic B only in the dedicated stock restart fixture."""
    data = (folder / file).read_bytes()
    if not update:
        return data
    if file == "manifest.json":
        manifest = json.loads(data)
        major, minor, patch = map(int, manifest["version"].split("."))
        manifest["version"] = f"{major}.{minor}.{patch + 1}"
        return (json.dumps(manifest, indent=2) + "\n").encode()
    if file == "config_flow.py":
        old = b'"sample": _dialog_text(value.display())'
        if data.count(old) != 1:
            raise RuntimeError("synthetic version marker no longer matches the fixture")
        return data.replace(old, old + b' + " fixture B"')
    return data


def payload(include_lab, update=False):
    target = io.BytesIO()
    with tarfile.open(fileobj=target, mode="w:gz") as archive:
        for domain, folder, files in source_files(include_lab):
            items = list(folder.rglob("*"))
            if any(item.is_symlink() for item in items) or (
                {str(item.relative_to(folder)) for item in items if item.is_file()} != set(files)
            ):
                raise RuntimeError("unexpected package files")
            for file in files:
                data = candidate_data(folder, file, update) if domain == DOMAIN else (folder / file).read_bytes()
                item = tarfile.TarInfo(f"{domain}/{file}")
                item.mode = 0o644
                item.size = len(data)
                archive.addfile(item, io.BytesIO(data))
    return base64.b64encode(target.getvalue()).decode("ascii")


def read_until(sock, pattern, limit=18):
    end = time.monotonic() + limit
    data = b""
    while time.monotonic() < end:
        try:
            block = sock.recv(4096)
        except TimeoutError:
            continue
        if not block:
            raise RuntimeError("guest console closed")
        data = (data + block)[-16384:]
        if match := re.search(pattern, data):
            return match
    raise RuntimeError("expected disposable-console checkpoint not reached")


def main():
    branch = os.getenv("GITHUB_REF")
    update_branches = ("refs/heads/candidate/haos-stock-version-restart", "refs/heads/candidate/haos-stock-keyboard")
    if (os.getenv("GITHUB_ACTIONS"), os.getenv("GITHUB_REPOSITORY")) != (
        "true", "TED-H-com/agentic-smart-home"
    ) or branch not in (
        "refs/heads/candidate/haos-native-temperature",
        "refs/heads/candidate/haos-native-delete-confirmation",
        *update_branches,
    ):
        raise SystemExit("Refusing to run outside this disposable GitHub Actions branch")
    target = Path(os.environ["RUNNER_TEMP"])
    pid = int((target / "haos-qemu.pid").read_text())
    os.kill(pid, 0)
    if (target / "haos-serial.sock").is_symlink() or not (target / "haos-serial.sock").is_socket():
        raise RuntimeError("not an owned QEMU serial socket")
    with socket.socket(socket.AF_UNIX) as console:
        console.settimeout(0.4)
        console.connect(str(target / "haos-serial.sock"))
        console.sendall(b"\n")
        prompt = read_until(console, rb"(?P<login>login:)|(?P<ha>ha\s*>)|(?P<root>#\s*$)")
        if prompt["login"]:
            console.sendall(b"root\n")
            prompt = read_until(console, rb"(?P<ha>ha\s*>)|(?P<root>#\s*$)")
        if prompt["ha"]:
            console.sendall(b"login\n")
            read_until(console, rb"#\s*$")

        def checked(command, limit=18):
            console.sendall((command + r"""; printf '\n%s:%s\n' CONSENT_FIXTURE_RC "$?" """ + "\n").encode())
            result = read_until(console, rb"\r?\nCONSENT_FIXTURE_RC:([0-9]+)\r?\n", limit)
            if result[1] != b"0":
                raise RuntimeError("fixture command failed in the disposable guest")

        def verify_bytes(update=False):
            folder = ROOT / "custom_components" / DOMAIN
            for file in FILES:
                expected = hashlib.sha256(candidate_data(folder, file, update)).hexdigest()
                guest_path = f"/config/custom_components/{DOMAIN}/{file}"
                # The guest hashes the extracted file against the exact fixture input.
                checked(f'docker exec homeassistant sh -c \'test "$(sha256sum {guest_path} | cut -d" " -f1)" = "{expected}"\'')
                print(f"Candidate SHA-256 {file} {expected}", flush=True)

        def restart():
            checked(
                "(for attempt in 1 2 3 4 5; do "
                "ha core restart --no-progress && exit 0; sleep 8; done; exit 1)",
                160,
            )

        def transfer(include_lab, update=False):
            encoded = payload(include_lab, update)
            checked("umask 077; : > /tmp/agentic-consent-fixture.b64")
            for i in range(0, len(encoded), 400):
                checked(f"printf '%s' '{encoded[i:i+400]}' >> /tmp/agentic-consent-fixture.b64")
            checked("docker exec homeassistant mkdir -p /config/custom_components && "
                    "base64 -d /tmp/agentic-consent-fixture.b64 | "
                    "docker exec -i homeassistant tar -xzf - -C /config/custom_components")
            checked("rm -f /tmp/agentic-consent-fixture.b64")

        candidate_dir = f"/config/custom_components/{DOMAIN}"
        args = sys.argv[1:]
        if args == ["--stage-version-b"]:
            if branch not in update_branches:
                raise RuntimeError("synthetic version requires the dedicated branch")
            verify_bytes()
            transfer(include_lab=False, update=True)
            verify_bytes(update=True)
            return
        if args == ["--verify"]:
            verify_bytes()
            return
        if args == ["--core-process"]:
            cmd = (
                "printf 'CORE_PROCESS '; "
                "docker inspect --format '{{.State.Pid}} {{.State.StartedAt}}' homeassistant"
            )
            console.sendall((cmd + "\n").encode())
            match = read_until(console, rb"\r?\nCORE_PROCESS ([1-9][0-9]+ [0-9TZ:.+-]+)\r?\n")
            print(match[1].decode())
            return
        if args == ["--restart"]:
            restart()
            return
        if args == ["--remove"]:
            verify_bytes()
            # Exact confined path in the disposable guest. Keep the lab integration intact.
            checked(f"docker exec homeassistant rm -r {candidate_dir}")
            checked(f"docker exec homeassistant test ! -e {candidate_dir}")
            return
        if args == ["--absent"]:
            checked(f"docker exec homeassistant test ! -e {candidate_dir}")
            checked(f"docker exec homeassistant test -f /config/custom_components/{LAB}/manifest.json")
            return
        if args not in ([], ["--reinstall"]):
            raise RuntimeError("unknown candidate acceptance operation")

        target_core = os.environ.get("HAOS_EXPECTED_CORE", "")
        target_frontend = os.environ.get("HAOS_EXPECTED_FRONTEND", "")
        if not (re.fullmatch(r"\d{4}\.\d+\.\d+", target_core) and
                re.fullmatch(r"\d{8}\.\d+", target_frontend)):
            raise SystemExit("FAIL [guest versions]: missing or invalid fixture pins")
        phase = "reinstall" if args else "initial staging"
        started = time.monotonic()
        # Emit only the two numeric versions, not the guest console or metadata.
        command = (
            "docker exec homeassistant python3 -c '"
            "from homeassistant.const import __version__; "
            "from importlib.metadata import version; "
            'print("FIXTURE_VERSIONS", __version__, version("home-assistant-frontend"))'
            "'"
        )
        console.sendall((command + "\n").encode())
        try:
            observed = read_until(console, rb"\r?\nFIXTURE_VERSIONS (\d{4}\.\d+\.\d+) (\d{8}\.\d+)\r?\n")
        except RuntimeError:
            raise SystemExit(
                f"FAIL [{phase} version receipt]: guest_version_unavailable; "
                f"elapsed={time.monotonic() - started:.1f}s"
            ) from None
        core, frontend = (group.decode("ascii") for group in observed.groups())
        print(
            f"Guest versions [{phase}]: Core {core} (expected {target_core}); "
            f"frontend {frontend} (expected {target_frontend}); "
            f"elapsed={time.monotonic() - started:.1f}s",
            flush=True,
        )
        if (core, frontend) != (target_core, target_frontend):
            raise SystemExit(f"FAIL [{phase} version receipt]: guest_version_mismatch")
        checked(f"docker exec homeassistant test ! -e {candidate_dir}")
        if not args:
            checked(f"docker exec homeassistant test ! -e /config/custom_components/{LAB}")
        else:
            checked(f"docker exec homeassistant test -f /config/custom_components/{LAB}/manifest.json")
        transfer(include_lab=not args)
        verify_bytes()
        if not args:
            restart()
    print("Staged unmodified source bytes in the disposable guest.")


if __name__ == "__main__":
    main()
