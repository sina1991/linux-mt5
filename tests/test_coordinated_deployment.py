"""Isolated A2-0011 RC9 migration and deployment regression; no broker orders."""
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
        self.deploy.workspace.mkdir(parents=True, exist_ok=True)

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
        manifest = json.loads((self.deploy.run_workspace/"installed-manifest.json").read_text())
        self.assertEqual(manifest["source_sha"], SHA)
        self.assertNotIn("credentials", json.dumps(manifest))
        for role in ("prop", "personal"):
            self.assertEqual(initial[role], (self.root/"etc/linux-mt5/credentials"/(role+".cred")).read_bytes())
            self.assertEqual(account_json[role], (self.root/"etc/linux-mt5/accounts"/(role+".json")).read_bytes())

    def test_sequential_upgrade_preserves_previous_journal_manifest_and_backup(self):
        old_sha = "1111111111111111111111111111111111111111"
        new_sha = "2222222222222222222222222222222222222222"
        legacy = self.deploy.workspace
        legacy.mkdir(parents=True, exist_ok=True)
        old_journal = legacy/"journal.json"
        old_journal.write_text(json.dumps({
            "schema": 1, "source_sha": old_sha,
            "steps": ["staged", "quiesced", "backed_up", "cli_installed",
                      "adapter_installed", "units_installed", "migrated",
                      "verified", "complete"], "inflight": None}))
        old_manifest = legacy/"installed-manifest.json"
        old_manifest.write_text(json.dumps({"schema": 1, "source_sha": old_sha,
                                            "fingerprints": {"prior": "preserved"}}))
        old_backup = legacy/"backup"
        old_backup.mkdir()
        (old_backup/"manifest.json").write_text(json.dumps({
            "schema": 1, "files": {"retained.txt": "sha256:prior"}}))
        (old_backup/"retained.txt").write_text("prior backup bytes")
        snapshots = {p: p.read_bytes() for p in
                     (old_journal, old_manifest, old_backup/"manifest.json",
                      old_backup/"retained.txt")}

        upgraded = Coordinator(SOURCE, new_sha, self.root)
        upgraded.workspace.mkdir(parents=True, exist_ok=True)
        self.assertEqual([], upgraded.journal.read()["steps"])
        self.assertEqual("staged", upgraded.journal.next())
        with upgraded.journal.lock():
            upgraded.journal.begin("staged")
            upgraded.journal.complete("staged")
        self.assertEqual(["staged"], upgraded.journal.read()["steps"])
        self.assertEqual("complete", json.loads(old_journal.read_text())["steps"][-1])
        self.assertTrue(all(path.read_bytes() == value for path, value in snapshots.items()))
        self.assertNotEqual(upgraded.backup, old_backup)
        self.assertNotEqual(upgraded.journal.path, old_journal)

    def test_incomplete_legacy_journal_blocks_new_SHA_without_mutation(self):
        old_sha = "3333333333333333333333333333333333333333"
        legacy = self.deploy.workspace/"journal.json"
        legacy.write_text(json.dumps({
            "schema": 1, "source_sha": old_sha,
            "steps": ["staged"], "inflight": None}))
        before = legacy.read_bytes()
        with self.assertRaisesRegex(ValueError, "LEGACY_DEPLOYMENT_REVIEW_REQUIRED"):
            Coordinator(SOURCE, "4444444444444444444444444444444444444444", self.root)
        self.assertEqual(before, legacy.read_bytes())
        self.assertFalse((self.deploy.workspace/"runs"/
                          "4444444444444444444444444444444444444444").exists())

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
            if not item.is_file() or item.name in ("model_book.py","catalogue_v2.py","profile_plan.py","profile_engine.py","profile_runtime.py"):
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
        model_helper=self.root/"usr/local/libexec/linux-mt5-accounts/model_book.py"
        # Offline Coordinator stages the new adapter but does not install host
        # files. Simulate the verified installation of the additive helper.
        shutil.copyfile(self.deploy.staging/"usr/local/libexec/linux-mt5-accounts/model_book.py",model_helper)
        catalogue_helper=model_helper.with_name("catalogue_v2.py")
        shutil.copyfile(self.deploy.staging/"usr/local/libexec/linux-mt5-accounts/catalogue_v2.py",catalogue_helper)
        profile_helper=model_helper.with_name("profile_plan.py")
        shutil.copyfile(self.deploy.staging/"usr/local/libexec/linux-mt5-accounts/profile_plan.py",profile_helper)
        extra_helpers=[profile_helper.with_name(name) for name in ('profile_engine.py','profile_runtime.py')]
        for helper in extra_helpers:
            shutil.copyfile(self.deploy.staging/"usr/local/libexec/linux-mt5-accounts"/helper.name,helper)
        account_state=self.root/"etc/linux-mt5/account-book/dashboard-v2.json"
        account_state.parent.mkdir(exist_ok=True)
        account_state.write_text('{"schema_version":1,"revision":0,"internal":{},"slots":{}}')
        profile_state=account_state.with_name('profile-plans-v1.json')
        profile_state.write_text('{}')
        models=self.root/"etc/linux-mt5/models-v1.json"
        models.write_text('{"schema_version":1,"next_id":1,"models":{}}')
        evidence = self.root/"rollback-exposure.json"
        value = {"schema": 1, "source_sha": SHA, "captured_at": time.time()-120,
                 "accounts": {role: dict(positions=0, orders=0, identity_verified=True, fresh=True)
                              for role in ("PROP", "PERSONAL")}}
        evidence.write_text(json.dumps(value))
        self.deploy.evidence = evidence
        with self.assertRaisesRegex(ValueError, "EXPOSURE_EVIDENCE_EXPIRED"):
            self.deploy.rollback(authorized=True, fresh_window=True)
        self.assertIsNone(self.deploy.journal.read()["inflight"])
        value["captured_at"] = time.time()
        evidence.write_text(json.dumps(value))
        done = self.deploy.rollback(authorized=True, fresh_window=True)
        self.assertEqual(self.deploy.journal.read()["rollback_window"]["window"], "rollback")
        self.assertFalse(model_helper.exists())
        self.assertFalse(catalogue_helper.exists())
        self.assertFalse(profile_helper.exists())
        self.assertTrue(all(not p.exists() for p in extra_helpers))
        self.assertTrue(profile_state.exists())
        self.assertTrue(account_state.exists())
        self.assertTrue(models.exists())
        self.assertEqual(done["rollback"], "completed")
        self.assertFalse(done["database_restored"])
        self.assertTrue(self.deploy.recovery()["rolled_back"])
        self.assertTrue(all(Path(p).read_bytes() == value for p,value in protected.items()))
        self.assertEqual(read_ledger(ledger)["schema"], 1)
        with self.assertRaisesRegex(ValueError, "INCOMPLETE"):
            self.deploy.rollback(authorized=True)

    def test_archive_preserves_rolled_back_run_for_same_sha_reinstall(self):
        from linux_mt5.ops.deployment_journal import STEPS, write
        baseline_sha = "b"*40
        baseline = Coordinator(SOURCE, baseline_sha, self.root)
        for runner, rolled_back in ((self.deploy, False), (baseline, False)):
            runner.ensure_run_workspace()
            write(runner.journal.path, dict(schema=1, source_sha=runner.sha, steps=list(STEPS),
                                           inflight=None, rolled_back=rolled_back))
        with patch.object(Coordinator, "health", return_value={"local_checks_passed": True}):
            with self.assertRaisesRegex(ValueError, "ROLLBACK_NOT_COMPLETE"):
                self.deploy.archive_rolled_back(SOURCE, baseline_sha, authorized=True)
            record = self.deploy.journal.read()
            record["rolled_back"] = True
            write(self.deploy.journal.path, record)
            saved = self.deploy.journal.path.read_bytes()
            self.deploy.archive_rolled_back(SOURCE, baseline_sha, authorized=True)
        archive = self.deploy.workspace/"rolled-back"/SHA/"journal.json"
        self.assertEqual(archive.read_bytes(), saved)
        self.assertEqual(self.deploy.journal.next(), "staged")
        self.deploy.advance(authorized=True)
        self.assertEqual(self.deploy.journal.read()["steps"], ["staged"])
        self.assertEqual(archive.read_bytes(), saved)

    def test_profile_execution_blocks_maintenance(self):
        state=self.root/"etc/linux-mt5/account-book/profile-execution-v1.json"
        state.parent.mkdir(exist_ok=True)
        state.write_text('{"schema_version":1,"active":{"held":true}}')
        with self.assertRaisesRegex(ValueError,"PROFILE_EXECUTION_HELD"):
            self.deploy.backup_preflight()
        with self.assertRaisesRegex(ValueError,"PROFILE_EXECUTION_HELD"):
            self.deploy.advance(authorized=True)
        state.write_text('{"schema_version":2,"active":{"blue":{},"yellow":{}}}')
        with self.assertRaisesRegex(ValueError,"PROFILE_EXECUTION_HELD"):
            self.deploy.backup_preflight()
        state.write_text('{"schema_version":1,"active":null}')
        self.deploy.backup_preflight()

    def test_snapshot_preserves_enablement_links_and_skips_unrelated_symlinks(self):
        self.deploy.stage()
        units = self.root/"home/linux-mt5/.config/systemd/user"
        source = units/"linux-mt5-terminal@.service"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("test unit")
        wanted = units/"default.target.wants"
        wanted.mkdir()
        (wanted/source.name).symlink_to("../"+source.name)
        (wanted/"unrelated.service").symlink_to("/nonexistent/other.service")
        result = self.deploy.snapshot()
        self.assertGreater(result["file_count"], 0)
        manifest = json.loads((self.deploy.backup/"manifest.json").read_text())
        key = str((wanted/source.name).relative_to(self.root))
        self.assertEqual("../"+source.name, manifest["enablement_links"][key])
        self.assertTrue((wanted/source.name).is_symlink())
        self.assertNotIn(str((wanted/"unrelated.service").relative_to(self.root)), manifest["files"])

    def test_systemd_template_instances_preserved_for_prop_personal_and_watchdogs(self):
        units = self.root/"home/linux-mt5/.config/systemd/user"
        units.mkdir(parents=True, exist_ok=True)
        for template in ("linux-mt5-terminal@.service", "linux-mt5-watchdog@.timer"):
            (units/template).write_text("managed test unit")
        instances = []
        for role in ("PROP", "PERSONAL"):
            for name, folder in (("terminal", "default.target.wants"),
                                 ("watchdog", "timers.target.wants")):
                suffix = ".timer" if name == "watchdog" else ".service"
                instance = f"linux-mt5-{name}@{role}{suffix}"
                target = f"linux-mt5-{name}@{suffix}"
                dest = units/folder
                dest.mkdir(exist_ok=True)
                link = dest/instance
                link.symlink_to("../"+target)
                instances.append((link, target))
        external = units/"timers.target.wants"/"unrelated.timer"
        external.symlink_to("/does/not/exist")
        self.deploy.snapshot()
        manifest = json.loads((self.deploy.backup/"manifest.json").read_text())
        for link, target in instances:
            key = str(link.relative_to(self.root))
            self.assertEqual(manifest["enablement_links"][key], "../"+target)
            self.assertEqual(link.readlink(), Path("../"+target))
        self.assertNotIn(str(external.relative_to(self.root)), manifest["enablement_links"])

    def test_template_link_rejects_mismatched_target_escape_and_chain(self):
        for target in ("../linux-mt5-monitor.service", "../../etc/passwd",
                       "/etc/systemd/system/linux-mt5-terminal@.service",
                       "../linux-mt5-terminal@PERSONAL.service"):
            with self.subTest(target=target):
                with tempfile.TemporaryDirectory() as tmp:
                    base = Path(tmp)
                    (base/"linux-mt5-terminal@.service").write_text("good")
                    (base/"linux-mt5-monitor.service").write_text("other")
                    folder = base/"default.target.wants"
                    folder.mkdir()
                    link = folder/"linux-mt5-terminal@PROP.service"
                    link.symlink_to(target)
                    with self.assertRaisesRegex(ValueError, "BACKUP_SYMLINK_REJECTED"):
                        self.deploy.systemd_enablement_target(link, base)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base/"linux-mt5-terminal@.service").symlink_to("/etc/passwd")
            folder = base/"default.target.wants"
            folder.mkdir()
            link = folder/"linux-mt5-terminal@PROP.service"
            link.symlink_to("../linux-mt5-terminal@.service")
            with self.assertRaisesRegex(ValueError, "BACKUP_SYMLINK_REJECTED"):
                self.deploy.systemd_enablement_target(link, base)

    def test_live_quiesce_seal_rejects_stale_evidence_under_journal_lock(self):
        from unittest.mock import Mock
        path = self.root/"exposure.json"
        value = {"schema": 1, "source_sha": SHA, "captured_at": 100,
                 "accounts": {role: {"positions": 0, "orders": 0,
                                    "identity_verified": True, "fresh": True}
                              for role in ("PROP", "PERSONAL")}}
        path.write_text(json.dumps(value))
        self.deploy.evidence = path
        with self.deploy.journal.lock():
            self.deploy.journal.begin("staged")
            self.deploy.journal.complete("staged")
        self.deploy.live = True
        with patch.object(self.deploy, "safety"), patch("linux_mt5.ops.coordinated.time.time",
                return_value=200), patch("linux_mt5.ops.coordinated.pwd.getpwnam",
                return_value=Mock(pw_uid=1000)), patch.object(self.deploy, "command") as command:
            with self.assertRaisesRegex(ValueError, "EXPOSURE_EVIDENCE_EXPIRED"):
                self.deploy.advance(authorized=True)
            command.assert_not_called()
        self.assertIsNone(self.deploy.journal.read()["inflight"])
        self.assertFalse((self.deploy.run_workspace/"maintenance-evidence.json").exists())

    def test_maintenance_evidence_bound_to_boot_window_and_journal(self):
        proof = self.root/"exposure.json"
        proof.write_text(json.dumps({"schema": 1, "source_sha": SHA,
                                     "captured_at": 100,
                                     "accounts": {r: {"positions": 0, "orders": 0,
                                                      "identity_verified": True, "fresh": True}
                                                  for r in ("PROP", "PERSONAL")}}))
        self.deploy.evidence = proof
        with patch.object(self.deploy, "boot_id", return_value="11111111-2222-3333-4444-555555555555"), patch(
                "linux_mt5.ops.coordinated.time.time", return_value=120):
            sealed = self.deploy.seal_maintenance_evidence()
        self.assertEqual(sealed["schema"], 2)
        self.assertEqual(sealed["maintenance_started_at"], 120)
        from linux_mt5.ops.deployment_journal import write
        write(self.deploy.run_workspace/"maintenance-evidence.json", sealed)
        with self.deploy.journal.lock():
            for step in ("staged", "quiesced"):
                self.deploy.journal.begin(step)
                self.deploy.journal.complete(step)
        with patch.object(self.deploy, "boot_id", return_value=sealed["boot_id"]), patch(
                "linux_mt5.ops.coordinated.time.time", return_value=130):
            self.assertEqual(self.deploy.check_maintenance_evidence(), sealed)
        with patch.object(self.deploy, "boot_id", return_value="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"), patch(
                "linux_mt5.ops.coordinated.time.time", return_value=130):
            with self.assertRaisesRegex(ValueError, "MAINTENANCE_EVIDENCE_INVALID"):
                self.deploy.check_maintenance_evidence()
        with patch.object(self.deploy, "boot_id", return_value=sealed["boot_id"]), patch(
                "linux_mt5.ops.coordinated.time.time", return_value=120+86401):
            with self.assertRaisesRegex(ValueError, "MAINTENANCE_EVIDENCE_INVALID"):
                self.deploy.check_maintenance_evidence()

    def test_seal_rejects_invalid_exposure_and_preserves_journal(self):
        path = self.root/"bad-exposure.json"
        path.write_text(json.dumps({"schema": 1, "source_sha": SHA,
                                   "captured_at": 100,
                                   "accounts": {"PROP": {"positions": 0, "orders": 0,
                                                         "identity_verified": True, "fresh": True}}}))
        self.deploy.evidence = path
        with patch("linux_mt5.ops.coordinated.time.time", return_value=110):
            with self.assertRaisesRegex(ValueError, "BOTH_ACCOUNT_OBSERVATIONS_REQUIRED"):
                self.deploy.seal_maintenance_evidence()
        self.assertEqual(self.deploy.journal.read()["steps"], [])

    def test_snapshot_rejects_untrusted_app_enablement_link(self):
        units = self.root/"etc/systemd/system/multi-user.target.wants"
        units.mkdir(parents=True)
        (units/"linux-mt5-account-prop.service").symlink_to("/tmp/untrusted.service")
        with self.assertRaises((ValueError, FileNotFoundError)):
            self.deploy.snapshot()
        self.assertFalse(self.deploy.backup.exists())

    def test_health_never_claims_local_success_without_installed_files(self):
        state = self.deploy.health()
        self.assertFalse(state["local_checks_passed"])
        self.assertFalse(state["broker_verified"])
        self.assertEqual({"cli": False, "adapter": False, "units": False}, state["local_checks"])

    def test_health_checks_actual_source_and_detects_tampering(self):
        import shutil
        self.deploy.stage()
        for item in self.deploy.staging.rglob("*"):
            if item.is_file():
                live = self.root/item.relative_to(self.deploy.staging)
                live.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(item, live)
        release = self.root/"home/linux-mt5/.local/opt/linux-mt5/releases/approved"
        release.mkdir(parents=True)
        (release/".managed").touch()
        sources = list((SOURCE/"src/linux_mt5").rglob("*.py"))
        sources += [SOURCE/"src/linux_mt5/dashboard/assets"/name for name in ("index.html","app.css","light.css","themes.css","app.js")]
        sources += [SOURCE/x for x in ("trade", "mt5-admin", "mt5", "mt5-dashboard")]
        sources += [p for p in (SOURCE/"systemd").glob("linux-mt5-*") if p.suffix in (".service", ".timer")]
        for item in sources:
            dest = release/item.relative_to(SOURCE)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item, dest)
        (release.parent.parent/"current").symlink_to(release)
        report = self.deploy.health()
        self.assertTrue(report["local_checks_passed"])
        asset=release/"src/linux_mt5/dashboard/assets/app.js"
        asset.write_text("tampered")
        self.assertFalse(self.deploy.health()["local_checks"]["cli"])
        asset.write_bytes((SOURCE/asset.relative_to(release)).read_bytes())
        (release/"trade").write_text("tampered")
        self.assertFalse(self.deploy.health()["local_checks"]["cli"])
        (release/"trade").write_bytes((SOURCE/"trade").read_bytes())
        adapter = self.root/"usr/local/libexec/linux-mt5-accounts/manager.py"
        adapter.write_text("tampered")
        self.assertFalse(self.deploy.health()["local_checks"]["adapter"])
        adapter.write_bytes((self.deploy.staging/"usr/local/libexec/linux-mt5-accounts/manager.py").read_bytes())
        unit = self.root/"home/linux-mt5/.config/systemd/user/linux-mt5-monitor.service"
        unit.write_text("tampered")
        self.assertFalse(self.deploy.health()["local_checks"]["units"])

    def test_units_fail_closed_when_user_systemd_bus_unavailable(self):
        from unittest.mock import Mock
        for _ in range(5):
            self.deploy.advance(authorized=True)
        self.assertEqual("units_installed", self.deploy.journal.next())
        self.deploy.live = True
        with patch.object(self.deploy, "safety"), patch.object(self.deploy, "command") as command, patch(
                "linux_mt5.ops.coordinated.pwd.getpwnam", return_value=Mock(pw_uid=1000)), patch(
                "linux_mt5.ops.coordinated.subprocess.run", return_value=Mock(returncode=1)):
            with self.assertRaisesRegex(ValueError, "USER_SYSTEMD_BUS_UNAVAILABLE"):
                self.deploy.advance(authorized=True)
            command.assert_not_called()
        self.assertEqual("units_installed", self.deploy.recovery()["inflight"])

    def test_user_commands_bind_explicit_runtime_bus(self):
        args = self.deploy.user_exec("mt5-admin", "units")
        self.assertIn("XDG_RUNTIME_DIR=/run/user/1000", args)
        self.assertIn("DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus", args)
        self.assertEqual(args[-2:], ("mt5-admin", "units"))
        self.assertEqual(self.deploy.user_systemctl("show-environment")[-3:],
                         ("systemctl", "--user", "show-environment"))

    def test_rollback_allows_reviewed_time_files_only_as_a_pair(self):
        from unittest.mock import patch
        from linux_mt5.ops.coordinated import (
            PRE_OPTIONAL_ATTEST_FILES, fingerprint, rollback_code_compatible,
        )
        prior = self.root/'prior'
        required = (*PRE_OPTIONAL_ATTEST_FILES, 'src/linux_mt5/bridge/desired_state.py')
        legacy = {}
        for name in required:
            target = prior/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((SOURCE/name).read_bytes())
            if name in PRE_OPTIONAL_ATTEST_FILES:
                target.write_text('reviewed prior ' + name)
                legacy[name] = fingerprint(target)
        with patch('linux_mt5.ops.coordinated.PRE_OPTIONAL_ATTEST_FILES', legacy):
            self.assertTrue(rollback_code_compatible(prior, SOURCE, required))
            changed = required[0]
            (prior/changed).write_bytes((SOURCE/changed).read_bytes())
            self.assertFalse(rollback_code_compatible(prior, SOURCE, required))
            (prior/changed).write_text('reviewed prior ' + changed)
            (prior/required[-1]).write_text('unexpected change')
            self.assertFalse(rollback_code_compatible(prior, SOURCE, required))

    def test_incompatible_rc9_rollback_is_blocked(self):
        self.deploy.stage()
        self.deploy.snapshot()
        previous = self.root/"home/linux-mt5/.local/opt/linux-mt5/releases/rc9"
        previous.mkdir(parents=True)
        (previous/".managed").touch()
        (previous.parent.parent/"previous").symlink_to(previous)
        for step in ("staged", "quiesced", "backed_up", "cli_installed",
                     "adapter_installed", "units_installed", "migrated", "verified", "complete"):
            with self.deploy.journal.lock():
                self.deploy.journal.begin(step)
                self.deploy.journal.complete(step)
        with self.assertRaisesRegex(ValueError, "ROLLBACK_SAFETY_GATES_INCOMPATIBLE"):
            self.deploy.rollback(authorized=True)

    def test_watchdog_not_found_requires_successful_systemd_query(self):
        from unittest.mock import Mock
        absent = Mock(returncode=0, stdout="LoadState=not-found\\nActiveState=inactive\\n")
        absent.stdout = "LoadState=not-found\nActiveState=inactive\n"
        with patch("linux_mt5.ops.coordinated.subprocess.run", return_value=absent):
            self.assertEqual(self.deploy.unit_status("systemctl", "show", optional_timer=True), "absent")
            with self.assertRaisesRegex(ValueError, "SERVICE_STATE_UNVERIFIED"):
                self.deploy.unit_status("systemctl", "show")
        for code, output in ((1, "LoadState=not-found\nActiveState=inactive\n"),
                             (0, "LoadState=not-found\nActiveState=active\n"),
                             (0, "LoadState=error\nActiveState=inactive\n"),
                             (0, "ActiveState=inactive\n"),
                             (0, "LoadState=loaded\nActiveState=unknown\n")):
            with self.subTest(code=code, output=output):
                with patch("linux_mt5.ops.coordinated.subprocess.run",
                           return_value=Mock(returncode=code, stdout=output)):
                    with self.assertRaisesRegex(ValueError, "SERVICE_STATE_UNVERIFIED"):
                        self.deploy.unit_status("systemctl", "show", optional_timer=True)

    def test_quiesce_skips_verified_absent_watchdog_but_stops_loaded_active(self):
        from unittest.mock import Mock
        from linux_mt5.ops.deployment_journal import write
        with self.deploy.journal.lock():
            self.deploy.journal.begin("staged")
            self.deploy.journal.complete("staged")
        self.deploy.live = True
        with patch.object(self.deploy, "safety"), patch.object(self.deploy, "seal_maintenance_evidence",
                return_value={"schema": 2}) as seal, patch.object(
                self.deploy, "watchdog_state", side_effect=["absent", "active"]) as watch, patch.object(
                self.deploy, "command", return_value={"completed": True}) as command, patch(
                "linux_mt5.ops.coordinated.pwd.getpwnam", return_value=Mock(pw_uid=1000)):
            result = self.deploy.advance(authorized=True)
        self.assertEqual(result["step"], "quiesced")
        self.assertEqual(result["result"]["watchdogs"], {"PROP": "absent", "PERSONAL": "active"})
        self.assertEqual(seal.call_count, 1)
        self.assertEqual(watch.call_count, 2)
        calls = [tuple(call.args) for call in command.call_args_list]
        self.assertFalse(any("linux-mt5-watchdog@PROP.timer" in str(c) for c in calls))
        self.assertTrue(any("linux-mt5-watchdog@PERSONAL.timer" in str(c) for c in calls))
        self.assertEqual(self.deploy.journal.read()["steps"], ["staged", "quiesced"])

    def test_bad_preflight_blocks_quiesce_before_journal_and_service_stop(self):
        for step in ("staged",):
            with self.deploy.journal.lock():
                self.deploy.journal.begin(step)
                self.deploy.journal.complete(step)
        # A stale/pre-existing backup must never result in an observer stop.
        self.deploy.backup.mkdir()
        self.deploy.live = True
        with patch.object(self.deploy, "safety"), patch.object(self.deploy, "command") as command, patch.object(
                self.deploy, "seal_maintenance_evidence") as seal:
            with self.assertRaisesRegex(ValueError, "BACKUP_EXISTS"):
                self.deploy.advance(authorized=True)
            command.assert_not_called()
            seal.assert_not_called()
        self.assertIsNone(self.deploy.journal.read()["inflight"])

    def test_absolute_systemd_template_and_unit_targets_trusted_only_inside_unit_root(self):
        units = self.root/"home/linux-mt5/.config/systemd/user"
        units.mkdir(parents=True, exist_ok=True)
        for template in ("linux-mt5-terminal@.service", "linux-mt5-watchdog@.timer",
                         "linux-mt5-monitor.service"):
            (units/template).write_text("trusted")
        terminal = units/"default.target.wants"
        timers = units/"timers.target.wants"
        terminal.mkdir()
        timers.mkdir()
        links = [(terminal/"linux-mt5-terminal@PROP.service", units/"linux-mt5-terminal@.service"),
                 (terminal/"linux-mt5-terminal@PERSONAL.service", units/"linux-mt5-terminal@.service"),
                 (timers/"linux-mt5-watchdog@PROP.timer", units/"linux-mt5-watchdog@.timer"),
                 (timers/"linux-mt5-watchdog@PERSONAL.timer", units/"linux-mt5-watchdog@.timer"),
                 (terminal/"linux-mt5-monitor.service", units/"linux-mt5-monitor.service")]
        for link, destination in links:
            link.symlink_to(destination)
        (terminal/"other.service").symlink_to("/etc/untrusted.service")
        self.deploy.snapshot()
        manifest = json.loads((self.deploy.backup/"manifest.json").read_text())
        for link, destination in links:
            self.assertEqual(manifest["enablement_links"][str(link.relative_to(self.root))],
                             str(destination))
            self.assertTrue(link.is_symlink())

    def test_absolute_systemd_target_outside_root_or_chained_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base/"linux-mt5-terminal@.service").write_text("trusted")
            target = base/"default.target.wants"
            target.mkdir()
            link = target/"linux-mt5-terminal@PROP.service"
            for destination in (Path("/etc/systemd/system/linux-mt5-terminal@.service"),
                                base/"../other/linux-mt5-terminal@.service"):
                with self.subTest(destination=destination):
                    link.symlink_to(destination)
                    with self.assertRaisesRegex(ValueError, "BACKUP_SYMLINK_REJECTED"):
                        self.deploy.systemd_enablement_target(link, base)
                    link.unlink()
            (base/"linux-mt5-terminal@.service").unlink()
            (base/"linux-mt5-terminal@.service").symlink_to("/etc/passwd")
            link.symlink_to(base/"linux-mt5-terminal@.service")
            with self.assertRaisesRegex(ValueError, "BACKUP_SYMLINK_REJECTED"):
                self.deploy.systemd_enablement_target(link, base)

    def test_legacy_rc9_receipt_inventory_and_migration_never_adopt(self):
        import sqlite3
        from linux_mt5.ops.deployment_policy import legacy_receipt_inventory
        ledger = self.root/"home/linux-mt5/.local/state/linux-mt5/broker/simulator.sqlite"
        legacy = {"phase": "running", "pid": 99, "runtime": "wine-rc9",
                  "identity": {"pid": 99, "created": "1000"}}
        with sqlite3.connect(ledger) as db:
            db.execute("CREATE TABLE terminal_processes(path TEXT PRIMARY KEY,record TEXT NOT NULL)")
            db.execute("INSERT INTO terminal_processes VALUES(?, ?)",
                       ("C:\\\\Legacy\\\\terminal64.exe", json.dumps(legacy)))
        self.assertEqual(legacy_receipt_inventory(ledger)["legacy"], 1)
        self.assertTrue(self.deploy.plan()["legacy_terminal_receipts"][
                        "home/linux-mt5/.local/state/linux-mt5/broker/simulator.sqlite"][
                        "requires_explicit_review"])
        self.assertEqual(safe_migration(ledger), 1)
        self.assertEqual(safe_migration(ledger), 0)
        with sqlite3.connect(ledger) as db:
            self.assertEqual(json.loads(db.execute(
                "SELECT record FROM terminal_processes").fetchone()[0]), legacy)
            desired = json.loads(db.execute(
                "SELECT value FROM states WHERE key LIKE 'terminal-desired:%'").fetchone()[0])
            self.assertFalse(desired["desired_running"])
            self.assertFalse(desired["autostart"])
        self.assertNotIn("boot_id", legacy)
        self.assertNotIn("runtime_uid", legacy)

    def test_interrupted_migration_confirms_only_with_original_receipts(self):
        import sqlite3
        ledger = self.root/"home/linux-mt5/.local/state/linux-mt5/broker/simulator.sqlite"
        record = {"phase": "running", "pid": 77}
        with sqlite3.connect(ledger) as db:
            db.execute("CREATE TABLE terminal_processes(path TEXT PRIMARY KEY,record TEXT NOT NULL)")
            db.execute("INSERT INTO terminal_processes VALUES(?, ?)",
                       ("C:\\\\Legacy\\\\terminal64.exe", json.dumps(record)))
        self.deploy.snapshot()
        safe_migration(ledger)
        with self.deploy.journal.lock():
            for step in ("staged", "quiesced", "backed_up", "cli_installed",
                         "adapter_installed", "units_installed"):
                self.deploy.journal.begin(step)
                self.deploy.journal.complete(step)
            self.deploy.journal.begin("migrated")
        with sqlite3.connect(ledger) as db:
            db.execute("UPDATE terminal_processes SET record=?",
                       (json.dumps({"phase": "running", "pid": 88}),))
        with self.assertRaisesRegex(ValueError, "MIGRATION_RECEIPTS_CHANGED"):
            self.deploy.recovery(confirm_verified=True, authorized=True)
        self.assertEqual(self.deploy.recovery()["inflight"], "migrated")
        with sqlite3.connect(ledger) as db:
            db.execute("UPDATE terminal_processes SET record=?", (json.dumps(record),))
        result = self.deploy.recovery(confirm_verified=True, authorized=True)
        self.assertEqual(result["verified_stage"], "migrated")
        self.assertFalse(result["continued_automatically"])

    def test_rollback_requires_complete_verified_backup(self):
        with self.assertRaisesRegex(ValueError,"EXPLICIT"):
            self.deploy.rollback()
        with self.assertRaisesRegex(ValueError,"INCOMPLETE"):
            self.deploy.rollback(authorized=True)

    def test_sequential_deployment_seals_run_evidence_recovers_and_preserves_legacy_bytes(self):
        old_sha = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        new_sha = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
        legacy = self.deploy.workspace
        legacy.mkdir(parents=True, exist_ok=True)
        old_journal = legacy/"journal.json"
        old_journal.write_text(json.dumps({
            "schema": 1, "source_sha": old_sha, "steps": [
                "staged", "quiesced", "backed_up", "cli_installed",
                "adapter_installed", "units_installed", "migrated",
                "verified", "complete"], "inflight": None}))
        old_seal = legacy/"maintenance-evidence.json"
        old_seal.write_bytes(b'{"legacy":"sealed-evidence"}\\n')
        old_manifest = legacy/"installed-manifest.json"
        old_manifest.write_bytes(b'{"schema":1,"source_sha":"' + old_sha.encode() + b'"}\\n')
        old_backup = legacy/"backup"
        old_backup.mkdir()
        old_backup_manifest = old_backup/"manifest.json"
        old_backup_manifest.write_bytes(b'{"schema":1,"files":{"old":"unchanged"}}\\n')
        old_backup_file = old_backup/"retained.bin"
        old_backup_file.write_bytes(b"previous-backup-bytes\\x00\\xff")
        protected = (old_journal, old_seal, old_manifest, old_backup_manifest, old_backup_file)
        snapshots = {path: path.read_bytes() for path in protected}

        deploy = Coordinator(SOURCE, new_sha, self.root)
        sealed = {
            "schema": 2, "source_sha": new_sha,
            "boot_id": "11111111-2222-3333-4444-555555555555",
            "maintenance_started_at": 120, "captured_at": 100,
            "evidence_sha256": "c" * 64,
            "window": "quiesced", "journal_step": "quiesced"
        }
        original_complete = deploy.journal.complete

        def fail_final_complete(step):
            if step == "complete":
                raise OSError("simulated interruption after manifest fsync")
            return original_complete(step)

        def seal_then_return_offline():
            deploy.live = False
            return sealed

        with patch.object(deploy, "safety"), patch.object(
                deploy, "seal_maintenance_evidence", side_effect=seal_then_return_offline), patch.object(
                deploy, "boot_id", return_value=sealed["boot_id"]), patch(
                "linux_mt5.ops.coordinated.time.time", return_value=130), patch.object(
                deploy.journal, "complete", side_effect=fail_final_complete):
            deploy.live = False
            completed = []
            for expected in ("staged", "quiesced", "backed_up", "cli_installed",
                             "adapter_installed", "units_installed", "migrated", "verified"):
                if expected == "quiesced":
                    deploy.live = True
                result = deploy.advance(authorized=True)
                completed.append(result["step"])
            self.assertEqual(["staged", "quiesced", "backed_up", "cli_installed",
                              "adapter_installed", "units_installed", "migrated", "verified"], completed)
            with self.assertRaisesRegex(OSError, "simulated interruption"):
                deploy.advance(authorized=True)

        self.assertEqual(sealed, json.loads(
            (deploy.run_workspace/"maintenance-evidence.json").read_text()))
        with patch.object(deploy, "boot_id", return_value=sealed["boot_id"]), patch(
                "linux_mt5.ops.coordinated.time.time", return_value=130):
            self.assertEqual(sealed, deploy.check_maintenance_evidence())
        self.assertTrue((deploy.run_workspace/"installed-manifest.json").is_file())
        self.assertEqual(new_sha, json.loads(
            (deploy.run_workspace/"installed-manifest.json").read_text())["source_sha"])
        self.assertEqual("complete", deploy.recovery()["inflight"])
        recovered = deploy.recovery(confirm_verified=True, authorized=True)
        self.assertEqual("complete", recovered["verified_stage"])
        self.assertIsNone(deploy.recovery()["inflight"])
        self.assertEqual(list(__import__(
            "linux_mt5.ops.deployment_journal", fromlist=["STEPS"]).STEPS),
            deploy.journal.read()["steps"])
        self.assertTrue(all(path.read_bytes() == value for path, value in snapshots.items()))


    def test_snapshot_preserves_shared_login_socket_enablement(self):
        base = self.root/"etc/systemd/system"
        folder = base/"sockets.target.wants"
        folder.mkdir(parents=True)
        target = base/"linux-mt5-dashboard.socket"
        target.write_text("[Socket]\nListenStream=/run/example.socket\n")
        link = folder/target.name
        link.symlink_to(target)
        self.deploy.backup_preflight()
        self.deploy.snapshot()
        manifest = json.loads((self.deploy.backup/"manifest.json").read_text())
        self.assertEqual(manifest["enablement_links"][str(link.relative_to(self.root))], str(target))
        self.assertIn(str(target.relative_to(self.root)), manifest["files"])
        self.assertEqual(link.readlink(), target)
        self.assertEqual((self.deploy.backup/target.relative_to(self.root)).read_bytes(), target.read_bytes())
