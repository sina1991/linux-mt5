"""Verify the second window stops on wrong target, helper mismatch or replay."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("patch_install", Path(__file__).resolve().parents[1] / "scripts/vps_patch_install.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class PatchTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.object(m, "ROOT", Path(stack.enter_context(tempfile.TemporaryDirectory()))))
        self.verify = stack.enter_context(patch.object(m, "verify_helper"))
        self.install, self.check, self.stop, self.stage, self.runner = (Mock() for _ in range(5))
        self.install.START = ["staged", "quiesced", "backed_up"]
        self.install.STEPS = list(zip(("5.1", "5.2", "5.3", "6.1", "6.2", "6.3"),
                                      ("cli_installed", "adapter_installed", "units_installed",
                                       "migrated", "verified", "complete")))
        self.check.run.return_value = 0
        self.runner.advance.side_effect = [dict(step=step, source_sha=m.TARGET, result=dict(activated=False))
                                           for _, step in self.install.STEPS]

    def invoke(self):
        m.advance(self.install, self.check, self.stop, self.stage, self.runner)

    def test_six_steps_and_replay_block(self):
        self.invoke()
        self.assertEqual(self.verify.call_count, 5)
        self.assertEqual(self.install.inventory.call_count, 6)
        with self.assertRaisesRegex(RuntimeError, "INSPECT_ONLY"):
            self.invoke()
        self.assertEqual(self.runner.advance.call_count, 6)

    def test_helper_mismatch_blocks_before_units(self):
        self.verify.side_effect = RuntimeError("OWNERSHIP_HELPER_MISMATCH")
        with self.assertRaisesRegex(RuntimeError, "MISMATCH"):
            self.invoke()
        self.assertEqual(self.runner.advance.call_count, 2)

    def test_wrong_sha_blocks(self):
        self.runner.advance.side_effect = [dict(step="cli_installed", source_sha=m.CURRENT)]
        with self.assertRaisesRegex(RuntimeError, "RESULT_UNVERIFIED"):
            self.invoke()
        self.runner.advance.assert_called_once()
