"""Offline continuation gates and bounded passive observer restart observation."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("continue_tool", Path(__file__).resolve().parents[1] / "scripts/vps_start_continue.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class ContinueTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(s, "ROOT", self.folder))
        stack.enter_context(patch.object(s, "verified_prop_marker"))
        self.diag, self.start, self.install, self.check, self.stop, self.stage, self.runner = (Mock() for _ in range(7))
        self.start.ROLES = ("PROP", "PERSONAL")
        self.start.names.side_effect = lambda role: tuple(role + "-" + x for x in ("wrapper", "start", "observer", "timer", "watchdog"))
        self.start.status.side_effect = lambda c, r, role, running: (role, 1) if running else None
        self.start.watchdog_snapshot.return_value = (1, 2, {})
        self.install.START = ["staged", "quiesced", "backed_up"]
        self.install.STEPS = [("6.3", "complete")]
        self.check.run.return_value = 0

    def invoke(self, approved=True):
        return s.continue_start(self.diag, self.start, self.install, self.check, self.stop, self.stage, self.runner, approved)

    def test_only_personal_and_timers_started(self):
        self.assertEqual(self.invoke(), 0)
        self.assertEqual([x.args[1] for x in self.start.command.call_args_list],
                         ["PERSONAL-wrapper", "PERSONAL-observer", "PROP-timer", "PERSONAL-timer"])
        self.assertEqual([x.args[0] for x in self.check.run.call_args_list], ["7.1", "7.2", "7"])
        self.start.wait_watchdogs.assert_called_once()

    def test_prop_fresh_failure_prevents_all_starts(self):
        self.check.run.return_value = 2
        with self.assertRaisesRegex(s.Halt, "PROP_FRESH"):
            self.invoke()
        self.start.command.assert_not_called()

    def test_marker_blocks_replay_and_default_read_only(self):
        self.assertEqual(self.invoke(False), 3)
        s.attempt_path("7.2").mkdir()
        with self.assertRaisesRegex(s.Halt, "INSPECT_ONLY"):
            self.invoke()
        self.start.command.assert_not_called()

    def test_wait_accepts_only_observed_transient_errors(self):
        self.check.unit.return_value = dict(ActiveState="active", SubState="running", Result="success")
        with patch.object(s, "fresh_errors", return_value=({"MT5_CONNECT": 2}, 0)):
            s.wait_observer(self.diag, self.check, self.runner, "unit", 0, clock=lambda: 0, sleep=Mock())
        with patch.object(s, "fresh_errors", return_value=({"CREDENTIAL_MISSING": 1}, 0)):
            with self.assertRaisesRegex(s.Halt, "NONTRANSIENT"):
                s.wait_observer(self.diag, self.check, self.runner, "unit", 0, clock=lambda: 0, sleep=Mock())
        self.start.command.assert_not_called()

    def test_initial_observer_failure_observed_without_second_start(self):
        class StartError(Exception):
            pass
        self.start.Halt = StartError
        self.start.command.side_effect = [None, StartError("SYSTEMD_START_FAILED"), None, None]
        with patch.object(s, "wait_observer") as wait:
            self.assertEqual(self.invoke(), 0)
        wait.assert_called_once()
        self.assertEqual([x.args[1] for x in self.start.command.call_args_list],
                         ["PERSONAL-wrapper", "PERSONAL-observer", "PROP-timer", "PERSONAL-timer"])

    def test_unrecovered_observer_blocks_timers(self):
        class StartError(Exception):
            pass
        self.start.Halt = StartError
        self.start.command.side_effect = [None, StartError("SYSTEMD_START_FAILED")]
        with patch.object(s, "wait_observer", side_effect=s.Halt("OBSERVER_AUTOMATIC_RECOVERY_UNVERIFIED")):
            with self.assertRaisesRegex(s.Halt, "RECOVERY_UNVERIFIED"):
                self.invoke()
        self.assertEqual(self.start.command.call_count, 2)
