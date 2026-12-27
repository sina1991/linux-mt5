"""Owner-run quiesce and backup for the pinned Time Manager candidate."""
from contextlib import redirect_stderr, redirect_stdout
import fcntl
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from linux_mt5.management.accounts import admin
from linux_mt5.ops.coordinated import Coordinator

TARGET = "7344ce47c24e1a678b6ce0cb5e9cea76fdd7019d"
BASELINE = "10a665ec8d5af86f1a10eee951c5b1ecdf8c3ed6"
REPORTS = Path("/root/linux-mt5-reports")


def checkout(sha):
    return Coordinator(Path("/opt/linux-mt5")/("review-"+sha), sha)


def quiesce_and_backup():
    candidate = checkout(TARGET)
    baseline = checkout(BASELINE)
    state = candidate.journal.read()
    if state["steps"] or state["inflight"] or state.get("rolled_back"):
        raise ValueError("JOURNAL_NOT_EMPTY")
    check = runpy.run_path(str(candidate.source/"scripts/vps_check.py"))
    stop = runpy.run_path(str(candidate.source/"scripts/vps_stop.py"))
    maintenance = runpy.run_path(str(candidate.source/"scripts/vps_maintenance.py"))
    start = runpy.run_path(str(candidate.source/"scripts/vps_patch_start.py"))
    backup = runpy.run_path(str(candidate.source/"scripts/vps_backup.py"))
    ask = runpy.run_path(str(candidate.source/"scripts/vps_successor.py"))["ask"]
    roles = ("PROP", "PERSONAL")
    check["installed"](baseline)
    check["local"](candidate)
    check["helpers"](baseline)
    check["services"](baseline, "1")
    checks = SimpleNamespace(**check)
    for role in roles:
        grant = admin("dry-run", role.lower(), "show")
        if grant.get("entry_permission") is not False or grant.get("dry_run") is not True:
            raise ValueError("PROFILE_PERMISSION_UNVERIFIED")
        start["unit_guard"](checks, baseline, role)
        start["cgroup"](checks, baseline, role)

    if ask("Confirm independent device ready and all external writers paused. Type PAUSE: ") != "PAUSE":
        raise ValueError("OWNER_PAUSE_CANCELLED")
    check["live"](roles)
    for role in roles:
        if stop["inspect"](baseline, role) != "running":
            raise ValueError("TERMINAL_NOT_MANAGED")
    archived = candidate.workspace/"rolled-back"/TARGET/"journal.json"
    backup["marker"](candidate, "time-reinstall-pause" if archived.is_file() else "time-upgrade-pause")
    maintenance["pause"](checks, baseline)
    for role in ("PERSONAL", "PROP"):
        check["services"](baseline, "2.4")
        if stop["inspect"](baseline, role) != "running":
            raise ValueError("TERMINAL_NOT_MANAGED")
        wrapper, helper = start["names"](role)[:2]
        status = check["unit"](baseline, wrapper, True)
        if status["ActiveState"] == "active":
            subprocess.run(baseline.user_systemctl("stop", wrapper), capture_output=True,
                           stdin=subprocess.DEVNULL, check=True, timeout=420)
        elif status["ActiveState"] == "failed" and role == "PERSONAL":
            stop["stop"](baseline, role)
        else:
            raise ValueError("TERMINAL_WRAPPER_REVIEW")
        if (stop["inspect"](baseline, role) != "stopped"
                or check["unit"](baseline, helper)["ActiveState"] != "inactive"):
            raise ValueError("TERMINAL_STOP_UNCONFIRMED")
    check["services"](baseline, "2.5")
    for role in roles:
        if stop["inspect"](baseline, role) != "stopped":
            raise ValueError("TERMINAL_STOP_UNCONFIRMED")
    if candidate.advance(authorized=True).get("step") != "staged":
        raise ValueError("STAGE_UNCONFIRMED")
    candidate._verify_interrupted("staged")
    print("journal_steps=1/9", flush=True)

    evidence = backup["attestation"](TARGET, ask)
    candidate.evidence = backup["save_evidence"](evidence)
    for step in ("quiesced", "backed_up"):
        if candidate.advance(authorized=True).get("step") != step:
            raise ValueError("BACKUP_STAGE_UNCONFIRMED")
        candidate._verify_interrupted(step)
    print("backup_verified=YES journal_steps=3/9 installation=NOT_STARTED")


def main():
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    if sys.argv[1:] != ["--approved-backup"] or os.geteuid() != 0:
        return 2
    if (REPORTS.is_symlink() or REPORTS.stat().st_uid != 0
            or REPORTS.stat().st_mode & 0o777 != 0o700):
        return 2
    with tempfile.NamedTemporaryFile(mode="w", dir=REPORTS, prefix="time-upgrade-", delete=False) as report:
        rc = 0
        with redirect_stdout(report), open(os.devnull, "w") as sink, redirect_stderr(sink):
            print("target=" + TARGET, flush=True)
            try:
                fd = os.open(REPORTS/".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    quiesce_and_backup()
                print("RESULT=PASS stage=backup")
            except Exception as error:
                reason = error.args[0] if error.args else ""
                if (not isinstance(reason, str) or not reason.isascii()
                        or not reason.replace("_", "").isalnum() or not reason.isupper()):
                    reason = "CHECK_FAILED_" + type(error).__name__
                print("RESULT=BLOCKED stage=backup code=" + reason)
                rc = 2
    print(Path(report.name).read_text(), end="")
    return rc


if __name__ == "__main__":
    sys.exit(main())
