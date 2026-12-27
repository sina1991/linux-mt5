"""Read-only, step-specific owner checks for the pinned Linux-MT5 upgrade."""
import argparse
import concurrent.futures
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import tomllib

SHA = "c46dd87fcfdf0699dd61b5c4df9cf742bd16417c"
SOURCE = Path("/opt/linux-mt5/review-" + SHA)
ROLES = ("PROP", "PERSONAL")
STEPS = {"1": 0, "2.1": 0, "2.2": 0, "2.3": 0, "2.4": 0, "2.5": 0,
         "3.1": 1, "3.2": 2, "4": 3, "5.1": 4, "5.2": 5, "5.3": 6,
         "6.1": 7, "6.2": 8, "6.3": 9, "7.1": 9, "7.2": 9, "7": 9,
         "8": 9, "9": 9, "10": 9}
GATES = ("time_manager", "time_policy", "terminal_policy", "desired_state",
         "settings", "watchdog", "worker", "executor")


class Blocked(Exception):
    pass


def check(ok, code):
    if not ok:
        raise Blocked(code)


def command(*args):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=25, text=True, check=True)
    return result.stdout.strip()


def trusted(path, directory=False):
    for p in (path, *path.parents):
        info = p.lstat()
        check(not p.is_symlink() and info.st_uid == 0 and not info.st_mode & 0o022,
              "UNTRUSTED_PATH")
    check(path.is_dir() if directory else path.is_file(), "SOURCE_FILE_INVALID")


def coordinator():
    check(os.geteuid() == 0, "ROOT_REQUIRED")
    trusted(SOURCE, True)
    trusted(SOURCE / ".git", True)
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    git = ("/usr/bin/git", "-C", str(SOURCE))
    check(command(*git, "rev-parse", "HEAD") == SHA, "SOURCE_SHA_MISMATCH")
    check(not command(*git, "status", "--porcelain"), "REVIEW_SOURCE_NOT_CLEAN")
    for folder in ("src", "deploy/accounts"):
        trusted(SOURCE / folder, True)
        for p in (SOURCE / folder).rglob("*"):
            trusted(p, p.is_dir())
    sys.path.insert(0, str(SOURCE / "src"))
    from linux_mt5.ops.coordinated import Coordinator
    return Coordinator(SOURCE, SHA)


def journal(runner, step):
    state = runner.recovery()
    check(state["inflight"] is None, "INFLIGHT_REVIEW_NO_REPLAY")
    check(not state["rolled_back"], "ROLLBACK_REVIEW")
    print("journal_steps=" + str(len(state["completed"])), "expected=" + str(STEPS[step]))
    check(len(state["completed"]) == STEPS[step], "STEP_JOURNAL_MISMATCH")
    return state


def local(runner):
    runner.profile_execution_idle()
    plan = runner.plan()
    check(plan["read_only"] is True and not plan["fresh_install"] and
          (runner.state / "broker/simulator.sqlite") in runner.ledgers() and
          all(v["local_idle"] is True for v in plan["ledgers"].values()), "LEDGER_REVIEW")
    check(not any(v["requires_explicit_review"] for v in plan["legacy_terminal_receipts"].values()),
          "TERMINAL_RECEIPT_REVIEW")
    for role in ROLES:
        entry = plan["roles"][role]
        check(entry["profile_present"] and entry["encrypted_credential_present"],
              role + "_PROFILE_OR_CREDENTIAL_MISSING")
    print("profiles=PASS ledger=PASS execution=IDLE")


def unit(runner, name, user=False):
    args = ("show", "--property=LoadState,ActiveState,SubState,UnitFileState,Result,"
            "NeedDaemonReload,DropInPaths,FragmentPath", name)
    raw = command(*(runner.user_systemctl(*args) if user else ("systemctl", *args)))
    data = dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)
    check(data.get("LoadState") == "loaded" and data.get("ActiveState") in
          ("inactive", "failed", "active", "activating", "deactivating"),
          name + "_STATE_UNVERIFIED")
    return data


def services(runner, step):
    for name in ("paper", "monitor", "pair-watch"):
        check(unit(runner, "linux-mt5-" + name + ".service", True)["ActiveState"] == "inactive",
              name + "_WRITER_ACTIVE")
    for role in ROLES:
        prefix = "linux-mt5-"
        watch = prefix + "watchdog@" + role
        timer = unit(runner, watch + ".timer", True)
        worker = unit(runner, watch + ".service", True)
        obs = unit(runner, prefix + "account-" + role.lower() + ".service")
        wrapper = unit(runner, prefix + "terminal@" + role + ".service", True)
        start = unit(runner, prefix + "terminal-start-" + role + ".service")
        stop = unit(runner, prefix + "terminal-stop-" + role + ".service")
        print(role, "wrapper=" + wrapper["ActiveState"], "start=" + start["ActiveState"],
              "observer=" + obs["ActiveState"], "timer=" + timer["ActiveState"],
              "watchdog=" + worker["ActiveState"])
        check(stop["ActiveState"] == "inactive" and stop.get("NeedDaemonReload") == "no"
              and not stop.get("DropInPaths") and stop.get("FragmentPath") ==
              "/etc/systemd/system/linux-mt5-terminal-stop-" + role + ".service",
              role + "_STOP_HELPER_REVIEW")
        running = step in ("7", "8", "9", "10") or (step == "7.1" and role == "PROP") or step == "7.2"
        if step in ("7", "8", "9", "10"):
            check(timer["ActiveState"] == "active" and timer.get("UnitFileState") == "enabled"
                  and worker["ActiveState"] in ("inactive", "activating", "active")
                  and worker.get("Result") == "success", role + "_WATCHDOG_NOT_HEALTHY")
        elif step != "1":
            check(timer["ActiveState"] == worker["ActiveState"] == "inactive"
                  and timer.get("UnitFileState") == "enabled", role + "_WATCHDOG_NOT_PAUSED")
        if running:
            check(wrapper["ActiveState"] == start["ActiveState"] == "active"
                  and wrapper.get("SubState") == "exited" and start.get("SubState") == "running"
                  and wrapper.get("UnitFileState") == obs.get("UnitFileState") == "enabled",
                  role + "_START_NOT_HEALTHY")
        if running or step in ("1", "2.1", "2.2", "2.3"):
            check(obs["ActiveState"] == "active" and obs.get("SubState") == "running",
                  role + "_OBSERVER_NOT_RUNNING")
        else:
            check(obs["ActiveState"] == "inactive", role + "_OBSERVER_NOT_STOPPED")
            if step != "2.4":
                check(all(x["ActiveState"] in ("inactive", "failed") for x in (wrapper, start)),
                      role + "_TERMINAL_UNIT_ACTIVE")


def helpers(runner):
    import pwd
    import grp
    user = pwd.getpwnam(runner.user)
    spec = importlib.util.spec_from_file_location("renderer", runner.source / "deploy/accounts/install.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    wanted = {"profiles.py", "rpc_client.py", "credential_run.py", "persistent_service.py"}
    wanted.update("linux-mt5-terminal-stop-" + role + ".service" for role in ROLES)
    for path, content in mod.render(runner.user, grp.getgrgid(user.pw_gid).gr_name,
                                    user.pw_uid, str(runner.home), ":97"):
        if path.name in wanted:
            trusted(path)
            check(path.read_bytes() == content.encode(), "HELPER_MISMATCH_" + path.name)
            wanted.remove(path.name)
    check(not wanted, "HELPER_SET_INCOMPLETE")
    print("helpers=PASS")


def validate(role, p, reply, now):
    if reply.get("ok") is not True:
        reason = reply.get("error")
        known = ("TERMINAL_BUSY", "TERMINAL_STOPPED", "TERMINAL_NOT_READY",
                 "CONNECTION_UNVERIFIED", "EXPOSURE_UNVERIFIED", "IDENTITY_MISMATCH")
        raise Blocked(role + "_" + (reason if reason in known else "RPC_FAILED"))
    stamp = reply.get("observed_unix")
    check(reply.get("source") == "persistent_worker_live" and reply.get("stale") is False
          and type(stamp) in (float, int) and 0 <= now - stamp <= 5, role + "_STALE")
    obs = reply.get("identity", {})
    check(obs == reply.get("observed") and obs.get("verified") is True and
          obs.get("connected") is True and obs.get("account_id") == role and
          str(obs.get("login")) == p["login"] and obs.get("server") == p["server"] and
          obs.get("terminal") == p["terminal"] and type(obs.get("trade_mode")) is int
          and obs["trade_mode"] in (0, 1, 2), role + "_IDENTITY_UNVERIFIED")
    check(reply.get("terminal_ownership_verified") is True, role + "_OWNERSHIP_UNVERIFIED")
    check(obs.get("dry_run") is True and p["dry_run"] is True and p["enabled"] is True
          and reply.get("trading_authorized") is False, role + "_PROTECTION_UNVERIFIED")
    exp = reply.get("exposure", {})
    check(exp.get("state") == "exposure" and all(type(exp.get(k)) is int and exp[k] == 0
          for k in ("positions", "orders")), role + "_EXPOSURE_NOT_CLEAR")
    return p["login"], p["server"]


def live(roles):
    sys.path.insert(0, "/usr/local/libexec/linux-mt5-accounts")
    from profiles import profile, permitted
    from rpc_client import call

    def probe(role):
        start = time.monotonic()
        p = profile(role.lower())
        permitted(p)
        response = call(role.lower(), "exposure")
        return p, response, round(1000 * (time.monotonic() - start), 1)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(probe, roles))
    now = time.time()
    seen = set()
    for role, (p, reply, ms) in zip(roles, results):
        seen.add(validate(role, p, reply, now))
        print(role, "live=PASS identity=PASS managed=YES dry_run=ON trading=OFF positions=0 orders=0",
              "probe_ms=" + str(ms))
    check(len(seen) == len(roles), "DUPLICATE_ACCOUNT")


def rollback_gates(runner, installed):
    check(not (runner.state / "profile-local/simulator.sqlite").exists(),
          "PROFILE_LOCAL_LEDGER_REQUIRES_COMPATIBLE_ROLLBACK")
    base = runner.home / ".local/opt/linux-mt5"
    link = base / ("previous" if installed else "current")
    check(link.is_symlink() and link.resolve().parent == (base / "releases").resolve()
          and (link / ".managed").is_file(), "RELEASE_UNTRUSTED")
    for gate in GATES:
        rel = Path("src/linux_mt5/bridge") / (gate + ".py")
        check((link / rel).read_bytes() == (runner.source / rel).read_bytes(),
              "ROLLBACK_SAFETY_GATES_INCOMPATIBLE")
    print("rollback_files=8/8 rollback_execution=UNTESTED")


def staged(runner):
    import pwd
    import grp
    import tempfile
    from linux_mt5.ops.coordinated import render_isolated, fingerprint
    user = pwd.getpwnam(runner.user)
    path = runner.staging
    trusted(path, True)
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        target = Path(tmp)
        render_isolated(runner.source, target, user.pw_uid, grp.getgrgid(user.pw_gid).gr_name,
                        runner.home, ":97")
        expected = {p.relative_to(target) for p in target.rglob("*") if p.is_file()}
        actual = set()
        for p in path.rglob("*"):
            check(not p.is_symlink(), "STAGING_SYMLINK")
            if p.is_file():
                actual.add(p.relative_to(path))
        check(expected and actual == expected and all(
            fingerprint(path / p) == fingerprint(target / p) for p in expected),
            "STAGED_RENDER_MISMATCH")


def deployment(runner, count):
    if count == 0:
        check(not any(p.exists() or p.is_symlink() for p in (runner.staging, runner.backup)),
              "EXISTING_STAGE_OR_BACKUP")
        return
    staged(runner)
    if count >= 2:
        runner.check_maintenance_evidence()
    if count < 3:
        check(not runner.backup.exists() and not runner.backup.is_symlink(), "BACKUP_EXISTS")
    if count >= 3:
        trusted(runner.backup / "manifest.json")
        manifest = json.loads((runner.backup / "manifest.json").read_text())
        files = manifest["files"]
        required = {str(db.relative_to("/")) for db in runner.ledgers()}
        for role in ("prop", "personal"):
            required.update(("etc/linux-mt5/accounts/" + role + ".json",
                             "etc/linux-mt5/credentials/" + role + ".cred"))
        check(required.issubset(files), "BACKUP_INCOMPLETE")
        for rel in files:
            check(not Path(rel).is_absolute() and ".." not in Path(rel).parts,
                  "BACKUP_PATH_INVALID")
            path = runner.backup / rel
            check(path.resolve() == path and path.is_file(), "BACKUP_PATH_UNSAFE")
        # Only the read-only verification branches of the pinned implementation.
        # Never call recovery with confirm_verified, or the stage verifier that writes staging.
        runner._verify_interrupted("backed_up")
        print("backup_checksums=PASS")
    if count >= 4:
        health = runner.health()["local_checks"]
        for index, key in enumerate(("cli", "adapter", "units"), 4):
            if count >= index:
                check(health.get(key) is True, key + "_CONTENT_MISMATCH")
    if count >= 7:
        runner._verify_interrupted("migrated")
    if count >= 9:
        installed(runner)


def installed(runner):
    from linux_mt5.ops.coordinated import CHECKED_CODE, fingerprint
    runner._verify_interrupted("complete")
    data = json.loads((runner.run_workspace / "installed-manifest.json").read_text())
    check(data["fingerprints"] == {p: fingerprint(runner.source / p) for p in CHECKED_CODE}
          and data["application_version"] == version(runner)
          and runner.health()["local_checks_passed"], "INSTALLED_CONTENT_MISMATCH")
    print("installed_manifest=PASS")


def version(runner):
    return tomllib.loads((runner.source / "pyproject.toml").read_text())["project"]["version"]


def integration(runner):
    cli = str(runner.home / ".local/bin/mt5")
    def query(*args):
        return command(*runner.user_exec("env", "PYTHONDONTWRITEBYTECODE=1", cli, *args))
    check(query("--version") == version(runner), "CLI_VERSION_MISMATCH")
    clock = json.loads(query("time", "status", "--json"))
    check(clock.get("ok") is True, "CLOCK_UNVERIFIED")
    print("cli_version=PASS")
    reason = clock["data"].get("blocking_reason")
    if reason == "CLOCK_EVIDENCE_MISSING":
        print("clock=CLOCK_EVIDENCE_MISSING")
    check(clock["data"].get("clock_health") == "healthy" and reason is None, "CLOCK_BLOCKED")
    print("clock=HEALTHY")


def boot():
    return hashlib.sha256(Path("/proc/sys/kernel/random/boot_id").read_bytes()).hexdigest()[:16]


def evidence(runner):
    from linux_mt5.ops.deployment_policy import validate_exposure
    path = Path("/run/linux-mt5-approved-exposure.json")
    check(path.exists(), "INDEPENDENT_EXPOSURE_EVIDENCE_REQUIRED")
    trusted(path)
    check(path.stat().st_mode & 0o077 == 0 and path.stat().st_size <= 1048576,
          "EVIDENCE_UNTRUSTED")
    validate_exposure(json.loads(path.read_text()), runner.sha, time.time())
    print("evidence_format_and_age=PASS origin=OWNER_REVIEW")


def run(step, before, verify_evidence=False):
    check(not verify_evidence or step in ("2.3", "3.1"), "INVALID_EVIDENCE_STEP")
    runner = coordinator()
    state = journal(runner, step)
    count = STEPS[step]
    local(runner)
    services(runner, step)
    review = []
    if step in ("1", "2.2", "2.3", "7.1", "7.2", "7", "8", "9", "10"):
        helpers(runner)
        live(("PROP",) if step == "7.1" else ROLES)
    if step in ("1", "2.3") or (count >= 3 and step.split(".")[0] in ("4", "5", "6")):
        rollback_gates(runner, count >= 4)
    if verify_evidence:
        evidence(runner)
    if step == "2.3":
        review.append("INDEPENDENT_EVIDENCE_ROUTE_AND_EXTERNAL_WRITERS")
    if step == "2.4":
        review.append("OBSERVERS_OFF_VERIFY_INDEPENDENT_BROKER_ACCESS")
    if step == "2.5" or 1 <= count <= 8 or step == "6.3":
        import ntpath
        db = runner.state / "broker/simulator.sqlite"
        records = runner.plan()["ledgers"][str(db.relative_to("/"))]["legacy"]
        expected = {ntpath.normcase(r"C:\LinuxMT5" + "\\" + role + r"\terminal64.exe") for role in ROLES}
        check(expected.issubset({ntpath.normcase(path) for path in records})
              and all(x == "stopped" for x in records.values()), "STOP_RECEIPTS_UNVERIFIED")
        print("stopped_receipts=PASS")
        if step == "2.5":
            review.append("CONFIRM_EMPTY_PROCESS_INVENTORY_AND_FRESH_EVIDENCE")
    if count < 9 or step == "6.3":
        deployment(runner, count)
    else:
        installed(runner)
    if step == "3.1":
        review.append("FRESH_EVIDENCE_REQUIRED_AT_QUIESCE")
    if step in ("8", "9", "10"):
        current = boot()
        print("boot_hash=" + current)
        if step in ("9", "10"):
            check(before and re.fullmatch("[a-f0-9]{16}", before) and before != current,
                  "PREBOOT_REFERENCE_MISSING_OR_UNCHANGED")
            review.append("CONFIRM_AUTOMATIC_START_WITHOUT_MANUAL_INTERVENTION")
        print("manual=SHARED_LOGIN_DASHBOARD_HPR")
        review.append("WEB_SESSION_AND_HPR")
        if step == "10":
            review.append("EXACT_SHA_CI_DOCUMENTATION_AND_OWNER_ACCEPTANCE")
        web = unit(runner, "linux-mt5-dashboard.socket")
        check(web["ActiveState"] == "active" and web.get("SubState") == "listening"
              and web.get("UnitFileState") == "enabled", "DASHBOARD_SOCKET_UNAVAILABLE")
        print("dashboard_socket=PASS")
        integration(runner)
    check(runner.recovery() == state, "JOURNAL_CHANGED")
    for item in review:
        print("REVIEW=" + item)
    return 3 if review else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("step", choices=STEPS)
    parser.add_argument("--before", help="16 character pre-reboot fingerprint from step 8")
    parser.add_argument("--evidence", action="store_true", help="check the fixed private evidence file")
    args = parser.parse_args()
    print("UTC=" + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
          "step=" + args.step, "target=" + SHA)
    try:
        rc = run(args.step, args.before, args.evidence)
    except Blocked as error:
        print("code=" + str(error))
        rc = 2
    except Exception as error:
        from_code = str(error)
        # Match only known, static project diagnostics. Never echo RPC, paths or exceptions.
        allowed = {"EXPOSURE_EVIDENCE_EXPIRED", "EXPOSURE_EVIDENCE_INVALID",
                   "BOTH_ACCOUNT_OBSERVATIONS_REQUIRED", "EXPOSURE_NOT_CLEAR_PROP",
                   "EXPOSURE_NOT_CLEAR_PERSONAL", "LEDGER_UNAVAILABLE", "LEDGER_CORRUPT", "LEDGER_VERSION_UNSUPPORTED",
                   "LEDGER_SCHEMA_UNKNOWN", "POSITION_NOT_CLOSED", "REQUEST_UNRESOLVED",
                   "BROKER_REQUEST_UNRESOLVED", "BROKER_JOB_UNRESOLVED", "PROFILE_BROKER_RESERVED",
                   "LOCAL_EXPOSURE_UNRESOLVED", "PAIR_RESERVED", "CHAIN_PENDING",
                   "TERMINAL_RECEIPT_UNRESOLVED", "PROFILE_EXECUTION_HELD", "PROFILE_EXECUTION_REVIEW",
                   "SOURCE_DIRTY", "MAINTENANCE_EVIDENCE_INVALID", "MAINTENANCE_EVIDENCE_MISSING",
                   "JOURNAL_MISMATCH", "LEGACY_DEPLOYMENT_REVIEW_REQUIRED", "MIGRATION_RECEIPTS_CHANGED",
                   "MIGRATION_MISSING_DESIRED_STATE", "BACKUP_CHECKSUM_MISMATCH", "ENABLEMENT_LINK_CHANGED",
                   "INSTALLED_MANIFEST_MISMATCH"}
        print("code=" + (from_code if from_code in allowed else "CHECK_FAILED_" + type(error).__name__))
        rc = 2
    print("RESULT=" + {0: "PASS", 2: "BLOCKED", 3: "REVIEW"}[rc], "authorization=NONE")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
