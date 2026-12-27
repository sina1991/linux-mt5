"""Continue approved stage 7 after independently verified PROP observer recovery."""
import argparse
import base64
import contextlib
import datetime
import fcntl
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path("/root/linux-mt5-reports")
DIAG = Path("/root/mt5-observer-diag.py")
DIAG_HASH = "71f3f4f1b1cac516501305780508e16174883a4e491b019279370077a4d097ec"
SHA = "1f4bb6644aad9f227a0bd18388c85607c8a96d87"


class Halt(Exception):
    pass


def require(ok, code):
    if not ok:
        raise Halt(code)


def load_diag():
    require(DIAG.is_file() and not DIAG.is_symlink() and DIAG.stat().st_uid == 0
            and DIAG.stat().st_mode & 0o077 == 0
            and hashlib.sha256(DIAG.read_bytes()).hexdigest() == DIAG_HASH, "DIAG_TOOL_UNTRUSTED")
    spec = importlib.util.spec_from_file_location("continue_diag", DIAG)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    require(mod.SHA == SHA, "SOURCE_SHA_MISMATCH")
    return mod


def attempt_path(label):
    return ROOT / ("attempt-" + label + "-" + SHA)


def verified_prop_marker():
    old = attempt_path("7.1")
    require(old.is_dir() and not old.is_symlink() and old.stat().st_uid == 0
            and old.stat().st_mode & 0o077 == 0, "PROP_ATTEMPT_MARKER_UNVERIFIED")


def fresh_errors(diag, unit, since):
    result = subprocess.run(("journalctl", "--boot", "--unit=" + unit,
                             "--since=@" + str(since), "-n", "200", "-o", "json", "--no-pager"),
                            capture_output=True, text=True, timeout=30)
    require(result.returncode == 0, "OBSERVER_JOURNAL_UNAVAILABLE")
    return diag.journal_codes(result.stdout)


def wait_observer(diag, check, runner, unit, since, clock=time.monotonic, sleep=time.sleep):
    # Observe the existing Restart=on-failure policy. Never dispatch another start.
    deadline = clock() + 150
    first_error_deadline = min(deadline, clock() + 15)
    while clock() < deadline:
        counts, other = fresh_errors(diag, unit, since)
        require(not other and set(counts).issubset({"MT5_CONNECT"}), "OBSERVER_NONTRANSIENT_ERROR_REVIEW")
        state = check.unit(runner, unit)
        require(state.get("Result") != "start-limit-hit", "OBSERVER_START_LIMIT_HIT")
        if counts and state["ActiveState"] == "active" and state.get("SubState") == "running":
            require(state.get("Result") == "success", "OBSERVER_RESULT_UNVERIFIED")
            print("PERSONAL observer_auto_recovered=YES MT5_CONNECT_count=" + str(counts["MT5_CONNECT"]))
            return
        if not counts and clock() >= first_error_deadline:
            raise Halt("OBSERVER_INITIAL_FAILURE_UNCLASSIFIED")
        sleep(3)
    raise Halt("OBSERVER_AUTOMATIC_RECOVERY_UNVERIFIED")


def continue_start(diag, start, install, check, stop, stage, runner, approved):
    stage.state(runner, install.START + [step for _, step in install.STEPS], None)
    verified_prop_marker()
    require(all(not attempt_path(label).exists() and not attempt_path(label).is_symlink()
                for label in ("7.2", "7.3")), "PREVIOUS_ATTEMPT_INSPECT_ONLY")
    require(check.run("7.1", None) == 0, "PROP_FRESH_CHECK_UNVERIFIED")
    runner._verify_interrupted("adapter_installed")
    runner._verify_interrupted("units_installed")
    install.protected(check, runner)
    for role in start.ROLES:
        start.unit_guard(check, runner, role)
    start.cgroup(check, runner, "PROP")
    identities = {"PROP": start.status(stop, runner, "PROP", True)}
    start.status(stop, runner, "PERSONAL", False)
    print("step=7.1 PASS accepted_without_restarting=YES")
    if not approved:
        return 3
    start.marker("7.2")
    wrapper, _, observer, _, _ = start.names("PERSONAL")
    print("step=7.2 PERSONAL terminal_start=REQUESTED", flush=True)
    start.command(runner, wrapper, True, 550)
    start.cgroup(check, runner, "PERSONAL")
    identities["PERSONAL"] = start.status(stop, runner, "PERSONAL", True)
    print("PERSONAL observer_start=REQUESTED", flush=True)
    since = int(time.time())
    try:
        start.command(runner, observer, False, 205)
    except start.Halt as error:
        if str(error) != "SYSTEMD_START_FAILED":
            raise
        print("PERSONAL observer_start=INITIAL_FAILURE observing_existing_restart_policy=YES", flush=True)
        wait_observer(diag, check, runner, observer, since)
    require(check.run("7.2", None) == 0, "PERSONAL_FRESH_CHECK_UNVERIFIED")
    install.protected(check, runner)
    for role in start.ROLES:
        require(start.status(stop, runner, role, True) == identities[role], role + "_PROCESS_IDENTITY_CHANGED")
    print("step=7.2 PASS")
    before = {role: start.watchdog_snapshot(check, runner, role)[0] for role in start.ROLES}
    start.marker("7.3")
    for role in start.ROLES:
        start.unit_guard(check, runner, role)
        require(start.status(stop, runner, role, True) == identities[role], role + "_PROCESS_IDENTITY_CHANGED")
        print(role, "watchdog_timer_start=REQUESTED", flush=True)
        start.command(runner, start.names(role)[3], True, 40)
    start.wait_watchdogs(check, runner, before)
    require(check.run("7", None) == 0, "WATCHDOG_POSTCHECK_UNVERIFIED")
    install.protected(check, runner)
    for role in start.ROLES:
        start.cgroup(check, runner, role)
        require(start.status(stop, runner, role, True) == identities[role], role + "_PROCESS_IDENTITY_CHANGED")
    print("step=7.3 PASS activation_verified=YES trading=OFF reboot=NO")
    return 0


def run(approved):
    diag = load_diag()
    start = diag.load_start()
    install = start.load_install()
    s = install.load_successor()
    check, _, stage, _, _ = s.helpers()
    runner = check.coordinator()
    s.retired(s.previous(check, runner))
    stop = s.load("stop")
    return continue_start(diag, start, install, check, stop, stage, runner, approved)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--approved-continue", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    require(os.geteuid() == 0 and ROOT.is_dir() and not ROOT.is_symlink()
            and ROOT.stat().st_uid == 0 and ROOT.stat().st_mode & 0o777 == 0o700,
            "REPORT_DIRECTORY_UNTRUSTED")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="startup-continue-", delete=False) as report:
        with contextlib.redirect_stdout(report), open(os.devnull, "w") as sink, contextlib.redirect_stderr(sink):
            print("UTC=" + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "mode=" + ("CONTINUE" if args.approved_continue else "INSPECT"), "target=" + SHA)
            try:
                fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    rc = run(args.approved_continue)
                print("RESULT=" + ("PASS" if rc == 0 else "REVIEW" if rc == 3 else "BLOCKED") +
                      " authorization=NONE")
            except Exception as error:
                code = str(error)
                safe = type(error).__name__ in ("Halt", "Blocked") or (
                    isinstance(error, ValueError) and re.fullmatch("[A-Z][A-Z0-9_]{2,79}", code))
                print("code=" + (code if safe and re.fullmatch("[A-Za-z0-9_.-]{1,96}", code)
                                 else type(error).__name__))
                print("RESULT=BLOCKED NO_RETRY")
                rc = 2
    raw = Path(report.name).read_bytes()
    sys.stdout.buffer.write(raw)
    if sys.stdout.isatty():
        sys.stdout.buffer.write(b"\033]52;c;" + base64.b64encode(raw) + b"\a")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
