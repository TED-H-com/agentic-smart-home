"""Check the rehearsal against the committed candidate and reject layout drift."""

import importlib.util
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/rehearse-haos-source.py"
SPEC = importlib.util.spec_from_file_location("rehearsal", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise ImportError("Missing test target")
rehearsal = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rehearsal)


class SourceRehearsal(unittest.TestCase):
    def test_committed_projection_reproduces_exact_bytes(self):
        git = rehearsal.git
        commit = git("rev-parse", "HEAD").decode().strip()
        files = rehearsal.collect(commit)
        self.assertEqual(set(files), rehearsal.RUNTIME | {"README.md", "hacs.json"})
        for path in rehearsal.RUNTIME:
            self.assertEqual(files[path], git("show", f"{commit}:{rehearsal.BASE}{path}"))
        with tempfile.TemporaryDirectory() as folder:
            first, second = (Path(folder, name) for name in ("one.zip", "two.zip"))
            rehearsal.write_archive(first, files)
            rehearsal.write_archive(second, dict(reversed(list(files.items()))))
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with ZipFile(first) as package:
                self.assertEqual(len(package.namelist()), 7)
                self.assertIsNone(package.testzip())
            with self.assertRaises(FileExistsError):
                rehearsal.write_archive(first, files)

    def test_branch_is_not_an_input(self):
        with self.assertRaisesRegex(ValueError, "full commit SHA"):
            rehearsal.collect("HEAD")

    def test_rejects_non_regular_extra_and_missing_entries(self):
        from unittest.mock import patch

        entries = [
            f"100644 blob fake\t{rehearsal.BASE}{name}".encode()
            for name in sorted(rehearsal.PROJECTION)
        ]
        for listing, message in (
            ([entries[0].replace(b"100644", b"120000", 1), *entries[1:]], "file mode"),
            ([*entries, f"100644 blob fake\t{rehearsal.BASE}{rehearsal.COMPONENT}extra.py".encode()], "Unexpected"),
            (entries[:-1], "Missing paths"),
        ):
            def fake_git(*args, listing=listing, **kwargs):
                return {
                    "cat-file": b"commit\n" if args[1] == "-t" else b"{}",
                    "ls-tree": b"\0".join(listing),
                }[args[0]]

            with self.subTest(message=message), patch.object(rehearsal, "git", fake_git), self.assertRaisesRegex(ValueError, message):
                rehearsal.collect("a" * 40)

    def test_tagged_git_export_checks_inventory_and_file_hashes(self):
        git = rehearsal.git
        source = git("rev-parse", "HEAD").decode().strip()
        files = rehearsal.collect(source)
        translation = rehearsal.COMPONENT + "translations/zh-Hant.json"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            projection = root / "projection"
            git("init", "-q", str(projection), repo=root)

            def archive(label, attributes=None):
                if attributes:
                    (projection / ".gitattributes").write_text(attributes)
                git("add", ".", repo=projection)
                git(
                    "-c", "user.name=Archive Test", "-c", "user.email=test@example.invalid",
                    "-c", "commit.gpgsign=false", "commit", "-qm", label, repo=projection,
                )
                git("tag", label, repo=projection)
                commit = git("rev-parse", f"refs/tags/{label}^{{commit}}", repo=projection)
                self.assertEqual(commit, git("rev-parse", "HEAD", repo=projection))
                path = root / f"{label}.zip"
                path.write_bytes(
                    git("archive", "--format=zip", "--prefix=projection-" + label + "/",
                        f"refs/tags/{label}", repo=projection)
                )
                return path

            for name, contents in files.items():
                path = projection / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(contents)
            rehearsal.verify_source_zip(archive("intact"), files)
            missing = archive(
                "ignored-translation",
                f".gitattributes export-ignore\n{translation} export-ignore\n",
            )
            with self.assertRaisesRegex(ValueError, "Missing paths:.*zh-Hant"):
                rehearsal.verify_source_zip(missing, files)

            # Git's export-subst can alter payload without removing its name.
            marker = b"$Format:%H$"
            draft = {**files, "README.md": files["README.md"] + marker}
            (projection / "README.md").write_bytes(draft["README.md"])
            changed = archive(
                "substituted-readme",
                ".gitattributes export-ignore\nREADME.md export-subst\n",
            )
            with self.assertRaisesRegex(ValueError, "changed the bytes of README.md"):
                rehearsal.verify_source_zip(changed, draft)

    def test_batch_rejects_wrong_identity_and_truncation(self):
        from unittest.mock import patch

        git = rehearsal.git
        commit = git("rev-parse", "HEAD").decode().strip()
        for corruption in ("wrong-id", "short", "extra"):
            def corrupt(*args, corruption=corruption, **kwargs):
                data = git(*args, **kwargs)
                if args != ("cat-file", "--batch"):
                    return data
                if corruption == "wrong-id":
                    return b"wrong" + data
                if corruption == "short":
                    return data[:-2]
                return data + b"extra"

            with self.subTest(corruption=corruption), patch.object(rehearsal, "git", corrupt), self.assertRaises(ValueError):
                rehearsal.collect(commit)
