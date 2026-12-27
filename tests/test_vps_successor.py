"""Offline successor orchestration tests; no VPS or broker operations."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("successor_tool", Path(__file__).resolve().parents[1] / "scripts/vps_successor.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class SuccessorTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(s, "ROOT", self.folder))
        self.check, self.stop, self.stage, self.old, self.new = (Mock() for _ in range(5))
        self.stop.ROLES = ("PERSONAL", "PROP")
        self.stop.inspect.return_value = "stopped"
        self.new.run_workspace = self.folder / "new"
        self.new.supersede_staged.return_value = dict(abandoned_staged=s.OLD, successor_sha=s.NEW,
                                                      live_paths_changed=False, successor_started=False)
        self.old.recovery.return_value = dict(completed=["staged"], next=None, inflight=None,
                                               rolled_back=False, abandoned_staged=s.NEW)
        self.new.recovery.return_value = dict(completed=[], next="staged", inflight=None, rolled_back=False)

    def transition(self):
        s.transition(self.check, self.stop, self.stage, self.old, self.new)

    def test_retire_and_stage_only(self):
        self.transition()
        self.new.supersede_staged.assert_called_once_with(s.source(s.OLD), s.OLD, authorized=True)
        self.stage.stage.assert_called_once_with(self.stop, True)
        self.new.advance.assert_not_called()
        self.new.backup_preflight.assert_not_called()

    def test_wrong_inventory_blocks(self):
        self.stop.inspect.return_value = "running"
        with self.assertRaisesRegex(s.Halt, "TERMINALS_NOT_BOTH_STOPPED"):
            self.transition()
        self.new.supersede_staged.assert_not_called()
        self.stage.stage.assert_not_called()

    def test_failed_retirement_no_stage_or_retry(self):
        self.new.supersede_staged.side_effect = ValueError("interrupted")
        with self.assertRaises(ValueError):
            self.transition()
        with self.assertRaisesRegex(s.Halt, "INSPECT_ONLY"):
            self.transition()
        self.new.supersede_staged.assert_called_once()
        self.stage.stage.assert_not_called()

    def test_existing_workspace_blocks(self):
        self.new.run_workspace.mkdir()
        with self.assertRaisesRegex(s.Halt, "WORKSPACE_EXISTS"):
            self.transition()
        self.new.supersede_staged.assert_not_called()

    def test_wrong_retirement_blocks_stage(self):
        self.old.recovery.return_value["abandoned_staged"] = s.OLD
        with self.assertRaisesRegex(s.Halt, "RETIREMENT_UNVERIFIED"):
            self.transition()
        self.stage.stage.assert_not_called()

    def test_inspect_and_backup_dispatch(self):
        backup, proxy, ask = Mock(), Mock(), Mock()
        self.check.coordinator.return_value = self.new
        backup.run.return_value = 0
        with patch.object(s, "helpers", return_value=(self.check, self.stop, self.stage, proxy, backup)), \
                patch.object(s, "previous", return_value=self.old):
            self.assertEqual(s.run("inspect", ask), 3)
            backup.run.assert_not_called()
            self.new.supersede_staged.assert_not_called()
            self.assertEqual(s.run("backup", ask), 0)
            backup.run.assert_called_once_with(proxy, True, ask)

    def test_exact_pinned_helpers(self):
        import hashlib
        root = Path(__file__).resolve().parents[1] / "scripts"
        for name, digest in s.HASHES.items():
            self.assertEqual(hashlib.sha256((root / ("vps_" + name + ".py")).read_bytes()).hexdigest(),
                             digest)
