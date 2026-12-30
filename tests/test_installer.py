import io
import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from agentic_installer import install as app


class Installer(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.live = self.root / app.PREFIX
        self.package = subprocess.check_output(["scripts/package-discovery.sh", "HEAD"])
        fetch = patch.object(app, "fetch", return_value=self.package)
        self.fetch = fetch.start()
        self.addCleanup(fetch.stop)

    def test_check_install_noop_and_undo(self):
        self.assertIn("Ready", app.run(self.root, "check"))
        self.assertEqual(list(self.root.iterdir()), [])
        self.fetch.assert_not_called()
        app.run(self.root, "install")
        self.assertEqual(app.inspect(self.live), app.PIN["files"])
        self.assertEqual(json.loads((self.live / "manifest.json").read_bytes())["version"], app.PIN["version"])
        app.run(self.root, "install")
        self.fetch.assert_called_once()
        app.run(self.root, "restore")
        self.assertFalse(self.live.exists())
        app.run(self.root, "install")
        self.assertTrue(self.live.is_dir())

    def test_upgrade_preserves_local_edit_and_previous(self):
        self.live.mkdir(parents=True)
        self.live.parent.chmod(0o755)
        manifest = self.live / "manifest.json"
        old = json.dumps({"domain": app.DOMAIN, "version": "0.12.0"})
        manifest.write_text(old)
        app.run(self.root, "install")
        installed = manifest.read_bytes()
        manifest.write_text(old)
        for action in ("restore", "install"):
            with self.assertRaises(ValueError):
                app.run(self.root, action)
        manifest.write_bytes(installed)
        app.run(self.root, "restore")
        self.assertEqual(manifest.read_text(), old)

    def test_interrupted_update_and_newer_version(self):
        self.live.mkdir(parents=True)
        self.live.parent.chmod(0o755)
        manifest = self.live / "manifest.json"
        manifest.write_text(json.dumps({"domain": app.DOMAIN, "version": "1000.0.0"}))
        with self.assertRaises(ValueError):
            app.run(self.root, "install")
        self.fetch.assert_not_called()
        older = json.dumps({"domain": app.DOMAIN, "version": "0.1.0"})
        manifest.write_text(older)
        app.run(self.root, "install")
        self.live.rename(self.root / "interrupted")
        self.assertIn("Interrupted", app.run(self.root, "check"))
        app.run(self.root, "restore")
        self.assertEqual(manifest.read_text(), older)

    def test_refuse_existing_shared_parent_without_modifying_it(self):
        self.live.parent.mkdir()
        self.live.parent.chmod(0o775)
        with self.assertRaises(SystemExit):
            app.run(self.root, "install")
        self.assertEqual(self.live.parent.stat().st_mode & 0o777, 0o775)
        self.assertFalse(self.live.exists())

    def test_failed_swap_keeps_old_version(self):
        self.live.mkdir(parents=True)
        self.live.parent.chmod(0o755)
        manifest = self.live / "manifest.json"
        old = json.dumps({"domain": app.DOMAIN})
        manifest.write_text(old)
        original = Path.rename

        def rename(source, dest):
            if source.name == app.DOMAIN and source != self.live:
                raise OSError("full")
            return original(source, dest)

        with patch.object(Path, "rename", rename), self.assertRaises(OSError):
            app.run(self.root, "install")
        self.assertEqual(manifest.read_text(), old)

    def test_bad_download_and_unexpected_content_leave_config_untouched(self):
        for name in ("", "../x", "manifest.json"):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as z:
                if name:
                    z.writestr(app.PREFIX + name, b"wrong")
            self.fetch.return_value = buffer.getvalue()
            with self.assertRaises(ValueError):
                app.run(self.root, "install")
            self.assertEqual(list(self.root.iterdir()), [])
        self.live.parent.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            app.run(self.root, "install")
