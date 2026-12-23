#!/usr/bin/env python3
"""Preview / 試演模式: build an offline layout rehearsal, not an installable release asset.

The released integration is packaged by scripts/package-discovery.sh. This tool
only rehearses the source layout of the read-only candidate. It never uploads,
tags or changes an installed package.
"""

import argparse
import hashlib
import json
import re
import stat
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
BASE = "candidates/haos_integration/"
DOMAIN = "agentic_smart_home"
COMPONENT = f"custom_components/{DOMAIN}/"
DRAFT = "source-rehearsal/"
RUNTIME = {
    COMPONENT + name
    for name in (
        "__init__.py",
        "config_flow.py",
        "manifest.json",
        "translations/en.json",
        "translations/zh-Hant.json",
    )
}
PROJECTION = {name: name for name in RUNTIME}
PROJECTION.update({DRAFT + name: name for name in ("README.md", "hacs.json")})


def git(*args, repo=ROOT, stdin=None):
    return subprocess.check_output(["git", "-C", str(repo), *args], input=stdin)


def collect(commit, repo=ROOT):
    """Read regular blobs from one immutable Git tree, never the worktree."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Pass the full commit SHA, not a branch or tag")
    if git("cat-file", "-t", commit, repo=repo).strip() != b"commit":
        raise ValueError("Input must be a commit")
    objects = {}
    tracked = git("ls-tree", "-rz", commit, "--", BASE + COMPONENT, BASE + DRAFT, repo=repo)
    for record in tracked.split(b"\0"):
        if not record:
            continue
        metadata, path = record.split(b"\t", 1)
        mode, kind, oid = metadata.split()
        source = path.decode("utf-8").removeprefix(BASE)
        if source not in PROJECTION or (mode, kind) != (b"100644", b"blob"):
            raise ValueError(f"Unexpected path or file mode: {source}")
        objects[PROJECTION[source]] = oid
    if set(objects) != set(PROJECTION.values()):
        raise ValueError(f"Missing paths: {sorted(set(PROJECTION.values()) - objects.keys())}")

    # Git frames binary payloads by byte count, not by line or delimiter.
    request = b"".join(oid + b"\n" for oid in objects.values())
    stream = BytesIO(git("cat-file", "--batch", repo=repo, stdin=request))
    files = {}
    for name, expected in objects.items():
        actual, kind, size = stream.readline().split()
        if actual != expected or kind != b"blob" or not size.isdigit():
            raise ValueError(f"Unexpected Git object: {name}")
        files[name] = stream.read(int(size))
        if len(files[name]) != int(size) or stream.read(1) != b"\n":
            raise ValueError(f"Truncated Git object: {name}")
    if stream.read(1):
        raise ValueError("Unexpected extra Git objects")
    manifest = json.loads(files[COMPONENT + "manifest.json"])
    if manifest.get("domain") != DOMAIN or not manifest.get("version") or not manifest.get("name"):
        raise ValueError("Expected the versioned candidate manifest")
    if json.loads(files["hacs.json"]) != {"name": manifest["name"]}:
        raise ValueError("Rehearsal must use the source layout, with no ZIP asset or version-floor claim")
    readme = files["README.md"].decode("utf-8")
    # This first draft intentionally uses no links, badges, HTML or exclude markers.
    if any(c in readme for c in "[]<>") or re.search(r"https?://", readme, re.IGNORECASE):
        raise ValueError("Keep the rehearsal README link- and marker-free")
    return files


def write_archive(output, files):
    with ZipFile(output, "x") as archive:
        for name, data in sorted(files.items()):
            entry = ZipInfo(f"source-rehearsal/{name}")
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(entry, data)
    with ZipFile(output) as archive:
        if archive.namelist() != [f"source-rehearsal/{name}" for name in sorted(files)]:
            raise ValueError("Archive contents do not match the source projection")
        for name, data in files.items():
            if archive.read(f"source-rehearsal/{name}") != data:
                raise ValueError(f"Archive changed the bytes of {name}")


def verify_source_zip(source, files):
    """Compare a Git source ZIP's inventory and payload, not its container bytes."""
    directories = {
        str(parent) + "/"
        for name in files
        for parent in Path(name).parents
        if parent != Path(".")
    } | {""}
    seen = set()
    payload = set()
    with ZipFile(source) as archive:
        root = None
        for entry in archive.infolist():
            name = entry.orig_filename
            prefix, separator, relative = name.partition("/")
            if not separator or prefix in ("", ".", "..") or "\\" in name or "\0" in name:
                raise ValueError(f"Invalid archive path: {name!r}")
            if root is None:
                root = prefix
            if prefix != root or relative in seen:
                raise ValueError(f"Multiple roots or duplicate path: {name}")
            seen.add(relative)
            kind = stat.S_IFMT(entry.external_attr >> 16)
            # Git uses DOS attributes for ordinary non-executable entries.
            dos = entry.create_system == 0
            unix = entry.create_system == 3
            if entry.is_dir():
                valid = (dos and entry.external_attr == 0x10) or (unix and kind == stat.S_IFDIR)
                if relative not in directories or not valid:
                    raise ValueError(f"Unexpected directory: {name}")
                continue
            valid = (dos and entry.external_attr == 0) or (unix and kind == stat.S_IFREG)
            if relative not in files or not valid:
                raise ValueError(f"Unexpected path or file mode: {name}")
            expected = files[relative]
            if entry.file_size != len(expected) or (
                hashlib.sha256(archive.read(entry)).digest()
                != hashlib.sha256(expected).digest()
            ):
                raise ValueError(f"Archive changed the bytes of {relative}")
            payload.add(relative)
    if payload != files.keys():
        raise ValueError(f"Missing paths: {sorted(files.keys() - payload)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("commit", help="Full SHA of a commit containing the candidate and draft metadata")
    parser.add_argument("archive", type=Path, help="ZIP path to create or verify")
    parser.add_argument(
        "--verify-source-zip", action="store_true",
        help="Verify a Git-generated source ZIP against this rehearsal projection",
    )
    args = parser.parse_args()
    print("Preview / 試演模式: rehearsal output only. Do not install or publish this archive.", file=sys.stderr)
    files = collect(args.commit)
    if args.verify_source_zip:
        verify_source_zip(args.archive, files)
    else:
        write_archive(args.archive, files)
    for name, data in sorted(files.items()):
        print(f"{hashlib.sha256(data).hexdigest()}  {name}")
    if not args.verify_source_zip:
        print(f"{hashlib.sha256(args.archive.read_bytes()).hexdigest()}  (archive)")


if __name__ == "__main__":
    main()
