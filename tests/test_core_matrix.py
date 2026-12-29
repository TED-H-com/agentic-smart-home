"""Fail the release gate if any writable Core lacks matching acceptance jobs."""
import ast
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "candidates/haos_discovery"
CI = ROOT / ".github/workflows"


def versions(path: Path, name: str) -> tuple[str, ...]:
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{path}: missing {name}")


class CoreMatrix(unittest.TestCase):
    def test_supported_releases_match_all_gates(self):
        cores = versions(LAB / "custom_components/agentic_discovery/__init__.py", "SUPPORTED_CORES")
        self.assertTrue(cores)
        for version in cores:
            self.assertRegex(version, r"^20[0-9]{2}\.(?:[1-9]|1[0-2])\.[0-9]+$")
        self.assertEqual(len(cores), len(set(cores)))
        self.assertEqual(cores, versions(ROOT / "scripts/enable-discovery.py", "WRITE_CORES"))
        browser = (LAB / "acceptance/serve.sh").read_text()
        self.assertIn(f"  {'|'.join(cores)}) ;;", browser)
        self.assertIn("CORE_VERSION:-" + cores[-1] + "}", browser)
        discovery = (CI / "core-discovery.yml").read_text()
        self.assertIn(f"core: {list(cores)!r}", discovery)
        python = (CI / "core-marketplace-candidate.yml").read_text()
        pins = re.findall(
            r"- core: '([0-9.]+)'\n +revision: [0-9a-f]{40}\n +frontend: '([0-9]{8}\.[0-9]+)'", python,
        )
        self.assertEqual(list(cores), [core for core, _ in pins])
        self.assertIn(f"if: matrix.core == '{cores[-1]}'", python)

        # The disposable guest installs the current release. Its manual
        # workflow must offer that version with the same frontend pin.
        stock = (CI / "stock-haos-candidate.yml").read_text()
        self.assertIn(f"options: {list(reversed(cores))!r}", stock)
        self.assertIn(f"default: '{cores[-1]}'", stock)
        mapping = json.dumps(dict(pins), separators=(",", ":"))
        self.assertIn(f"fromJSON('{mapping}')[inputs.core]", stock)
