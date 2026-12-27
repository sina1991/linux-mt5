"""Offline stages 5–6 orchestration: ordered checks, no replay, scoped access."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import stat

spec = importlib.util.spec_from_file_location("install_tool", Path(__file__).resolve().parents[1] / "scripts/vps_install.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class InstallTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(s, "ROOT", self.folder))
        self.check, self.stop, self.stage, self.runner = (Mock() for _ in range(4))
        self.stop.ROLES = ("PERSONAL", "PROP")
        self.stop.inspect.return_value = "stopped"
        self.check.run.return_value = 0
        self.runner.user_systemctl.return_value = ("systemctl", "--user", "show-environment")
        self.runner.advance.side_effect = [
            dict(step=step, source_sha=s.SHA, result=dict(activated=False))
            for _, step in s.STEPS]
        for name in ("baseline", "protected", "source_access"):
            setattr(self, name, stack.enter_context(patch.object(s, name)))

    def invoke(self, approved=True):
        return s.install(self.check, self.stop, self.stage, self.runner, approved)

    def test_six_steps_each_checked_and_no_activation(self):
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(self.runner.advance.call_count, 6)
        self.assertTrue(all(c.kwargs == {"authorized": True} for c in self.runner.advance.call_args_list))
        self.assertEqual([c.args[0] for c in self.check.run.call_args_list],
                         ["4", *[label for label, _ in s.STEPS]])
        self.assertEqual(self.stop.inspect.call_count, 14)
        self.assertEqual(self.protected.call_count, 7)
        self.assertEqual(self.stage.state.call_args.args[1][-1], "complete")
        self.assertIsNone(self.stage.state.call_args.args[2])

    def test_postcheck_failure_stops_next_step(self):
        self.check.run.side_effect = [0, 0, 2]
        with self.assertRaisesRegex(s.Halt, "POSTCHECK_UNVERIFIED"):
            self.invoke()
        self.assertEqual(self.runner.advance.call_count, 2)
        self.assertFalse((self.folder / ("attempt-5.3-" + s.SHA)).exists())

    def test_interruption_never_replays(self):
        self.runner.advance.side_effect = RuntimeError("interrupted")
        with self.assertRaises(RuntimeError):
            self.invoke()
        with self.assertRaisesRegex(s.Halt, "INSPECT_ONLY"):
            self.invoke()
        self.runner.advance.assert_called_once()

    def test_preflight_has_no_advance_or_permission_change(self):
        self.assertEqual(self.invoke(False), 3)
        self.runner.advance.assert_not_called()
        self.source_access.assert_called_once_with(self.check, self.runner, False)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_running_terminal_blocks_before_access(self):
        self.stop.inspect.return_value = "running"
        with self.assertRaisesRegex(s.Halt, "TERMINALS_NOT_BOTH_STOPPED"):
            self.invoke()
        self.runner.advance.assert_not_called()
        self.source_access.assert_not_called()

    def test_backup_check_failure_blocks_all(self):
        self.check.run.return_value = 2
        with self.assertRaisesRegex(s.Halt, "BACKUP_POSTCHECK_UNVERIFIED"):
            self.invoke()
        self.runner.advance.assert_not_called()
        self.baseline.assert_not_called()


class AccessTests(unittest.TestCase):
    def test_untracked_or_writable_or_symlink_rejected(self):
        path = Mock()
        path.relative_to.return_value.as_posix.return_value = "src/example.py"
        for mode, tracked in [(stat.S_IFREG | 0o600, set()),
                              (stat.S_IFREG | 0o620, {"src/example.py"}),
                              (stat.S_IFLNK | 0o777, {"src/example.py"})]:
            path.lstat.return_value = SimpleNamespace(st_uid=0, st_mode=mode, st_nlink=1)
            with self.assertRaisesRegex(s.Halt, "SOURCE_ACCESS_PATH_UNTRUSTED"):
                s.source_entry(path, tracked, Mock())

    def test_scoped_group_access_and_clean_recheck(self):
        check, runner, path = Mock(), Mock(), Mock()
        runner.user = "mt5-linux"
        runner.source.parents = [Path("/opt")]
        path.lstat.return_value = SimpleNamespace(st_uid=0, st_mode=stat.S_IFREG | 0o600)
        path.is_symlink.return_value = False
        with contextlib.redirect_stdout(io.StringIO()), \
                patch.object(s, "source_paths", return_value=[(path, False)]), \
                patch.object(s, "runtime_access", side_effect=[True, False, True]), \
                patch.object(s.pwd, "getpwnam", return_value=SimpleNamespace(pw_gid=900)), \
                patch.object(s.os, "chown") as chown, patch.object(s.os, "chmod") as chmod:
            s.source_access(check, runner, True)
        chown.assert_called_once_with(path, -1, 900)
        chmod.assert_called_once_with(path, 0o640)
        check.coordinator.assert_called_once()

    def test_parent_block_or_no_approval_never_changes_modes(self):
        check, runner = Mock(), Mock()
        runner.user = "mt5-linux"
        runner.source.parents = [Path("/opt")]
        for approved, results, code in [(True, [False], "PARENT_RUNTIME"),
                                        (False, [True, False], "SOURCE_RUNTIME_ACCESS_BLOCKED")]:
            with patch.object(s, "source_paths", return_value=[]), \
                    patch.object(s, "runtime_access", side_effect=results), \
                    patch.object(s.os, "chown") as chown, patch.object(s.os, "chmod") as chmod:
                with self.assertRaisesRegex(s.Halt, code):
                    s.source_access(check, runner, approved)
                chown.assert_not_called()
                chmod.assert_not_called()
