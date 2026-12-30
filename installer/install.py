"""One-shot HAOS installer. No API tokens, no autostart, no Core restart."""
import hashlib
import io
import json
import tempfile
import urllib.request
import zipfile
from pathlib import Path

DOMAIN = "agentic_discovery"
PREFIX = f"custom_components/{DOMAIN}/"
LIMIT = 2_000_000
RELEASE = "https://github.com/TED-H-com/agentic-smart-home/releases/download"
PIN = json.loads(Path(__file__).with_name("payload.json").read_bytes())


def fetch() -> bytes:
    url = f"{RELEASE}/v{PIN['version']}/agentic-discovery.zip"
    with urllib.request.urlopen(url, timeout=30) as source:
        return source.read(LIMIT + 1)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unpack(data: bytes, files: dict[str, str]) -> dict[str, bytes]:
    """Only in-image paths may be created. The release uses git archive -0."""
    if len(data) > LIMIT:
        raise ValueError("Oversized package")
    result = {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for item in archive.infolist():
            if item.is_dir():
                continue
            name = item.filename.removeprefix(PREFIX)
            if (not item.filename.startswith(PREFIX) or name not in files or name in result
                    or item.compress_type != zipfile.ZIP_STORED or item.file_size > LIMIT):
                raise ValueError("Unexpected package member")
            content = archive.read(item)
            if digest(content) != files[name]:
                raise ValueError("Content differs from release pin")
            result[name] = content
    if files.keys() != result.keys():
        raise ValueError("Incomplete package")
    return result


def inspect(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    result = {}
    for child in path.rglob("*"):
        if child.is_symlink():
            raise ValueError("Linked file")
        if child.is_dir() or "__pycache__" in child.parts:
            continue
        if not child.is_file() or child.stat().st_size > LIMIT:
            raise ValueError("Unexpected local file")
        result[child.relative_to(path).as_posix()] = digest(child.read_bytes())
    if json.loads((path / "manifest.json").read_bytes()).get("domain") != DOMAIN:
        raise ValueError("Different integration")
    return result


def run(root: Path, action: str) -> str:
    live = root / PREFIX
    vault = root / ".agentic-restore"
    previous, record = vault / "previous", vault / "record.json"
    if not root.is_dir() or any(p.is_symlink() for p in (root, live.parent, live, vault, previous, record)):
        raise ValueError("Check the HA configuration mount")
    current = inspect(live)
    if action == "check":
        if current == PIN["files"]:
            return "Current / 已是指定版本"
        return "Update available / 可更新" if current else "Ready to install / 可安裝"
    if action == "restore":
        saved = json.loads(record.read_bytes())
        if (current and current != saved["installed"]) or inspect(previous) != saved["prior"]:
            raise ValueError("Directory changed since install")
        if current:
            live.rename(vault / "removed")
        try:
            if saved["prior"]:
                previous.rename(live)
        except OSError:
            if current:
                (vault / "removed").rename(live)
            raise
        record.unlink()
        return "Restored. Restart HA / 已還原，請重啟 HA"
    if action != "install":
        raise ValueError("Unknown action")
    if current == PIN["files"]:
        return "Already installed / 已安裝"
    if record.exists() and current != json.loads(record.read_bytes())["installed"]:
        raise ValueError("Review changes or restore before updating")
    payload = unpack(fetch(), PIN["files"])
    live.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix=".agentic-stage-") as temp:
        stage = Path(temp) / DOMAIN
        for name, data in payload.items():
            destination = stage / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        stage.chmod(0o755)
        if inspect(stage) != PIN["files"] or current != inspect(live):
            raise ValueError("Files changed during install")
        if vault.exists():
            if not vault.is_dir() or not (record.exists() or (vault / "removed").is_dir()):
                raise ValueError("Unexpected backup directory")
            vault.rename(Path(tempfile.mkdtemp(dir=root, prefix=".agentic-history-")) / "backup")
        vault.mkdir(mode=0o700)
        record.write_text(json.dumps({"prior": current, "installed": PIN["files"]}))
        if current:
            live.rename(previous)
        try:
            stage.rename(live)
        except OSError:
            if current:
                previous.rename(live)
            record.unlink()
            vault.rmdir()
            raise
    return "Installed. Restart HA, then add Agentic Home Discovery / 已安裝，請重啟 HA 再新增整合"


if __name__ == "__main__":
    try:
        print(run(Path("/homeassistant"), json.loads(Path("/data/options.json").read_bytes())["action"]))
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        raise SystemExit(f"{type(exc).__name__}: Check mount, release, changes or backup / 請檢查掛載、版本、異動與備份") from None
