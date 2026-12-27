"""Offline verified staging retirement and successor journal boundaries."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from linux_mt5.ops.coordinated import Coordinator
from linux_mt5.ops.deployment_journal import Journal, write

OLD = "a" * 40
NEW = "b" * 40


class Supersession(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "source"
        self.enterContext(patch("linux_mt5.ops.coordinated.verified_source", return_value=self.source))
        self.old = Coordinator(self.source, OLD, self.root)
        self.new = Coordinator(self.source, NEW, self.root)
        self.old.journal.begin("staged")
        self.old.journal.complete("staged")
        self.old.staging.mkdir()
        (self.old.staging / "retained").write_text("staged artifact")

    def test_explicit_retirement_preserves_stage(self):
        with patch.object(Coordinator, "_verify_interrupted") as verify:
            result = self.new.supersede_staged(self.source, OLD, authorized=True)
            verify.assert_called_once_with("staged")
        self.assertEqual(result["abandoned_staged"], OLD)
        self.assertEqual(self.old.journal.read()["abandoned_staged"], NEW)
        self.assertEqual(self.old.recovery()["completed"], ["staged"])
        self.assertIsNone(self.old.recovery()["next"])
        self.assertFalse(self.new.run_workspace.exists())
        self.assertEqual((self.old.staging / "retained").read_text(), "staged artifact")
        with self.assertRaisesRegex(ValueError, "DEPLOYMENT_STAGED_ABANDONED"):
            self.old.advance(authorized=True)

    def test_refuse_without_authorization_or_with_artifacts(self):
        with self.assertRaisesRegex(ValueError, "AUTHORIZATION"):
            self.new.supersede_staged(self.source, OLD)
        for name in ("maintenance-evidence.json", "installed-manifest.json", "backup"):
            marker = self.old.run_workspace / name
            marker.touch()
            with self.assertRaisesRegex(ValueError, "ARTIFACT_EXISTS"):
                self.new.supersede_staged(self.source, OLD, authorized=True)
            marker.unlink()
        self.assertNotIn("abandoned_staged", self.old.journal.read())

    def test_refuse_inflight_or_later_step(self):
        self.old.journal.begin("quiesced")
        with self.assertRaisesRegex(ValueError, "STAGED_ABANDONMENT_NOT_ALLOWED"):
            self.new.supersede_staged(self.source, OLD, authorized=True)
        self.old.journal.complete("quiesced")
        with self.assertRaisesRegex(ValueError, "STAGED_ABANDONMENT_NOT_ALLOWED"):
            self.new.supersede_staged(self.source, OLD, authorized=True)

    def test_failed_stage_verification_does_not_retire(self):
        with patch.object(Coordinator, "_verify_interrupted", side_effect=ValueError("STAGED_RENDER_MISMATCH")):
            with self.assertRaisesRegex(ValueError, "STAGED_RENDER_MISMATCH"):
                self.new.supersede_staged(self.source, OLD, authorized=True)
        self.assertNotIn("abandoned_staged", self.old.journal.read())

    def test_existing_successor_refused(self):
        self.new.run_workspace.mkdir()
        with self.assertRaisesRegex(ValueError, "SUCCESSOR_WORKSPACE_EXISTS"):
            self.new.supersede_staged(self.source, OLD, authorized=True)

    def test_malformed_abandonment_fails_closed(self):
        value = self.old.journal.read()
        value["abandoned_staged"] = OLD
        write(self.old.journal.path, value)
        with self.assertRaisesRegex(ValueError, "JOURNAL_ABANDONMENT_INVALID"):
            self.old.journal.read()
