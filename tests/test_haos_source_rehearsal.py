"""Check the rehearsal against the committed candidate and reject layout drift."""

import importlib.util
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/rehearse-haos-source.py"
SPEC = importlib.util.spec_from_file_location("rehearsal", SCRIPT)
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
            def fake_git(*args, **kwargs):
                return {
                    "cat-file": b"commit\n" if args[1] == "-t" else b"{}",
                    "ls-tree": b"\0".join(listing),
                }[args[0]]

            with self.subTest(message=message), patch.object(rehearsal, "git", fake_git):
                with self.assertRaisesRegex(ValueError, message):
                    rehearsal.collect("a" * 40)
