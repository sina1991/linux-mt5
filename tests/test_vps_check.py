"""Offline VPS step checks with synthetic observations and no service actions."""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import json
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("vps_check", ROOT / "scripts/vps_check.py")
v = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(v)


def reply(role="PROP"):
    p = dict(login=role, server="private", terminal=role, dry_run=True, enabled=True)
    identity = dict(p, account_id=role, connected=True, verified=True, trade_mode=0)
    return p, dict(ok=True, observed=identity, identity=identity, observed_unix=100,
                   terminal_ownership_verified=True, source="persistent_worker_live", stale=False,
                   trading_authorized=False, exposure=dict(state="exposure", positions=0, orders=0))


class OwnerTests(unittest.TestCase):
    def test_exact_freshness_boundary(self):
        for role in v.ROLES:
            p, row = reply(role)
            self.assertEqual(v.validate(role, p, row, 105), (role, "private"))
            for now in (99, 105.001, float("nan")):
                with self.assertRaises(v.Blocked):
                    v.validate(role, p, row, now)

    def test_exposure_types_and_protection(self):
        for key in ("positions", "orders"):
            for value in (1, -1, True, False, None, "0"):
                p, row = reply()
                row["exposure"][key] = value
                with self.assertRaises(v.Blocked):
                    v.validate("PROP", p, row, 101)
        for key, value in (("source", "cached_snapshot"), ("stale", True),
                           ("terminal_ownership_verified", False), ("trading_authorized", True)):
            p, row = reply()
            row[key] = value
            with self.assertRaises(v.Blocked):
                v.validate("PROP", p, row, 101)

    def test_identity_failures(self):
        for key, value in (("login", "bad"), ("server", "bad"), ("terminal", "bad"),
                           ("connected", False), ("verified", False), ("trade_mode", True),
                           ("dry_run", False), ("account_id", "PERSONAL")):
            p, row = reply()
            row["identity"][key] = value
            with self.assertRaises(v.Blocked):
                v.validate("PROP", p, row, 101)

    def test_no_raw_output(self):
        for exc in (RuntimeError("private account"), ValueError("private account")):
            with patch.object(sys, "argv", ["check", "2.2"]), patch.object(v, "run", side_effect=exc):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(v.main(), 2)
                self.assertNotIn("private", out.getvalue())
                self.assertIn("BLOCKED", out.getvalue())

    def test_journal_no_replay(self):
        runner = Mock()
        for inflight, rollback, completed in (("rollback", False, []), (None, True, []),
                                               ("staged", False, []), (None, False, ["staged"])):
            runner.recovery.return_value = dict(inflight=inflight, rolled_back=rollback, completed=completed)
            with self.assertRaises(v.Blocked):
                v.journal(runner, "2.2")

    def test_real_policy_evidence(self):
        from linux_mt5.ops.deployment_policy import validate_exposure
        data = dict(schema=1, captured_at=100, source_sha=v.SHA, accounts={
            role: dict(positions=0, orders=0, identity_verified=True, fresh=True) for role in v.ROLES})
        self.assertTrue(validate_exposure(data, v.SHA, 160))
        for now in (99, 160.001):
            with self.assertRaisesRegex(ValueError, "EXPOSURE_EVIDENCE_EXPIRED"):
                validate_exposure(data, v.SHA, now)
        del data["accounts"]["PROP"]
        with self.assertRaisesRegex(ValueError, "BOTH_ACCOUNT_OBSERVATIONS_REQUIRED"):
            validate_exposure(data, v.SHA, 101)

    def test_paused_watchdog_and_failed_personal(self):
        def fake(runner, name, user=False):
            row = dict(ActiveState="inactive", UnitFileState="enabled", NeedDaemonReload="no",
                       FragmentPath="/etc/systemd/system/" + name)
            if "account-" in name:
                row.update(ActiveState="active", SubState="running")
            if "terminal@PERSONAL" in name:
                row.update(ActiveState="failed")
            return row
        with patch.object(v, "unit", side_effect=fake):
            v.services(None, "2.2")
            with self.assertRaises(v.Blocked):
                v.services(None, "7")

    def test_coverage_and_no_live_calls_during_upgrade(self):
        self.assertEqual(set(v.STEPS.values()), set(range(10)))
        self.assertEqual({int(s.split(".")[0]) for s in v.STEPS}, set(range(1, 11)))
        for step, count in v.STEPS.items():
            runner = Mock()
            runner.recovery.return_value = dict(completed=list(range(count)), inflight=None, rolled_back=False)
            runner.state = Path("/state")
            receipts = {rf"C:\LinuxMT5\{r}\terminal64.exe": "stopped" for r in v.ROLES}
            runner.plan.return_value = {"ledgers": {"state/broker/simulator.sqlite": {"legacy": receipts}}}
            with contextlib.ExitStack() as stack:
                stack.enter_context(patch.object(v, "coordinator", return_value=runner))
                stack.enter_context(patch.object(v, "boot", return_value="b" * 16))
                stack.enter_context(patch.object(v, "unit", return_value=dict(
                    ActiveState="active", SubState="listening", UnitFileState="enabled")))
                mocks = {name: stack.enter_context(patch.object(v, name)) for name in
                         ("services", "helpers", "local", "live", "deployment", "installed",
                          "rollback_gates", "integration")}
                with contextlib.redirect_stdout(io.StringIO()):
                    result = v.run(step, "a" * 16)
                    if step in ("9", "10"):
                        with self.assertRaises(v.Blocked):
                            v.run(step, "b" * 16)
                if step in ("2.3", "2.4", "2.5", "3.1", "8", "9", "10"):
                    self.assertEqual(result, 3)
                else:
                    self.assertEqual(result, 0)
                if step in ("2.4", "2.5") or step[0] in "3456":
                    mocks["live"].assert_not_called()
                runner.advance.assert_not_called()
                runner.rollback.assert_not_called()

    def test_backup_manifest_must_cover_both_roles(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(v, "trusted"), patch.object(v, "staged"):
            runner = Mock(backup=Path(tmp))
            runner.ledgers.return_value = [Path("/state/broker/simulator.sqlite")]
            manifest = runner.backup / "manifest.json"
            files = {"state/broker/simulator.sqlite": "digest"}
            manifest.write_text(json.dumps({"schema": 1, "files": files}))
            with self.assertRaisesRegex(v.Blocked, "BACKUP_INCOMPLETE"):
                v.deployment(runner, 3)
            for role in ("prop", "personal"):
                files["etc/linux-mt5/accounts/" + role + ".json"] = "digest"
                files["etc/linux-mt5/credentials/" + role + ".cred"] = "digest"
            files["../outside"] = "digest"
            for rel in list(files)[:-1]:
                dest = runner.backup / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.touch()
            manifest.write_text(json.dumps({"schema": 1, "files": files}))
            with self.assertRaisesRegex(v.Blocked, "BACKUP_PATH_INVALID"):
                v.deployment(runner, 3)
            runner._verify_interrupted.assert_not_called()
            del files["../outside"]
            manifest.write_text(json.dumps({"schema": 1, "files": files}))
            runner.health.return_value = {"local_checks": {"cli": True, "adapter": False}}
            with self.assertRaisesRegex(v.Blocked, "adapter_CONTENT_MISMATCH"):
                v.deployment(runner, 5)
            runner._verify_interrupted.assert_called_once_with("backed_up")

    def test_clock_missing_fails_closed(self):
        runner = Mock(home=Path("/home/test"))
        runner.user_exec.return_value = ["mt5"]
        with patch.object(v, "version", return_value="version"), patch.object(
            v, "command", side_effect=["version", json.dumps(dict(
                ok=True, data={"clock_health": "unknown", "blocking_reason": "CLOCK_EVIDENCE_MISSING"}))]):
            with self.assertRaisesRegex(v.Blocked, "CLOCK_BLOCKED"):
                v.integration(runner)

    def test_role_specific_rpc_codes_only(self):
        p, row = reply()
        row.update(ok=False, error="TERMINAL_BUSY")
        with self.assertRaisesRegex(v.Blocked, "PROP_TERMINAL_BUSY"):
            v.validate("PROP", p, row, 101)
        row.update(error="sensitive raw data")
        with self.assertRaisesRegex(v.Blocked, "^PROP_RPC_FAILED$"):
            v.validate("PROP", p, row, 101)


class ClipboardTests(unittest.TestCase):
    def test_bash_transport_and_replay(self):
        import base64
        import hashlib
        import os
        import subprocess
        import shutil
        if not sys.platform.startswith("linux") or not shutil.which("script"):
            self.skipTest("Linux tty required")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "report.sh"
            checker = root / "mt5-vps-check-7e209920.py"
            checker.write_text(f"""import sys, subprocess
for program in ("runuser", "systemctl"):
    subprocess.run([program, "--version"], check=True, capture_output=True)
print("UTC=sample step=2.3 target={v.SHA}")
print("private", file=sys.stderr)
print("RESULT=REVIEW authorization=NONE")
sys.exit(3)
""")
            checker.chmod(0o600)
            text = (ROOT / "scripts/vps_report.sh").read_text()
            self.assertIn(hashlib.sha256((ROOT / "scripts/vps_check.py").read_bytes()).hexdigest(), text)
            text = text.replace("/root/", tmp + "/").replace("$EUID == 0", "$EUID == " + str(os.getuid()))
            text = text.replace("== 0:", "== " + str(os.getuid()) + ":")
            text = text.replace(hashlib.sha256((ROOT / "scripts/vps_check.py").read_bytes()).hexdigest(),
                                hashlib.sha256(checker.read_bytes()).hexdigest())
            script.write_text(text.replace("/usr/bin/python3", sys.executable))
            result = subprocess.run(["bash", script, "2.3"], capture_output=True, check=True)
            last = root / "linux-mt5-reports/last.txt"
            self.assertEqual(last.read_bytes(), result.stdout)
            self.assertEqual(last.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(b"private", result.stdout + result.stderr)
            self.assertNotIn(b"\x1b", result.stdout)
            terminal = subprocess.check_output(["script", "-qec", f"bash {script} 2.3", "/dev/null"])
            payload = terminal.split(b"\x1b]52;c;")[1].split(b"\x07")[0]
            self.assertEqual(base64.b64decode(payload), result.stdout)
            checker.write_text("raise SystemExit(0)")
            for bad in ("2.3", "../bad", "last;true"):
                error = subprocess.run(["bash", script, bad], capture_output=True)
                self.assertNotEqual(error.returncode, 0)
                self.assertFalse(error.stdout)
            replay = subprocess.run(["bash", script, "last"], capture_output=True, check=True)
            self.assertEqual(replay.stdout, b"REPLAY=YES HISTORICAL_ONLY\n" + result.stdout)
            self.assertEqual(last.read_bytes(), result.stdout)

    def test_powershell_transport_with_mocks(self):
        import shutil
        import subprocess
        if not shutil.which("pwsh"):
            self.skipTest("PowerShell unavailable")
        code = r"""
$ErrorActionPreference = 'Stop'
. ./scripts/vps_report.ps1
function Clear-Host {}
function Set-Clipboard { param($Value, $ErrorAction) $script:clip = $Value }
function Get-Clipboard { param([switch]$Raw, $ErrorAction) $script:clip }
function ssh.exe {
    $global:LASTEXITCODE = 0
    'UTC=sample step=2.3 target=c46dd87fcfdf0699dd61b5c4df9cf742bd16417c'
    if (-not $script:broken) { 'RESULT=REVIEW authorization=NONE' }
}
Copy-Mt5VpsReport 2.3
if ($script:clip -notmatch 'RESULT=REVIEW') { throw 'Copy failed' }
$script:broken = $true
$script:clip = 'before'
$rejected = $false
try { Copy-Mt5VpsReport 2.3 } catch {
    if ($_.Exception.Message -notmatch 'failed|Incomplete') { throw }
    $rejected = $true
}
if (-not $rejected) { throw 'Partial report accepted' }
if ($script:clip -ne 'before') { throw 'Partial output copied' }
Write-Output 'Partial report rejected and clipboard preserved'
exit 0
"""
        subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", code],
                       cwd=ROOT, timeout=30, check=True)
