"""Stage ONLY the checked-in synthetic files in this run's stock QEMU guest."""

import base64
import io
import json
import os
from pathlib import Path
import re
import socket
import sys
import tarfile
import time

ROOT = Path("prototypes/haos_core_fixture/custom_components/agentic_read_fixture")
DOMAIN = "agentic_read_fixture"
FILES = ("__init__.py", "config_flow.py", "manifest.json", "translations/en.json",
         "translations/zh-Hant.json")
SEED = '''

async def async_setup(hass, config):
    if DOMAIN in config:
        for name, label, value in (
            ("fixture_temperature", "Hallway test thermometer", "23"),
            ("fixture_canary", "Spare test sensor", "99"),
            ("fixture_replacement", "Office test thermometer", "67.25"),
        ):
            entry = er.async_get(hass).async_get_or_create(
                "sensor", PLATFORM, name, suggested_object_id=name, original_name=label
            )
            hass.states.async_set(entry.entity_id, value, {
                "friendly_name": label, "device_class": "temperature",
                "unit_of_measurement": "°F" if name == "fixture_replacement" else "°C"
            })
    return True
'''


def payload(revision):
    target = io.BytesIO()
    with tarfile.open(fileobj=target, mode="w:gz") as archive:
        for file in FILES:
            data = (ROOT / file).read_bytes()
            if file == "__init__.py":
                data = data.replace(b'_BOOT, event, flush=True',
                                    f'_BOOT, "{revision}", event, flush=True'.encode())
                data += SEED.encode()
            if file == "manifest.json":
                manifest = json.loads(data)
                manifest["version"] = revision
                data = json.dumps(manifest).encode()
            item = tarfile.TarInfo(f"{DOMAIN}/{file}")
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
    if (os.getenv("GITHUB_ACTIONS"), os.getenv("GITHUB_REPOSITORY"), os.getenv("GITHUB_REF")) != (
        "true", "TED-H-com/agentic-smart-home", "refs/heads/ci-haos-native-lifecycle"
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

        if sys.argv[1:] == ["--counts"]:
            command = r"docker logs homeassistant 2>&1 | grep '^AGENTIC_FIXTURE_METRIC ' | tail -n 30; printf '\n%s\n' CONSENT_COUNTS_DONE"
            console.sendall((command + "\n").encode())
            output = read_until(console, rb"\r?\nCONSENT_COUNTS_DONE\r?\n").string
            points = re.findall(
                rb"(?m)^AGENTIC_FIXTURE_METRIC ([a-f0-9]{32}) (0\.0\.(?:1|10)) (boot|loaded|selected|canary|replacement)\r?$",
                output,
            )
            boots = [(key, revision) for key, revision, event in points if event == b"boot"]
            if not boots:
                raise RuntimeError("no fixture startup marker")
            current, revision = boots[-1]
            counts = [event for key, version, event in points if (key, version) == (current, revision)]
            print(current.decode(), revision.decode(), counts.count(b"loaded"), counts.count(b"selected"), counts.count(b"canary"), counts.count(b"replacement"))
            return
        args = sys.argv[1:]
        domain_path = "/config/custom_components/agentic_read_fixture"

        def restart():
            checked(
                "(for attempt in 1 2 3 4 5; do "
                "ha core restart --no-progress && exit 0; sleep 8; done; exit 1)",
                160,
            )

        if args == ["--restart"]:
            restart()
            return
        if args == ["--disk"]:
            command = (
                "docker exec homeassistant python3 -c "
                f"""'import json; print("CONSENT_DISK", json.load(open("{domain_path}/manifest.json"))["version"])'"""
            )
            console.sendall((command + "\n").encode())
            print(read_until(console, rb"\r?\nCONSENT_DISK (0\.0\.(?:1|10))\r?\n")[1].decode())
            return
        if args == ["--absent"]:
            checked(f"docker exec homeassistant test ! -e {domain_path}")
            checked("docker exec homeassistant sh -c "
                    "'! grep -Fxq \"agentic_read_fixture: {}\" /config/configuration.yaml'")
            return
        if args == ["--remove"]:
            checked(f"docker exec homeassistant test -f {domain_path}/manifest.json")
            checked(f"docker exec homeassistant rm -r {domain_path}")
            checked("docker exec homeassistant sed -i '/^agentic_read_fixture: {}$/d' /config/configuration.yaml")
            return
        if args not in ([], ["--v2"], ["--reinstall"]):
            raise RuntimeError("unknown fixture operation")

        checked("docker exec homeassistant python3 -c 'from homeassistant.const import __version__; assert __version__ == \"2026.12.2\"'")
        if args == ["--v2"]:
            checked(f"docker exec homeassistant test -f {domain_path}/manifest.json")
        else:
            checked(f"docker exec homeassistant test ! -e {domain_path}")
            checked("docker exec homeassistant sh -c "
                    "'! grep -Fxq \"agentic_read_fixture: {}\" /config/configuration.yaml'")
        encoded = payload("0.0.1" if not args else "0.0.10")
        checked("umask 077; : > /tmp/agentic-consent-fixture.b64")
        for i in range(0, len(encoded), 400):
            checked(f"printf '%s' '{encoded[i:i+400]}' >> /tmp/agentic-consent-fixture.b64")
        checked("docker exec homeassistant mkdir -p /config/custom_components && "
                "base64 -d /tmp/agentic-consent-fixture.b64 | "
                "docker exec -i homeassistant tar -xzf - -C /config/custom_components")
        checked("rm -f /tmp/agentic-consent-fixture.b64")
        if args != ["--v2"]:
            checked("docker exec homeassistant sh -c "
                    "'printf \"\nagentic_read_fixture: {}\n\" >> /config/configuration.yaml'")
            restart()
    print("Staged only synthetic sensors and consent code in the pinned disposable Core guest.")


if __name__ == "__main__":
    main()
