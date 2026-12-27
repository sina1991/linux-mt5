"""Read-only link diagnosis using the Coordinator's actual policy."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from linux_mt5.ops.coordinated import Coordinator

spec = importlib.util.spec_from_file_location("link_diagnostic", Path(__file__).resolve().parents[1] / "scripts/vps_links.py")
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


class LinkTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.units = self.root / "etc/systemd/system"
        self.units.mkdir(parents=True)
        self.cfg = self.root / "config"
        self.cfg.mkdir()
        self.runner = SimpleNamespace(root=self.root, home=self.root / "home", config=self.cfg,
                                      admin=self.root / "admin", source=self.root / "source",
                                      systemd_enablement_target=Coordinator.systemd_enablement_target)
        templates = self.runner.source / "systemd"
        templates.mkdir(parents=True)
        for name in ("linux-mt5-terminal@.service", "linux-mt5-watchdog@.timer"):
            (templates / name).touch()

    def link(self, folder, name, target):
        path = self.units / folder / name
        path.parent.mkdir(exist_ok=True)
        path.symlink_to(target)
        return path

    def test_exact_systemd_policy_and_redaction(self):
        (self.units / "linux-mt5-terminal@.service").touch()
        good = self.link("default.target.wants", "linux-mt5-terminal@PROP.service",
                         "../linux-mt5-terminal@.service")
        socket = self.link("sockets.target.wants", "linux-mt5-dashboard.socket",
                           "../linux-mt5-dashboard.socket")
        bad = self.link("timers.target.wants", "linux-mt5-watchdog@PROP.timer",
                        "/secret/private-account")
        ignored = self.link("default.target.wants", "unrelated.service", "/secret/unrelated")
        private = self.cfg / "private-login"
        private.symlink_to("/secret/private-password")
        paths = (good, socket, bad, ignored, private)
        before = [p.readlink() for p in paths]
        detail = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(d.scan(self.runner, detail), 3)
        text = output.getvalue()
        self.assertIn("UNIT_SUFFIX_UNSUPPORTED name=linux-mt5-dashboard.socket", text)
        self.assertIn("ABSOLUTE_TARGET_MISMATCH name=linux-mt5-watchdog@PROP.timer", text)
        self.assertIn("NON_UNIT_SYMLINK name=REDACTED", text)
        self.assertIn("accepted_links=1 ignored_unrelated=1 rejected_links=3", text)
        self.assertNotIn("secret", text)
        self.assertNotIn("private-login", text)
        self.assertEqual(before, [p.readlink() for p in paths])
        self.assertIn("private-login", detail.getvalue())

    def test_target_chain_and_missing_are_distinct(self):
        path = self.link("timers.target.wants", "linux-mt5-watchdog@PROP.timer",
                         "../linux-mt5-watchdog@.timer")
        self.assertEqual(d.lexical_reason(path, self.units), "TARGET_NOT_REGULAR")
        (self.units / "linux-mt5-watchdog@.timer").symlink_to("/missing")
        self.assertEqual(d.lexical_reason(path, self.units), "TARGET_IS_SYMLINK")
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "BACKUP_SYMLINK_REJECTED"):
                Coordinator.systemd_enablement_target(path, self.units)

    def test_relative_parent_and_absolute_valid_target(self):
        target = self.units / "linux-mt5-terminal@.service"
        target.touch()
        good = self.link("default.target.wants", "linux-mt5-terminal@PERSONAL.service", target)
        self.assertEqual(Coordinator.systemd_enablement_target(good, self.units), target)
        bad = self.link("default.target.wants", "linux-mt5-terminal@PROP.service",
                        "../../linux-mt5-terminal@.service")
        self.assertEqual(d.lexical_reason(bad, self.units), "RELATIVE_TARGET_MISMATCH")
