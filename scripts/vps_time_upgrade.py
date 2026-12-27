"""Owner-run quiesce and backup for the pinned Time Manager candidate."""
from contextlib import redirect_stderr, redirect_stdout
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from linux_mt5.management.accounts import admin
from linux_mt5.ops.deployment_journal import Journal
from linux_mt5.ops.coordinated import Coordinator, STEPS, fingerprint

TARGET = "7344ce47c24e1a678b6ce0cb5e9cea76fdd7019d"
BASELINE = "10a665ec8d5af86f1a10eee951c5b1ecdf8c3ed6"
REPORTS = Path("/root/linux-mt5-reports")


def checkout(sha):
    return Coordinator(Path("/opt/linux-mt5")/("review-"+sha), sha)


def quiesce(candidate, installed, marker):
    check = runpy.run_path(str(candidate.source/"scripts/vps_check.py"))
    stop = runpy.run_path(str(candidate.source/"scripts/vps_stop.py"))
    maintenance = runpy.run_path(str(candidate.source/"scripts/vps_maintenance.py"))
    start = runpy.run_path(str(candidate.source/"scripts/vps_patch_start.py"))
    backup = runpy.run_path(str(candidate.source/"scripts/vps_backup.py"))
    ask = runpy.run_path(str(candidate.source/"scripts/vps_successor.py"))["ask"]
    roles = ("PROP", "PERSONAL")
    check["installed"](installed)
    check["local"](candidate)
    check["helpers"](installed)
    check["services"](installed, "1")
    checks = SimpleNamespace(**check)
    stop["runtime"].__globals__["subprocess"] = SimpleNamespace(
        run=start["read_status"], DEVNULL=subprocess.DEVNULL)
    for role in roles:
        grant = admin("dry-run", role.lower(), "show")
        if grant.get("entry_permission") is not False or grant.get("dry_run") is not True:
            raise ValueError("PROFILE_PERMISSION_UNVERIFIED")
        start["unit_guard"](checks, installed, role)
        start["cgroup"](checks, installed, role)

    if ask("Confirm independent device ready and all external writers paused. Type PAUSE: ") != "PAUSE":
        raise ValueError("OWNER_PAUSE_CANCELLED")
    check["live"](roles)
    for role in roles:
        if stop["inspect"](installed, role) != "running":
            raise ValueError("TERMINAL_NOT_MANAGED")
    backup["marker"](candidate, marker)
    maintenance["pause"](checks, installed)
    for role in ("PERSONAL", "PROP"):
        check["services"](installed, "2.4")
        if stop["inspect"](installed, role) != "running":
            raise ValueError("TERMINAL_NOT_MANAGED")
        wrapper, helper = start["names"](role)[:2]
        status = check["unit"](installed, wrapper, True)
        if status["ActiveState"] == "active":
            subprocess.run(installed.user_systemctl("stop", wrapper), capture_output=True,
                           stdin=subprocess.DEVNULL, check=True, timeout=420)
        elif status["ActiveState"] == "failed" and role == "PERSONAL":
            stop["stop"](installed, role)
        else:
            raise ValueError("TERMINAL_WRAPPER_REVIEW")
        if (stop["inspect"](installed, role) != "stopped"
                or check["unit"](installed, helper)["ActiveState"] != "inactive"):
            raise ValueError("TERMINAL_STOP_UNCONFIRMED")
    check["services"](installed, "2.5")
    for role in roles:
        if stop["inspect"](installed, role) != "stopped":
            raise ValueError("TERMINAL_STOP_UNCONFIRMED")
    return backup, ask


def quiesce_and_backup(target=TARGET, baseline_sha=BASELINE, marker=None):
    candidate = checkout(target)
    baseline = checkout(baseline_sha)
    state = candidate.journal.read()
    if state["steps"] or state["inflight"] or state.get("rolled_back"):
        raise ValueError("JOURNAL_NOT_EMPTY")
    if marker is None:
        archived = candidate.workspace/"rolled-back"/target/"journal.json"
        marker = "time-reinstall-pause" if archived.is_file() else "time-upgrade-pause"
    backup, ask = quiesce(candidate, baseline, marker)
    if candidate.advance(authorized=True).get("step") != "staged":
        raise ValueError("STAGE_UNCONFIRMED")
    candidate._verify_interrupted("staged")
    print("journal_steps=1/9", flush=True)

    evidence = backup["attestation"](target, ask)
    candidate.evidence = backup["save_evidence"](evidence)
    for step in ("quiesced", "backed_up"):
        if candidate.advance(authorized=True).get("step") != step:
            raise ValueError("BACKUP_STAGE_UNCONFIRMED")
        candidate._verify_interrupted(step)
    print("backup_verified=YES journal_steps=3/9 installation=NOT_STARTED")


def rollback_after_reboot(target=TARGET, baseline_sha=BASELINE, *, dashboard=False):
    candidate = checkout(target)
    baseline = checkout(baseline_sha)
    state = candidate.journal.read()
    if state["steps"] != list(STEPS) or state["inflight"] or state.get("rolled_back"):
        raise ValueError("ROLLBACK_JOURNAL_REVIEW")
    if os.path.lexists(candidate.state/"profile-local/simulator.sqlite"):
        raise ValueError("PROFILE_LOCAL_LEDGER_REQUIRES_COMPATIBLE_ROLLBACK")
    scripts = candidate.source/"scripts"
    check = runpy.run_path(str(scripts/"vps_check.py"))
    postboot = runpy.run_path(str(scripts/"vps_postboot.py"))
    record = "owner-final-activation/verified.json" if dashboard else "owner-activation-attempt/pre-reboot.json"
    saved = json.loads((candidate.run_workspace/record).read_text())
    if saved.get("source_sha") != target or not saved.get("boot_reference") or saved["boot_reference"] == check["boot"]():
        raise ValueError("FRESH_BOOT_UNVERIFIED")
    candidate._verify_interrupted("backed_up")
    files = json.loads((candidate.backup/"manifest.json").read_text())["files"]
    postboot["compare"](candidate, fingerprint, files, pwd.getpwnam(candidate.user).pw_uid)
    if json.loads((candidate.admin/"policy.json").read_text()).get("order_execution_authorized") is not False:
        raise ValueError("TRADING_POLICY_REVIEW")
    prefix = candidate.home/".local/opt/linux-mt5"
    link = prefix/"previous"
    if not link.is_symlink():
        raise ValueError("PREVIOUS_RELEASE_UNAVAILABLE")
    prior = link.resolve(strict=True)
    if prior.parent != (prefix/"releases").resolve() or not (prior/".managed").is_file():
        raise ValueError("PREVIOUS_RELEASE_UNTRUSTED")
    for path in (baseline.source/"src/linux_mt5").rglob("*.py"):
        old = prior/path.relative_to(baseline.source)
        if not old.is_file() or old.is_symlink() or fingerprint(path) != fingerprint(old):
            raise ValueError("PREVIOUS_RELEASE_CONTENT_MISMATCH")
    print("rollback_baseline=VERIFIED backup=PASS trading=OFF", flush=True)

    backup, ask = quiesce(candidate, candidate, "time-rollback-pause")
    evidence = backup["attestation"](target, ask)
    candidate.evidence = backup["save_evidence"](evidence)
    result = candidate.rollback(authorized=True, fresh_window=True)
    if result.get("rollback") != "completed" or not candidate.journal.read().get("rolled_back"):
        raise ValueError("ROLLBACK_RESULT_UNVERIFIED")
    check["installed"](baseline)
    postboot["compare"](candidate, fingerprint, files, pwd.getpwnam(candidate.user).pw_uid)
    print("rollback_verified=YES restored_sha=" + baseline_sha + " services_started=NO")


def restore_dashboard(sha):
    rollback_after_reboot(sha, TARGET, dashboard=True)
    subprocess.run(["systemctl", "try-restart", "linux-mt5-dashboard.service"],
                   check=True, capture_output=True, timeout=90)
    activate(True, sha, TARGET)


def activate(restored=False, target=TARGET, baseline_sha=BASELINE):
    candidate = checkout(target)
    installed = checkout(baseline_sha) if restored else candidate
    state = candidate.journal.read()
    if (state["steps"] != list(STEPS) or state["inflight"]
            or bool(state.get("rolled_back")) != restored):
        raise ValueError("ACTIVATION_JOURNAL_REVIEW")
    scripts = candidate.source/"scripts"
    check = SimpleNamespace(**runpy.run_path(str(scripts/"vps_check.py")))
    start = SimpleNamespace(**runpy.run_path(str(scripts/"vps_patch_start.py")))
    stop = SimpleNamespace(**runpy.run_path(str(scripts/"vps_stop.py")))
    postboot = SimpleNamespace(**runpy.run_path(str(scripts/"vps_postboot.py")))
    cont = SimpleNamespace(**runpy.run_path(str(scripts/"vps_start_continue.py")))
    diag = SimpleNamespace(**runpy.run_path(str(scripts/"vps_observer_diag.py")))
    check.unit = start.dashboard_unit_reader(check.unit)
    stop.runtime.__globals__["subprocess"] = SimpleNamespace(
        run=start.read_status, DEVNULL=subprocess.DEVNULL)
    roles = ("PROP", "PERSONAL")

    check.installed(installed)
    check.local(installed)
    check.services(installed, "2.5")
    files = json.loads((candidate.backup/"manifest.json").read_text())["files"]
    postboot.compare(candidate, fingerprint, files, pwd.getpwnam(candidate.user).pw_uid)
    if json.loads((candidate.admin/"policy.json").read_text()).get("order_execution_authorized") is not False:
        raise ValueError("TRADING_POLICY_REVIEW")
    for role in roles:
        grant = admin("dry-run", role.lower(), "show")
        if grant.get("entry_permission") is not False or grant.get("dry_run") is not True:
            raise ValueError("PROFILE_PERMISSION_UNVERIFIED")
        start.unit_guard(check, installed, role)
        start.status(stop, installed, role, False)
        start.delivery(role)

    name = "owner-restored-activation" if restored else "owner-final-activation"
    marker = candidate.run_workspace/name
    marker.mkdir(mode=0o700)
    identities = {}
    for role, step in zip(roles, ("7.1", "7.2")):
        wrapper, _, observer, _, _ = start.names(role)
        print(role, "terminal_start=REQUESTED", flush=True)
        start.command(installed, wrapper, True, 550)
        start.cgroup(check, installed, role)
        identities[role] = start.status(stop, installed, role, True)
        start.start_observer(cont, diag, check, installed, observer)
        check.services(installed, step)
        check.live(tuple(identities))
        for previous, identity in identities.items():
            if start.status(stop, installed, previous, True) != identity:
                raise ValueError("PROCESS_IDENTITY_CHANGED")

    before = {role: start.watchdog_snapshot(check, installed, role)[0] for role in roles}
    for role in roles:
        print(role, "watchdog_timer_start=REQUESTED", flush=True)
        start.command(installed, start.names(role)[3], True, 40)
    start.wait_watchdogs(check, installed, before)
    check.services(installed, "7")
    check.live(roles)
    for role, identity in identities.items():
        start.cgroup(check, installed, role)
        if start.status(stop, installed, role, True) != identity:
            raise ValueError("PROCESS_IDENTITY_CHANGED")
    postboot.compare(candidate, fingerprint, files, pwd.getpwnam(candidate.user).pw_uid)
    dash = check.unit(installed, "linux-mt5-dashboard.socket")
    if dash.get("ActiveState") != "active" or dash.get("UnitFileState") != "enabled":
        raise ValueError("DASHBOARD_SOCKET_UNAVAILABLE")
    start.observation_integration(check, installed)
    with (marker/"verified.json").open("x") as stream:
        json.dump({"source_sha": installed.sha, "boot_reference": check.boot()}, stream)
        stream.flush()
        os.fsync(stream.fileno())
    print("activation_verified=YES installed_sha=" + installed.sha + " trading=OFF")


def activate_restored():
    activate(restored=True)


def reinstall_and_activate(target=TARGET, baseline_sha=BASELINE, *, dashboard=False):
    candidate = checkout(target)
    baseline = checkout(baseline_sha)
    scripts = candidate.source/"scripts"
    check = SimpleNamespace(**runpy.run_path(str(scripts/"vps_check.py")))
    start = SimpleNamespace(**runpy.run_path(str(scripts/"vps_patch_start.py")))
    stop = SimpleNamespace(**runpy.run_path(str(scripts/"vps_stop.py")))
    install = SimpleNamespace(**runpy.run_path(str(scripts/"vps_install.py")))
    check.unit = start.dashboard_unit_reader(check.unit)
    stop.runtime.__globals__["subprocess"] = SimpleNamespace(
        run=start.read_status, DEVNULL=subprocess.DEVNULL)

    if not dashboard:
        verified = candidate.run_workspace/"owner-restored-activation/verified.json"
        if verified.is_symlink() or not verified.is_file() or verified.stat().st_uid != 0:
            raise ValueError("RESTORED_HEALTH_RECORD_MISSING")
        if json.loads(verified.read_text()) != {"source_sha": BASELINE, "boot_reference": check.boot()}:
            raise ValueError("RESTORED_HEALTH_RECORD_STALE")
        check.installed(baseline)
        check.services(baseline, "7")
        check.live(("PROP", "PERSONAL"))
        candidate.archive_rolled_back(baseline.source, BASELINE, authorized=True)
        print("first_install_and_rollback=ARCHIVED", flush=True)

        quiesce_and_backup()
    else:
        state = candidate.journal.read()
        if state["steps"] or state["inflight"] or state.get("rolled_back"):
            raise ValueError("JOURNAL_NOT_EMPTY")
        for path in (candidate.workspace/"runs").glob("*/journal.json"):
            prior = Journal(path, path.parent.name).read()
            if prior.get("inflight") or (prior["steps"] and prior["steps"] != list(STEPS)
                                         and not prior.get("rolled_back") and not prior.get("abandoned_staged")):
                raise ValueError("OTHER_DEPLOYMENT_UNFINISHED")
        check.installed(baseline)
        if json.loads((candidate.admin/"policy.json").read_text()).get("order_execution_authorized") is not False:
            raise ValueError("TRADING_POLICY_REVIEW")
        if check.command("timedatectl", "show", "--property=NTPSynchronized", "--value") != "yes":
            raise ValueError("HOST_NTP_NOT_SYNCHRONIZED")
        socket = check.unit(candidate, "linux-mt5-dashboard.socket")
        if socket["ActiveState"] != "active" or socket["SubState"] != "listening" or socket["UnitFileState"] != "enabled":
            raise ValueError("DASHBOARD_SOCKET_UNAVAILABLE")
        candidate.backup_preflight()
        install.source_access(SimpleNamespace(coordinator=lambda: checkout(candidate.sha)), candidate, approved=True)
        quiesce_and_backup(candidate.sha, baseline.sha, "dashboard-upgrade-pause")
    state = candidate.journal.read()
    if state["steps"] != list(STEPS[:3]) or state["inflight"]:
        raise ValueError("REINSTALL_BACKUP_UNVERIFIED")
    candidate.check_maintenance_evidence()
    candidate._verify_interrupted("backed_up")
    install.protected(check, candidate)
    install.source_access(None, candidate, approved=False)
    check.command(*candidate.user_systemctl("show-environment"))
    check.services(candidate, "2.5")
    for role in ("PROP", "PERSONAL"):
        if stop.inspect(candidate, role) != "stopped":
            raise ValueError("TERMINAL_STOP_UNCONFIRMED")
    (candidate.run_workspace/"owner-install-attempt").mkdir(mode=0o700)
    for count, step in enumerate(STEPS[3:], start=4):
        print("advance=" + step + " REQUESTED", flush=True)
        result = candidate.advance(authorized=True)
        state = candidate.journal.read()
        if (result.get("step") != step or result.get("source_sha") != candidate.sha
                or state["steps"] != list(STEPS[:count]) or state["inflight"]):
            raise ValueError("INSTALL_STAGE_UNCONFIRMED")
        candidate._verify_interrupted(step)
        install.protected(check, candidate)
        check.services(candidate, "2.5")
        print(f"step={step} PASS journal_steps={count}/9", flush=True)
    check.installed(candidate)
    print("reinstallation_verified=YES journal_steps=9/9", flush=True)
    if dashboard:
        subprocess.run(["systemctl", "try-restart", "linux-mt5-dashboard.service"],
                       check=True, capture_output=True, timeout=90)
    activate(target=candidate.sha, baseline_sha=baseline.sha)


def backup_dashboard_upgrade():
    target = "2abbc5b007b93e8ce60f9060f53ac12a5595c18a"
    candidate = checkout(target)
    print("target=" + target, flush=True)
    state = candidate.journal.read()
    if state["steps"] or state["inflight"] or state.get("rolled_back"):
        raise ValueError("JOURNAL_NOT_EMPTY")
    check = runpy.run_path(str(candidate.source/"scripts/vps_install.py"))
    candidate.backup_preflight()
    check["source_access"](SimpleNamespace(coordinator=lambda: checkout(target)), candidate, approved=True)
    print("backup_prerequisites=PASS journal=0/9", flush=True)
    quiesce_and_backup(target, TARGET, "dashboard-upgrade-pause")


def main():
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    modes = {"--approved-backup": ("backup", quiesce_and_backup),
             "--approved-rollback": ("rollback", rollback_after_reboot),
             "--approved-start-restored": ("restored-health", activate_restored),
             "--approved-start-candidate": ("candidate-health", activate),
             "--approved-reinstall": ("reinstall", reinstall_and_activate),
             "--approved-dashboard-backup": ("dashboard-backup", backup_dashboard_upgrade)}
    dashboard = len(sys.argv) == 3 and sys.argv[1] in ("--approved-dashboard-install", "--approved-dashboard-rollback")
    if dashboard:
        sha = sys.argv[2]
        if (not re.fullmatch("[0-9a-f]{40}", sha)
                or Path(__file__).resolve() != Path("/opt/linux-mt5", "review-"+sha, "scripts", "vps_time_upgrade.py")):
            return 2
        modes["--approved-dashboard-install"] = ("dashboard-install", lambda: reinstall_and_activate(sha, TARGET, dashboard=True))
        modes["--approved-dashboard-rollback"] = ("dashboard-rollback", lambda: restore_dashboard(sha))
    if (len(sys.argv) != 2 and not dashboard) or sys.argv[1] not in modes or os.geteuid() != 0:
        return 2
    if (REPORTS.is_symlink() or REPORTS.stat().st_uid != 0
            or REPORTS.stat().st_mode & 0o777 != 0o700):
        return 2
    stage, action = modes[sys.argv[1]]
    with tempfile.NamedTemporaryFile(mode="w", dir=REPORTS, prefix="time-upgrade-", delete=False) as report:
        rc = 0
        with redirect_stdout(report), open(os.devnull, "w") as sink, redirect_stderr(sink):
            if stage != "dashboard-backup":
                print("target=" + (sha if dashboard else TARGET), flush=True)
            try:
                fd = os.open(REPORTS/".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    action()
                print("RESULT=PASS stage=" + stage)
            except Exception as error:
                reason = error.args[0] if error.args else ""
                if (not isinstance(reason, str) or not reason.isascii()
                        or not reason.replace("_", "").isalnum() or not reason.isupper()):
                    reason = "CHECK_FAILED_" + type(error).__name__
                print("RESULT=BLOCKED stage=" + stage + " code=" + reason)
                rc = 2
    print("Private report:", report.name)
    print(Path(report.name).read_text(), end="")
    return rc


if __name__ == "__main__":
    sys.exit(main())
