"""Check the actual config-root archive without installing Core."""
import json
import subprocess
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "custom_components/agentic_discovery/"


class DiscoveryPackage(unittest.TestCase):
    def test_installable_archive(self):
        payload = subprocess.check_output([ROOT / "scripts/package-discovery.sh"])
        with ZipFile(BytesIO(payload)) as archive:
            names = [item.filename for item in archive.infolist() if not item.is_dir()]
            self.assertCountEqual(names, [
                PREFIX + name for name in (
                    "__init__.py", "config_flow.py", "conversation.py", "intents.py", "diagnostics.py",
                    "manifest.json", "translations/en.json", "translations/zh-Hant.json",
                )
            ])
            for name in names:
                self.assertEqual(archive.read(name), (ROOT / "candidates/haos_discovery" / name).read_bytes())
            manifest = json.loads(archive.read(PREFIX + "manifest.json"))
            self.assertEqual(manifest["domain"], "agentic_discovery")
            self.assertTrue(manifest["config_flow"])
