"""Isolated A2-0008 deployment tests. No real credentials, services or broker orders."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from linux_mt5.ops.coordinated import Coordinator
from linux_mt5.ops.deployment_policy import read_ledger, validate_exposure, safe_migration
from linux_mt5.ops.deployment_journal import Journal
from linux_mt5.units.data import Store

SOURCE = Path(__file__).resolve().parents[1]
SHA = "07f7ce844eae6226fd8d1835de88eefe39edbd9d"


class CoordinatedDeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.temp)
        state = self.root/"home/linux-mt5/.local/state/linux-mt5/broker"
        store = Store(state)
        store.set_state("terminal-desired:unused", {
            "schema_version": 1, "enabled": True, "desired_running": False,
            "autostart": False, "watchdog_recovery": True,
            "hold_boot": None, "hold_reason": None})
        store.close()
        for role in ("prop", "personal"):
            parent = self.root/"etc/linux-mt5/accounts"
            parent.mkdir(parents=True, exist_ok=True)
            (parent/(role+".json")).write_text(json.dumps({
                "role": role, "enabled": True, "dry_run": True,
                "tick_offset_minutes": 0 if role == "prop" else 120,
                "time_manager": {"offset_mode": "manual"}}))
            folder = self.root/"etc/linux-mt5/credentials"
            folder.mkdir(parents=True, exist_ok=True)
            (folder/(role+".cred")).write_bytes(b"synthetic-encrypted-fixture-"+role.encode())
        self.source_patch = patch("linux_mt5.ops.coordinated.verified_source", return_value=SOURCE)
        self.source_patch.start()
        self.addCleanup(self.source_patch.stop)
        self.deploy = Coordinator(SOURCE, SHA, self.root)

    def test_read_only_plan_and_independent_roles(self):
        protected = [p for p in self.root.rglob("*") if p.is_file() and not p.name.endswith(("-wal", "-shm"))]
        baseline = {str(p): p.read_bytes() for p in protected}
        result = self.deploy.plan()
        self.assertTrue(result["read_only"])
        self.assertFalse(result["live_broker_verified"])
        self.assertTrue(result["roles"]["PROP"]["encrypted_credential_present"])
        self.assertTrue(result["roles"]["PERSONAL"]["encrypted_credential_present"])
        self.assertTrue(all(Path(name).read_bytes() == value for name, value in baseline.items()))

    def test_staged_upgrade_preserves_metadata_credentials_and_databases(self):
        initial = {role:(self.root/"etc/linux-mt5/credentials"/(role+".cred")).read_bytes()
                   for role in ("prop", "personal")}
        account_json = {role:(self.root/"etc/linux-mt5/accounts"/(role+".json")).read_bytes()
                        for role in ("prop", "personal")}
        self.assertFalse(self.deploy.journal.read()["steps"])
        outputs = [self.deploy.advance(authorized=True)["step"] for _ in range(9)]
        self.assertEqual(outputs[-1], "complete")
        self.assertEqual(len(outputs), len(set(outputs)))
        self.assertTrue((self.deploy.staging/"usr/local/libexec/linux-mt5-accounts/manager.py").exists())
        self.assertTrue((self.deploy.staging/"home/linux-mt5/.config/systemd/user/linux-mt5-terminal@.service").exists())
        self.assertTrue((self.deploy.backup/"manifest.json").is_file())
        self.assertEqual(self.deploy.journal.next(), None)
        manifest = json.loads((self.deploy.workspace/"installed-manifest.json").read_text())
        self.assertEqual(manifest["source_sha"], SHA)
        self.assertNotIn("credentials", json.dumps(manifest))
        for role in ("prop", "personal"):
            self.assertEqual(initial[role], (self.root/"etc/linux-mt5/credentials"/(role+".cred")).read_bytes())
            self.assertEqual(account_json[role], (self.root/"etc/linux-mt5/accounts"/(role+".json")).read_bytes())

    def test_interrupted_step_is_not_replayed(self):
        with self.deploy.journal.lock():
            self.deploy.journal.begin("staged")
        self.assertEqual(self.deploy.recovery()["inflight"], "staged")
        with self.assertRaisesRegex(ValueError, "INTERRUPTED"):
            self.deploy.advance(authorized=True)
        self.assertFalse(self.deploy.staging.exists())

    def test_explicit_migration_never_adopts_legacy_pid(self):
        db = self.root/"home/linux-mt5/.local/state/linux-mt5/broker/simulator.sqlite"
        import sqlite3
        with sqlite3.connect(db) as connection:
            connection.execute("CREATE TABLE terminal_processes(path TEXT PRIMARY KEY, record TEXT)")
            connection.execute("INSERT INTO terminal_processes VALUES(?, ?)",
                               ("C:\\\\LinuxMT5\\\\PROP\\\\terminal64.exe",
                                json.dumps({"phase":"running", "pid": 42, "boot_id":"old"})))
        self.assertEqual(safe_migration(db), 1)
        self.assertEqual(safe_migration(db), 0)
        with sqlite3.connect(db) as connection:
            desired = json.loads(connection.execute(
                "SELECT value FROM states WHERE key LIKE 'terminal-desired:%'").fetchone()[0])
            self.assertFalse(desired["desired_running"])
            self.assertFalse(desired["autostart"])
            self.assertEqual(json.loads(connection.execute(
                "SELECT record FROM terminal_processes").fetchone()[0])["pid"],42)

    def test_unknown_receipt_blocks_plan_and_rollback(self):
        store = Store(self.root/"home/linux-mt5/.local/state/linux-mt5/broker")
        store.set_state("pair:pending", {"status": "review", "prop": "PROP"})
        store.close()
        with self.assertRaisesRegex(ValueError,"PAIR_RESERVED"):
            self.deploy.plan()
        with self.assertRaisesRegex(ValueError,"PAIR_RESERVED"):
            self.deploy.advance(authorized=True)

    def test_evidence_ttl_and_two_roles(self):
        sample = {"schema": 1, "source_sha": SHA, "captured_at": 100,
                  "accounts": {name: {"positions": 0, "orders": 0,
                                    "identity_verified": True, "fresh": True}
                               for name in ("PROP", "PERSONAL")}}
        self.assertTrue(validate_exposure(sample,SHA,110))
        with self.assertRaisesRegex(ValueError,"EXPIRED"):
            validate_exposure(sample,SHA,161)
        sample["accounts"]["PERSONAL"]["orders"] = 1
        with self.assertRaisesRegex(ValueError,"EXPOSURE_NOT_CLEAR_PERSONAL"):
            validate_exposure(sample,SHA,110)


    def test_interrupted_staging_requires_explicit_verified_recovery(self):
        with self.deploy.journal.lock():
            self.deploy.journal.begin("staged")
        with self.assertRaisesRegex(ValueError, "STAGE_INCOMPLETE"):
            self.deploy.recovery(confirm_verified=True, authorized=True)
        self.deploy.stage()
        result = self.deploy.recovery(confirm_verified=True, authorized=True)
        self.assertEqual(result["verified_stage"], "staged")
        self.assertEqual(result["remaining"], "quiesced")
        self.assertFalse(result["continued_automatically"])

    def test_fresh_install_read_only_plan(self):
        db = self.root/"home/linux-mt5/.local/state/linux-mt5/broker/simulator.sqlite"
        db.unlink()
        view = self.deploy.plan()
        self.assertTrue(view["fresh_install"])
        self.assertEqual(view["ledgers"], {})
        self.assertFalse(view["live_broker_verified"])

    def test_unknown_legacy_receipt_prevents_migration(self):
        import sqlite3
        db = self.root/"home/linux-mt5/.local/state/linux-mt5/broker/simulator.sqlite"
        with sqlite3.connect(db) as connection:
            connection.execute("CREATE TABLE terminal_processes(path TEXT PRIMARY KEY,record TEXT)")
            connection.execute("INSERT INTO terminal_processes VALUES(?,?)",
                               ("C:\\\\LinuxMT5\\\\PERSONAL\\\\terminal64.exe",
                                json.dumps({"phase":"unknown","pid":77})))
        with self.assertRaisesRegex(ValueError, "TERMINAL_RECEIPT_UNRESOLVED"):
            safe_migration(db)

    def test_completed_compatible_rollback_keeps_receipts_and_secrets(self):
        from linux_mt5.ops.coordinated import render_isolated, fingerprint
        import shutil
        # A previous fully installed adapter and user units are prerequisites.
        original = self.root/"old-render"
        render_isolated(SOURCE, original, 1000, "linux-mt5",
                        Path("/home/linux-mt5"), ":97")
        for item in original.rglob("*"):
            if not item.is_file():
                continue
            dest = self.root/item.relative_to(original)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item, dest)
        old = self.root/"home/linux-mt5/.local/opt/linux-mt5/releases/prior"
        old.mkdir(parents=True, exist_ok=True)
        (old/".managed").touch()
        from linux_mt5.ops.coordinated import CHECKED_CODE
        for name in ("src/linux_mt5/bridge/time_manager.py",
                     "src/linux_mt5/bridge/time_policy.py",
                     "src/linux_mt5/bridge/terminal_policy.py",
                     "src/linux_mt5/bridge/desired_state.py",
                     "src/linux_mt5/bridge/settings.py",
                     "src/linux_mt5/bridge/watchdog.py",
                     "src/linux_mt5/bridge/worker.py",
                     "src/linux_mt5/bridge/executor.py"):
            (old/name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE/name, old/name)
        previous = old.parents[1]/"previous"
        previous.symlink_to(old)
        ledger = self.root/"home/linux-mt5/.local/state/linux-mt5/broker/simulator.sqlite"
        protected = {str(p):p.read_bytes() for p in (self.root/"etc/linux-mt5/credentials").glob("*")}
        for _ in range(9):
            self.deploy.advance(authorized=True)
        done = self.deploy.rollback(authorized=True)
        self.assertEqual(done["rollback"], "completed")
        self.assertFalse(done["database_restored"])
        self.assertTrue(self.deploy.recovery()["rolled_back"])
        self.assertTrue(all(Path(p).read_bytes() == value for p,value in protected.items()))
        self.assertEqual(read_ledger(ledger)["schema"], 1)
        with self.assertRaisesRegex(ValueError, "INCOMPLETE"):
            self.deploy.rollback(authorized=True)

    def test_rollback_requires_complete_verified_backup(self):
        with self.assertRaisesRegex(ValueError,"EXPLICIT"):
            self.deploy.rollback()
        with self.assertRaisesRegex(ValueError,"INCOMPLETE"):
            self.deploy.rollback(authorized=True)
