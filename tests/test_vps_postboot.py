"""Postboot cookie rotation must never conceal protected file changes."""
import hashlib
import importlib.util
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("postboot", Path(__file__).resolve().parents[1] / "scripts/vps_postboot.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class PostbootTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        self.runner = SimpleNamespace(root=root, admin=root / "admin", config=root / "config", user="test")
        self.files = {}
        self.digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        for rel in ("config/Xauthority", "config/bridge.json", "admin/policy.json", "admin/accounts/prop.json",
                    "admin/accounts/personal.json", "admin/credentials/prop.cred", "admin/credentials/personal.cred"):
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"old")
            path.chmod(0o600)
            self.files[rel] = self.digest(path)
        self.auth = root / "config/Xauthority"
        self.auth.write_bytes(b"new")

    def test_only_exact_cookie_may_rotate(self):
        with patch.object(s.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            s.compare(self.runner, self.digest, self.files, os.getuid())
            (self.runner.config / "bridge.json").write_bytes(b"changed")
            with self.assertRaisesRegex(s.Blocked, "CONFIG_CHANGED"):
                s.compare(self.runner, self.digest, self.files, os.getuid())

    def test_unsafe_cookie_and_failed_display_block(self):
        with patch.object(s.subprocess, "run", return_value=SimpleNamespace(returncode=1)):
            with self.assertRaisesRegex(s.Blocked, "DISPLAY_ACCESS_FAILED"):
                s.compare(self.runner, self.digest, self.files, os.getuid())
            self.auth.chmod(0o644)
            with self.assertRaisesRegex(s.Blocked, "XAUTHORITY_UNSAFE"):
                s.compare(self.runner, self.digest, self.files, os.getuid())
