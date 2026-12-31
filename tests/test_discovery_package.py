"""Check the actual config-root archive without installing Core."""
import json
import os
import subprocess
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/package-discovery.sh"
SOURCE = "candidates/haos_discovery/custom_components/agentic_discovery"
PREFIX = "custom_components/agentic_discovery/"
FILES = (
    "__init__.py", "config_flow.py", "conversation.py", "intents.py", "diagnostics.py", "panel.py", "recipes.py", "explain.py", "health.py", "guide.js",
    "manifest.json", "translations/en.json", "translations/zh-Hant.json",
)


def git(*arguments, cwd=ROOT):
    return subprocess.check_output(["git", *arguments], cwd=cwd, text=True).strip()


class DiscoveryPackage(unittest.TestCase):
    def test_installable_archive(self):
        payload = subprocess.check_output([SCRIPT])
        with ZipFile(BytesIO(payload)) as archive:
            names = [item.filename for item in archive.infolist() if not item.is_dir()]
            self.assertCountEqual(names, [PREFIX + name for name in FILES])
            for name in names:
                self.assertEqual(archive.read(name), (ROOT / "candidates/haos_discovery" / name).read_bytes())
                # Byte for byte what the commit holds, not a converted copy.
                blob = subprocess.check_output(["git", "cat-file", "blob", f"HEAD:candidates/haos_discovery/{name}"], cwd=ROOT)
                self.assertEqual(archive.read(name), blob)
            manifest = json.loads(archive.read(PREFIX + "manifest.json"))
            self.assertEqual(manifest["domain"], "agentic_discovery")
            self.assertTrue(manifest["config_flow"])
            # The archive names the commit it was cut from.
            self.assertEqual(archive.comment.decode(), git("rev-parse", "HEAD"))
            self.assertTrue(all(item.compress_type == ZIP_STORED for item in archive.infolist()))

    def test_same_commit_gives_the_same_bytes(self):
        first = subprocess.check_output([SCRIPT], env={**os.environ, "TZ": "Asia/Taipei"})
        second = subprocess.check_output([SCRIPT, "HEAD"], env={**os.environ, "TZ": "America/New_York"})
        self.assertEqual(first, second)
        # A machine set up for Windows line endings must not change the files.
        windows = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.autocrlf", "GIT_CONFIG_VALUE_0": "true"}
        self.assertEqual(first, subprocess.check_output([SCRIPT], env={**os.environ, **windows}))
        # A low large-file threshold makes Git write other ZIP headers for the same files.
        small = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.bigFileThreshold", "GIT_CONFIG_VALUE_0": "8k"}
        self.assertEqual(first, subprocess.check_output([SCRIPT], env={**os.environ, **small}))

    def test_version_is_a_release_number_and_matches_a_release_tag(self):
        version = json.loads((ROOT / SOURCE / "manifest.json").read_text())["version"]
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        # CI runs this on the tag before anything is published.
        tag = os.environ.get("GITHUB_REF_NAME", "") if os.environ.get("GITHUB_REF_TYPE") == "tag" else ""
        # Every v tag is a release tag: v0.12 or v0.12.0-rc1 must fail, not slip through.
        if tag.startswith("v"):
            self.assertEqual("v" + version, tag)
        self.assertIn(f"## {version} ", (ROOT / "CHANGELOG.md").read_text())

    def test_uncommitted_edits_are_refused(self):
        # Work on a throwaway clone so the real tree is never touched.
        with tempfile.TemporaryDirectory() as directory:
            clone = Path(directory) / "clone"
            subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", str(ROOT), str(clone)], check=True)
            subprocess.run(["git", "checkout", "--quiet", "--detach", git("rev-parse", "HEAD")], cwd=clone, check=True)
            script = clone / "scripts/package-discovery.sh"
            script.write_bytes(SCRIPT.read_bytes())
            clean = subprocess.run([script], cwd=clone, capture_output=True, check=False)
            self.assertEqual(clean.returncode, 0, clean.stderr)
            target = clone / SOURCE / "manifest.json"
            target.write_text(target.read_text() + "\n")
            for staged in (False, True):
                if staged:
                    subprocess.run(["git", "add", "--", SOURCE], cwd=clone, check=True)
                dirty = subprocess.run([script], cwd=clone, capture_output=True, check=False)
                self.assertEqual(dirty.returncode, 2)
                self.assertEqual(dirty.stdout, b"")
            # A named commit is packaged as committed, whatever the tree holds.
            named = subprocess.run([script, "HEAD"], cwd=clone, capture_output=True, check=False)
            self.assertEqual(named.returncode, 0, named.stderr)
            self.assertEqual(named.stdout, clean.stdout)
            # An empty argument is a mistake, not another way to say HEAD.
            for arguments in ([""], ["HEAD", "HEAD"]):
                wrong = subprocess.run([script, *arguments], cwd=clone, capture_output=True, check=False)
                self.assertEqual(wrong.returncode, 2, arguments)
                self.assertEqual(wrong.stdout, b"")

    def test_a_new_file_is_refused_even_when_git_hides_untracked_files(self):
        with tempfile.TemporaryDirectory() as directory:
            clone = Path(directory) / "clone"
            subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", str(ROOT), str(clone)], check=True)
            subprocess.run(["git", "checkout", "--quiet", "--detach", git("rev-parse", "HEAD")], cwd=clone, check=True)
            script = clone / "scripts/package-discovery.sh"
            script.write_bytes(SCRIPT.read_bytes())
            subprocess.run(["git", "config", "status.showUntrackedFiles", "no"], cwd=clone, check=True)
            (clone / SOURCE / "extra.py").write_text("")
            dirty = subprocess.run([script], cwd=clone, capture_output=True, check=False)
            self.assertEqual(dirty.returncode, 2)
            self.assertEqual(dirty.stdout, b"")
