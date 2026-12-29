"""Run scripts/enable-discovery.py against a small fake Home Assistant on 127.0.0.1.

These are the regression tests for the token, redirect, startup-wait and rollback rules of the script.
"""
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/enable-discovery.py"
TOKEN = "good-token"
RUNNING = {"state": "RUNNING", "version": "2026.12.3", "components": ["backup"]}
LOADED = {
    "entry_state": "loaded",
    "approved_families": [],
    "external_tools": False,
    "discovery": {"discovered": 0, "ready": 0, "unapproved": {}},
}
# BusyBox unzip on HAOS leaves the extracted folders writable by everyone.
# Only this integration's folder is changed recursively, never another's.
INSTALL_TAIL = (
    "sha256sum -c SHA256SUMS && unzip -o agentic-discovery.zip -d /config && chmod go-w /config/custom_components"
    " && chmod -R go-w /config/custom_components/agentic_discovery && ha core restart"
)
SPOKEN = {"response": {"response_type": "action_done", "speech": {"plain": {"speech": "Nothing new."}}}}


class FakeHome(ThreadingHTTPServer):
    """A fake Home Assistant. Tests flip the plain attributes to cause failures."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.lock = threading.Lock()
        self.requests: list[tuple[str, str, bool]] = []
        self.has_entry = False
        # Answers for GET /api/config, used in order; RUNNING once they run out.
        self.config_answers: list[tuple[int, Any]] = []
        self.redirect_to: str | None = None
        self.handlers: list[str] = ["agentic_discovery"]
        self.backup_status = 200
        self.diagnostics: bytes = json.dumps({"data": LOADED}).encode()
        self.conversation: Any = SPOKEN

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    def calls(self, method: str, path: str) -> int:
        return sum(1 for m, p, _ in self.requests if m == method and p == path)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass

    def answer(self, status: int, body: Any = None, raw: bytes | None = None) -> None:
        data = raw if raw is not None else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def serve(self, method: str) -> None:
        home = cast(FakeHome, self.server)
        authorization = self.headers.get("Authorization")
        with home.lock:
            home.requests.append((method, self.path, authorization is not None))
        if length := int(self.headers.get("Content-Length") or 0):
            self.rfile.read(length)
        if authorization != f"Bearer {TOKEN}":
            self.answer(401, {"message": "Unauthorized"})
            return
        route = (method, self.path)
        if route == ("GET", "/api/config"):
            if home.redirect_to:
                self.send_response(302)
                self.send_header("Location", home.redirect_to + "/api/config")
                self.send_header("Content-Length", "0")
                self.end_headers()
            elif home.config_answers:
                self.answer(*home.config_answers.pop(0))
            else:
                self.answer(200, RUNNING)
        elif route == ("GET", "/api/config/config_entries/flow_handlers"):
            self.answer(200, home.handlers)
        elif route == ("GET", "/api/config/config_entries/entry?domain=agentic_discovery"):
            self.answer(200, [{"entry_id": "e1"}] if home.has_entry else [])
        elif route == ("POST", "/api/services/backup/create"):
            self.answer(home.backup_status, [] if home.backup_status == 200 else {"message": "failed"})
        elif route == ("POST", "/api/config/config_entries/flow"):
            self.answer(200, {"type": "form", "flow_id": "f1"})
        elif route == ("POST", "/api/config/config_entries/flow/f1"):
            home.has_entry = True
            self.answer(200, {"type": "create_entry", "result": {"entry_id": "e1"}})
        elif route == ("GET", "/api/diagnostics/config_entry/e1") and home.has_entry:
            self.answer(200, raw=home.diagnostics)
        elif route == ("POST", "/api/conversation/process"):
            self.answer(200, home.conversation)
        elif route == ("DELETE", "/api/config/config_entries/entry/e1") and home.has_entry:
            home.has_entry = False
            self.answer(200, {"require_restart": False})
        else:
            self.answer(404, {"message": "Not found"})

    def do_GET(self) -> None:
        self.serve("GET")

    def do_POST(self) -> None:
        self.serve("POST")

    def do_DELETE(self) -> None:
        self.serve("DELETE")


class EnableDiscovery(unittest.TestCase):
    def start(self) -> FakeHome:
        home = FakeHome()
        threading.Thread(target=home.serve_forever, daemon=True).start()
        self.addCleanup(home.server_close)
        self.addCleanup(home.shutdown)
        return home

    def setUp(self) -> None:
        self.home = self.start()

    def run_script(self, *arguments: str, token: str = TOKEN, url: str | None = None) -> subprocess.CompletedProcess[str]:
        env = {**os.environ, "HA_URL": url or self.home.url, "HA_TOKEN": token}
        for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
            env.pop(name, None)
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--env", os.devnull, *arguments],
            capture_output=True, text=True, env=env, timeout=60, check=False,
        )

    def assert_rolled_back(self, result: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(self.home.calls("DELETE", "/api/config/config_entries/entry/e1"), 1)
        self.assertFalse(self.home.has_entry)
        self.assertIn("ROLLED BACK", result.stderr)
        self.assertNotIn("NOT ROLLED BACK", result.stderr)
        self.assertNotIn("Traceback", result.stdout + result.stderr)

    def test_happy_path_backs_up_then_adds_with_nothing_approved(self) -> None:
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        paths = [(m, p) for m, p, _ in self.home.requests]
        backup = paths.index(("POST", "/api/services/backup/create"))
        flow = paths.index(("POST", "/api/config/config_entries/flow"))
        self.assertLess(backup, flow)
        for text in ("backup created", "no device family approved", "approved families: none",
                     "external AI tools (Preview): off", "DONE"):
            self.assertIn(text, result.stdout)
        self.assertTrue(self.home.has_entry)

    def test_patch_support_does_not_extend_to_unverified_builds(self) -> None:
        self.home.has_entry = True
        for version, supported in (
            ("2026.12.4", True), ("2026.12.4b1", False), ("2026.12.5", False),
        ):
            with self.subTest(version=version):
                self.home.config_answers = [(200, {**RUNNING, "version": version})]
                result = self.run_script("--status")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"Core {version} is running", result.stdout)
                self.assertEqual("this home stays read-only" in result.stdout, not supported)
                if not supported:
                    self.assertIn("2026.12.2, 2026.12.3, 2026.12.4", result.stdout)

    def test_second_run_changes_nothing(self) -> None:
        self.home.has_entry = True
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already added", result.stdout)
        self.assertEqual(self.home.calls("POST", "/api/services/backup/create"), 0)
        self.assertEqual(self.home.calls("POST", "/api/config/config_entries/flow"), 0)

    def test_redirect_is_not_followed_with_the_token(self) -> None:
        elsewhere = self.start()
        self.home.redirect_to = elsewhere.url
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(elsewhere.requests, [])
        self.assertIn("redirects", result.stderr)
        self.assertNotIn(TOKEN, result.stdout + result.stderr)

    def test_trailing_newline_in_token_is_trimmed(self) -> None:
        result = self.run_script(token=TOKEN + "\n")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_token_with_space_or_control_character_is_refused_before_any_request(self) -> None:
        for token in ("bad token", "bad\x01token"):
            with self.subTest(token=token):
                result = self.run_script(token=token)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, 1)
                self.assertEqual(self.home.requests, [])
                self.assertNotIn(token, output)
                self.assertNotIn("Traceback", output)

    def test_url_with_user_information_is_refused(self) -> None:
        port = self.home.server_address[1]
        result = self.run_script(url=f"http://user:secret@127.0.0.1:{port}")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("secret", result.stdout + result.stderr)
        self.assertEqual(self.home.requests, [])

    def test_wrong_token_stops_at_once(self) -> None:
        began = time.monotonic()
        result = self.run_script(token="wrong-token")
        self.assertLess(time.monotonic() - began, 10)
        self.assertEqual(result.returncode, 1)
        self.assertIn("administrator", result.stderr)
        self.assertNotIn("wrong-token", result.stdout + result.stderr)

    def test_waits_while_home_assistant_starts(self) -> None:
        not_running = {**RUNNING, "state": "NOT_RUNNING"}
        self.home.config_answers = [(503, {}), (503, {}), (200, not_running)]
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("waiting", result.stdout)
        self.assertEqual(self.home.calls("GET", "/api/config"), 4)

    def test_unreadable_check_rolls_back_the_new_entry(self) -> None:
        self.home.diagnostics = b"not json"
        self.assert_rolled_back(self.run_script())

    def test_missing_field_rolls_back_the_new_entry(self) -> None:
        self.home.diagnostics = json.dumps({"data": {"entry_state": "loaded"}}).encode()
        self.home.conversation = {}
        self.assert_rolled_back(self.run_script())

    def test_entry_that_did_not_load_is_rolled_back(self) -> None:
        self.home.diagnostics = json.dumps({"data": {**LOADED, "entry_state": "setup_error"}}).encode()
        self.assert_rolled_back(self.run_script())

    def test_failed_backup_adds_no_entry(self) -> None:
        self.home.backup_status = 500
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.home.calls("POST", "/api/config/config_entries/flow"), 0)
        self.assertFalse(self.home.has_entry)

    def test_existing_entry_is_never_rolled_back(self) -> None:
        self.home.has_entry = True
        self.home.diagnostics = json.dumps({"data": {**LOADED, "entry_state": "setup_error"}}).encode()
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.home.calls("DELETE", "/api/config/config_entries/entry/e1"), 0)
        self.assertTrue(self.home.has_entry)

    def test_status_and_rollback_modes(self) -> None:
        self.assertEqual(self.run_script("--status").returncode, 1)
        self.home.has_entry = True
        result = self.run_script("--rollback")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.home.has_entry)
        result = self.run_script("--rollback")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("nothing to remove", result.stdout)

    def test_missing_integration_files_give_the_install_hint(self) -> None:
        self.home.handlers = []
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn(INSTALL_TAIL, result.stderr)
        self.assertEqual(self.home.calls("POST", "/api/services/backup/create"), 0)

    def test_documented_install_lines_match_the_hint(self) -> None:
        root = SCRIPT.parents[1]
        lines = [
            line for document in ("README.md", "docs/HAOS-DISCOVERY.md")
            for line in (root / document).read_text(encoding="utf-8").splitlines() if line.startswith("cd /tmp && curl")
        ]
        self.assertEqual(len(lines), 3)
        for line in lines:
            self.assertTrue(line.endswith(INSTALL_TAIL), line)
        # The offline lines run the same tail from the Samba share folder.
        offline = [
            line for document in ("README.md", "docs/HAOS-DISCOVERY.md")
            for line in (root / document).read_text(encoding="utf-8").splitlines() if line.startswith("cd /share")
        ]
        self.assertEqual(offline, [f"cd /share && {INSTALL_TAIL}"] * 3)


if __name__ == "__main__":
    unittest.main()
