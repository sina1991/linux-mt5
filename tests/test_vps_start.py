"""Offline role startup, cgroup and watchdog sequencing tests."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("start_tool", Path(__file__).resolve().parents[1] / "scripts/vps_start.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class StartTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(s, "ROOT", self.folder))
        self.check, self.stop, self.stage, self.install, self.runner = (Mock() for _ in range(5))
        self.install.START = ["staged", "quiesced", "backed_up"]
        self.install.STEPS = [("6.3", "complete")]
        self.check.run.return_value = 0
        for name in ("unit_guard", "command", "cgroup", "wait_watchdogs", "watchdog_snapshot"):
            setattr(self, name, stack.enter_context(patch.object(s, name)))
        self.watchdog_snapshot.return_value = (1, 2, {})
        self.status = stack.enter_context(patch.object(s, "status",
                                          side_effect=lambda c, r, role, running: (role, 1) if running else None))

    def invoke(self, approved=True):
        return s.run_start(self.check, self.stop, self.stage, self.install, self.runner, approved)

    def test_order_and_checks(self):
        self.assertEqual(self.invoke(), 0)
        expected = [s.names("PROP")[0], s.names("PROP")[2], s.names("PERSONAL")[0],
                    s.names("PERSONAL")[2], s.names("PROP")[3], s.names("PERSONAL")[3]]
        self.assertEqual([x.args[1] for x in self.command.call_args_list], expected)
        self.assertEqual([x.args[0] for x in self.check.run.call_args_list],
                         ["6.3", "7.1", "7.2", "7.2", "7"])
        self.wait_watchdogs.assert_called_once()
        self.assertEqual(len(list(self.folder.glob("attempt-*"))), 3)

    def test_prop_failure_stops_personal_and_timer(self):
        self.check.run.side_effect = [0, 2]
        with self.assertRaisesRegex(s.Halt, "STARTUP_POSTCHECK_UNVERIFIED"):
            self.invoke()
        self.assertEqual(self.command.call_count, 2)
        self.assertFalse((self.folder / ("attempt-7.2-" + s.SHA)).exists())

    def test_no_blind_replay(self):
        self.command.side_effect = s.Halt("SYSTEMD_START_FAILED")
        with self.assertRaises(s.Halt):
            self.invoke()
        with self.assertRaisesRegex(s.Halt, "INSPECT_ONLY"):
            self.invoke()
        self.command.assert_called_once()

    def test_read_only_default(self):
        self.assertEqual(self.invoke(False), 3)
        self.command.assert_not_called()
        self.wait_watchdogs.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_bad_inventory_blocks_before_start(self):
        self.status.side_effect = s.Halt("PROP_PERSISTENT_STOP_OR_HOLD_REVIEW")
        with self.assertRaises(s.Halt):
            self.invoke()
        self.command.assert_not_called()


class StatusTests(unittest.TestCase):
    def test_shutdown_hold_allowed_persistent_stop_refused(self):
        stop, runner = Mock(), Mock()
        runner.boot_id.return_value = "boot"
        desired = dict(source="persisted", enabled=True, autostart=True, watchdog_recovery=True,
                       desired_running=True, hold_active=True, hold_reason="shutdown")
        stop.runtime.return_value = dict(terminal_id="PROP", runtime_matches=True, boot_id="boot",
                                         record_boot_id="boot", status="stopped", processes=[],
                                         last_operation="stopped", desired=desired)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(s.status(stop, runner, "PROP", False))
            desired.update(desired_running=False, hold_active=False, hold_reason=None)
            with self.assertRaisesRegex(s.Halt, "PERSISTENT_STOP_OR_HOLD_REVIEW"):
                s.status(stop, runner, "PROP", False)

    def test_watchdog_fresh_vs_stale(self):
        check, runner = Mock(), Mock()
        fresh = (20, 21, dict(ActiveState="inactive", Result="success", ExecMainStatus="0"))
        with contextlib.redirect_stdout(io.StringIO()), patch.object(s, "watchdog_snapshot", return_value=fresh):
            s.wait_watchdogs(check, runner, {"PROP": 10, "PERSONAL": 10}, clock=lambda: 0, sleep=Mock())
        stale = (10, 11, dict(ActiveState="inactive", Result="success", ExecMainStatus="0"))
        with patch.object(s, "watchdog_snapshot", return_value=stale):
            with self.assertRaisesRegex(s.Halt, "FRESH_CYCLE_UNVERIFIED"):
                s.wait_watchdogs(check, runner, {"PROP": 10, "PERSONAL": 10},
                                 clock=Mock(side_effect=[0, 1, 106]), sleep=Mock())
