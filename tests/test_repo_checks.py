"""Check that the secret scan catches what it claims to and reads every file."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check-no-secrets.sh"
# Built at run time so this file never looks like a credential itself.
SAMPLES = {
    "private key": "-----BEGIN " + "OPENSSH PRIVATE KEY-----",
    "encrypted private key": "-----BEGIN " + "ENCRYPTED PRIVATE KEY-----",
    "GitHub token": "gh" + "p_" + "A1" * 18,
    "fine-grained GitHub token": "github" + "_pat_" + "B2" * 30,
    "Home Assistant long-lived token": ".".join(("ey" + "J" + "a" * 20, "ey" + "J" + "b" * 40, "c" * 43)),
    "Google OAuth token": "ya" + "29." + "d" * 30,
    "model provider key": "sk" + "-ant-" + "e" * 48,
}


class SecretScan(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name)
        (self.repo / "scripts").mkdir()
        shutil.copy(SCRIPT, self.repo / "scripts")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / ".gitignore").write_text(".env\nlocal/\n")
        (self.repo / "notes.md").write_text("token: <paste yours here>\n")
        (self.repo / ".env.example").write_text("HA_TOKEN=\n")
        (self.repo / "id_ed25519.pub").write_text("ssh-ed25519 AAAA example\n")

    def scan(self):
        return subprocess.run(
            ["bash", str(self.repo / "scripts/check-no-secrets.sh")], capture_output=True, text=True, check=False
        )

    def test_placeholders_and_public_keys_pass(self):
        result = self.scan()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no-secrets: ok", result.stdout)

    def test_each_credential_kind_is_reported(self):
        for label, sample in SAMPLES.items():
            with self.subTest(label=label):
                target = self.repo / "config.yaml"
                target.write_text(f"value: {sample}\n")
                result = self.scan()
                self.assertEqual(result.returncode, 1, label)
                self.assertIn("config.yaml", result.stderr)
                target.unlink()
        self.assertEqual(self.scan().returncode, 0)

    def test_forbidden_names_fail_even_when_empty(self):
        for name in ("auth.json", "id_ed25519", "server.pem", "secrets.yaml"):
            with self.subTest(name=name):
                target = self.repo / name
                target.write_text("")
                result = self.scan()
                self.assertEqual(result.returncode, 1, name)
                self.assertIn(f"forbidden filename: {name}", result.stderr)
                target.unlink()

    def test_ignored_files_are_skipped_until_they_are_forced_in(self):
        (self.repo / ".env").write_text(f"HA_TOKEN={SAMPLES['Home Assistant long-lived token']}\n")
        (self.repo / "local").mkdir()
        (self.repo / "local/key.txt").write_text(SAMPLES["private key"] + "\n")
        self.assertEqual(self.scan().returncode, 0)
        subprocess.run(["git", "-C", str(self.repo), "add", "--force", ".env"], check=True)
        result = self.scan()
        self.assertEqual(result.returncode, 1)
        self.assertIn("forbidden filename: .env", result.stderr)
        self.assertIn("signed web token", result.stderr)

    def test_odd_file_names_do_not_end_the_scan(self):
        # grep takes "-" for standard input, which here is the rest of the file list.
        for name in ("-", "--help", "-n"):
            (self.repo / name).write_text("plain text\n")
        last = self.repo / "zz-last.txt"
        last.write_text(SAMPLES["GitHub token"] + "\n")
        result = self.scan()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("GitHub token: zz-last.txt", result.stderr)
        last.unlink()
        clean = self.scan()
        self.assertEqual(clean.returncode, 0, clean.stderr)
        # The five files of the fixture and the three odd names, each one read.
        self.assertIn("no-secrets: ok (8 files)", clean.stdout)

    def test_a_credential_inside_a_binary_file_is_reported(self):
        (self.repo / "blob.bin").write_bytes(b"\x00\x01" + SAMPLES["GitHub token"].encode() + b"\x00\xff")
        result = self.scan()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("GitHub token: blob.bin", result.stderr)

    @unittest.skipIf(os.geteuid() == 0, "root can read every file")
    def test_an_unreadable_file_fails_the_scan(self):
        locked = self.repo / "locked.txt"
        locked.write_text("nothing here\n")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o600)
        result = self.scan()
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot scan: locked.txt", result.stderr)
