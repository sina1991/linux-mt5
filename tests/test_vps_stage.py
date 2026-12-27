"""Offline staging-only owner workflow and replay protection."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("stage_tool", Path(__file__).resolve().parents[1] / "scripts/vps_stage.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class StageTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(s, "ROOT", self.folder))
        self.stop = Mock(ROLES=("PERSONAL", "PROP"))
        self.check = self.stop.load_checks.return_value
        self.r = self.check.coordinator.return_value
        self.r.sha = "test"
        self.stop.inspect.return_value = "stopped"
        self.check.run.return_value = 3
        self.r.advance.return_value = dict(step="staged", source_sha="test", result=dict(live_paths_changed=False))

    def status(self, done=False, inflight=None):
        return dict(completed=["staged"] if done else [], next="quiesced" if done else "staged",
                    inflight=inflight, rolled_back=False)

    def test_only_staging_and_postcheck(self):
        self.r.recovery.side_effect = [self.status(), self.status(), self.status(True)]
        s.stage(self.stop, True)
        self.r.advance.assert_called_once_with(authorized=True)
        self.check.run.assert_called_once_with("3.1", None)
        self.assertTrue((self.folder / "attempt-3.1-test").is_dir())

    def test_no_replay_after_failure(self):
        self.r.recovery.return_value = self.status()
        self.r.advance.side_effect = RuntimeError("interrupted")
        with self.assertRaises(RuntimeError):
            s.stage(self.stop, True)
        with self.assertRaisesRegex(s.Halt, "INSPECT_ONLY"):
            s.stage(self.stop, True)
        self.r.advance.assert_called_once()

    def test_inflight_or_already_staged_blocks(self):
        for status in (self.status(True), self.status(inflight="staged")):
            self.r.recovery.return_value = status
            with self.assertRaisesRegex(s.Halt, "NO_REPLAY"):
                s.stage(self.stop, True)
        self.r.advance.assert_not_called()

    def test_running_terminal_blocks(self):
        self.r.recovery.return_value = self.status()
        self.stop.inspect.return_value = "running"
        with self.assertRaisesRegex(s.Halt, "NOT_BOTH_STOPPED"):
            s.stage(self.stop, True)
        self.r.advance.assert_not_called()

    def test_default_is_read_only(self):
        self.r.recovery.return_value = self.status(True)
        s.stage(self.stop, False)
        self.r.advance.assert_not_called()
        self.check.run.assert_called_once_with("3.1", None)
