"""Offline attestation, quiesce and backup gates without host or broker actions."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("backup_tool", Path(__file__).resolve().parents[1] / "scripts/vps_backup.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


class BackupTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(b, "ROOT", self.folder))
        self.stage = Mock()
        self.stop = self.stage.load_stop.return_value
        self.stop.ROLES = ("PERSONAL", "PROP")
        self.stop.inspect.return_value = "stopped"
        self.check = self.stop.load_checks.return_value
        self.runner = self.check.coordinator.return_value
        self.runner.sha = "test"
        self.runner.recovery.return_value = dict(completed=["staged", "quiesced", "backed_up"],
                                                inflight=None, rolled_back=False)
        self.runner.advance.side_effect = [
            dict(step="quiesced", source_sha="test"),
            dict(step="backed_up", source_sha="test",
                 result=dict(credentials_preserved_as_ciphertext=True, state_preserved=True))]
        self.check.run.side_effect = [3, 0, 0]

    def test_attestation_uses_conservative_start_and_both_roles(self):
        value = b.attestation("test", Mock(side_effect=["READY", "YES", "YES"]),
                              clock=Mock(side_effect=[100, 110, 125]),
                              monotonic=Mock(side_effect=[10, 35]))
        self.assertEqual(value["captured_at"], 100)
        self.assertEqual(set(value["accounts"]), {"PROP", "PERSONAL"})
        from linux_mt5.ops.deployment_policy import validate_exposure
        self.assertTrue(validate_exposure(value, "test", 160))
        with self.assertRaisesRegex(ValueError, "EXPOSURE_EVIDENCE_EXPIRED"):
            validate_exposure(value, "test", 160.001)

    def test_reject_negative_expired_and_wall_jump(self):
        for answers, times, ticks in [
            (["READY", "NO"], [100], [10]),
            (["READY", "YES", "YES"], [100, 120, 161], [10, 71]),
            (["READY", "YES", "YES"], [100, 110, 125], [10, 20]),
            (["NO"], [], [])]:
            with self.assertRaises(b.Halt):
                b.attestation("test", Mock(side_effect=answers),
                              Mock(side_effect=times), Mock(side_effect=ticks))

    def test_advance_order_and_private_evidence(self):
        with patch.object(b, "attestation", return_value={"schema": 1}):
            self.assertEqual(b.run(self.stage, True, Mock()), 0)
        self.assertEqual(self.runner.advance.call_count, 2)
        self.assertTrue(all(c.kwargs == {"authorized": True} for c in self.runner.advance.call_args_list))
        self.assertTrue((self.folder / "attempt-3.2-test").is_dir())
        self.assertTrue((self.folder / "attempt-4-test").is_dir())
        files = list(self.folder.glob("broker-evidence-*.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].stat().st_mode & 0o777, 0o600)
        self.assertIsNone(self.runner.evidence)

    def test_expired_evidence_never_dispatches(self):
        with patch.object(b, "attestation", side_effect=b.Halt("EXPIRED")), self.assertRaises(b.Halt):
            b.run(self.stage, True, Mock())
        self.runner.advance.assert_not_called()

    def test_quiesce_failure_never_starts_backup(self):
        self.runner.advance.side_effect = ValueError("failure")
        with patch.object(b, "attestation", return_value={}), self.assertRaises(ValueError):
            b.run(self.stage, True, Mock())
        self.runner.advance.assert_called_once()
        self.assertFalse((self.folder / "attempt-4-test").exists())

    def test_failed_quiesce_postcheck_blocks_backup(self):
        self.check.run.side_effect = [3, 2]
        with patch.object(b, "attestation", return_value={}), self.assertRaises(b.Halt):
            b.run(self.stage, True, Mock())
        self.runner.advance.assert_called_once()

    def test_inspection_no_input_no_mutation(self):
        self.check.run.side_effect = [0]
        ask = Mock()
        self.assertEqual(b.run(self.stage, False, ask), 0)
        self.runner.advance.assert_not_called()
        ask.assert_not_called()

    def test_backup_error_never_reaches_install(self):
        self.runner.advance.side_effect = [dict(step="quiesced", source_sha="test"), OSError("failure")]
        with patch.object(b, "attestation", return_value={}), self.assertRaises(OSError):
            b.run(self.stage, True, Mock())
        self.assertEqual(self.runner.advance.call_count, 2)
