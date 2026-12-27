"""Owner-authorized sequential terminal, observer and watchdog startup; no reboot or trades."""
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
INSTALL = Path("/root/mt5-install-56.py")
INSTALL_HASH = "58d188d9ba068294e2073281824d5f68b388b09de164e976f1ecd6e81c6fc31c"
SHA = "1f4bb6644aad9f227a0bd18388c85607c8a96d87"
ROLES = ("PROP", "PERSONAL")


class Halt(Exception):
    pass


def require(ok, code):
    if not ok:
        raise Halt(code)


def load_install():
    require(INSTALL.is_file() and not INSTALL.is_symlink() and INSTALL.stat().st_uid == 0
            and INSTALL.stat().st_mode & 0o077 == 0
            and hashlib.sha256(INSTALL.read_bytes()).hexdigest() == INSTALL_HASH, "INSTALL_TOOL_UNTRUSTED")
    spec = importlib.util.spec_from_file_location("startup_install", INSTALL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    require(mod.SHA == SHA, "SOURCE_SHA_MISMATCH")
    return mod


def names(role):
    return ("linux-mt5-terminal@" + role + ".service",
            "linux-mt5-terminal-start-" + role + ".service",
            "linux-mt5-account-" + role.lower() + ".service",
            "linux-mt5-watchdog@" + role + ".timer",
            "linux-mt5-watchdog@" + role + ".service")


def unit_guard(check, runner, role):
    wrapper, start, observer, timer, watchdog = names(role)
    user_dir = runner.home / ".config/systemd/user"
    for name, template, user, enablement in (
        (wrapper, "linux-mt5-terminal@.service", True, "enabled"),
        (start, start, False, "static"), (observer, observer, False, "enabled"),
        (timer, "linux-mt5-watchdog@.timer", True, "enabled"),
        (watchdog, "linux-mt5-watchdog@.service", True, "static")):
        fields = check.unit(runner, name, user)
        expected = (user_dir if user else Path("/etc/systemd/system")) / template
        require(fields.get("FragmentPath") == str(expected) and not fields.get("DropInPaths")
                and fields.get("NeedDaemonReload") == "no" and fields.get("UnitFileState") == enablement,
                role + "_UNIT_INTEGRITY_REVIEW")


def status(stop, runner, role, running):
    row = stop.runtime(runner, "trade", "--backend", "mt5", "mt5", "terminal", "status", role)
    require(row.get("terminal_id") == role and row.get("runtime_matches") is True
            and row.get("record_boot_id") == row.get("boot_id") == runner.boot_id(),
            role + "_STALE_OR_FOREIGN")
    desired = row.get("desired") or {}
    require(desired.get("source") == "persisted" and desired.get("enabled") is True
            and type(desired.get("autostart")) is bool and type(desired.get("watchdog_recovery")) is bool,
            role + "_DESIRED_POLICY_REVIEW")
    if running:
        require(row.get("status") == "running" and row.get("managed") is True
                and row.get("lifecycle_status") == "running_managed" and row.get("last_operation") == "running"
                and len(row["processes"]) == 1 and desired.get("desired_running") is True
                and desired.get("hold_active") is False, role + "_START_NOT_MANAGED")
        proc = row["processes"][0]
        identity = (proc["pid"], proc["created"], proc["path"])
        print(role, "inventory=ONE_MANAGED desired=RUNNING hold=OFF",
              "autostart=" + ("ON" if desired["autostart"] else "OFF"),
              "recovery=" + ("ON" if desired["watchdog_recovery"] else "OFF"))
        return identity
    require(row.get("status") == "stopped" and row.get("processes") == []
            and row.get("last_operation") == "stopped" and row.get("binary_exists") is not False,
            role + "_NOT_VERIFIED_STOPPED")
    require((desired.get("hold_active") is True and desired.get("hold_reason") == "shutdown")
            or (desired.get("desired_running") is True and desired.get("hold_active") is False),
            role + "_PERSISTENT_STOP_OR_HOLD_REVIEW")
    require(desired["watchdog_recovery"] is True, role + "_WATCHDOG_POLICY_DISABLED")
    print(role, "inventory=EMPTY receipt=STOPPED",
          "autostart=" + ("ON" if desired["autostart"] else "OFF"),
          "recovery=ON maintenance_intent=PASS")
    return None


def command(runner, unit, user, timeout):
    args = runner.user_systemctl("start", unit) if user else ("systemctl", "--system", "start", unit)
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise Halt("SYSTEMD_START_TIMEOUT") from None
    require(result.returncode == 0, "SYSTEMD_START_FAILED")


def cgroup(check, runner, role):
    check.command("/usr/bin/python3", "-I", "-B",
                  "/usr/local/libexec/linux-mt5-accounts/start_preflight.py", "--owned", role)
    print(role, "start_cgroup=OWNED")


def watchdog_snapshot(check, runner, role):
    raw = check.command(*runner.user_systemctl(
        "show", names(role)[4], "--property=ExecMainStartTimestampMonotonic,"
        "ExecMainExitTimestampMonotonic,Result,ExecMainStatus,ActiveState"))
    data = dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)
    require(all(data.get(key, "").isdigit() for key in
                ("ExecMainStartTimestampMonotonic", "ExecMainExitTimestampMonotonic", "ExecMainStatus"))
            and data.get("ActiveState") in ("inactive", "activating", "active", "failed", "deactivating"),
            role + "_WATCHDOG_RUN_UNVERIFIED")
    return int(data["ExecMainStartTimestampMonotonic"]), int(data["ExecMainExitTimestampMonotonic"]), data


def wait_watchdogs(check, runner, before, clock=time.monotonic, sleep=time.sleep):
    deadline = clock() + 105
    pending = set(ROLES)
    while pending and clock() < deadline:
        for role in sorted(pending):
            start, end, data = watchdog_snapshot(check, runner, role)
            if start > before[role] and data["ActiveState"] == "failed":
                raise Halt(role + "_WATCHDOG_FAILED")
            if start > before[role] and end >= start and data["ActiveState"] == "inactive":
                require(data.get("Result") == "success" and data["ExecMainStatus"] == "0",
                        role + "_WATCHDOG_FAILED")
                pending.remove(role)
                print(role, "watchdog_fresh_cycle=PASS")
        if pending:
            sleep(2)
    require(not pending, "WATCHDOG_FRESH_CYCLE_UNVERIFIED")


def marker(label):
    path = ROOT / ("attempt-" + label + "-" + SHA)
    require(not path.exists() and not path.is_symlink(), "PREVIOUS_ATTEMPT_INSPECT_ONLY")
    path.mkdir(mode=0o700)


def run_start(check, stop, stage, install, runner, approved):
    stage.state(runner, install.START + [step for _, step in install.STEPS], None)
    require(check.run("6.3", None) == 0, "INSTALL_POSTCHECK_UNVERIFIED")
    runner._verify_interrupted("adapter_installed")
    runner._verify_interrupted("units_installed")
    install.protected(check, runner)
    for role in ROLES:
        unit_guard(check, runner, role)
        status(stop, runner, role, False)
    paths = [ROOT / ("attempt-" + step + "-" + SHA) for step in ("7.1", "7.2", "7.3")]
    require(all(not p.exists() and not p.is_symlink() for p in paths), "PREVIOUS_ATTEMPT_INSPECT_ONLY")
    if not approved:
        print("startup_preflight=PASS activation=NOT_STARTED")
        return 3
    identities = {}
    for label, role in zip(("7.1", "7.2"), ROLES):
        check.local(runner)
        unit_guard(check, runner, role)
        status(stop, runner, role, False)
        marker(label)
        print("step=" + label, role, "terminal_start=REQUESTED", flush=True)
        wrapper, _, observer, _, _ = names(role)
        command(runner, wrapper, True, 550)
        cgroup(check, runner, role)
        identities[role] = status(stop, runner, role, True)
        print(role, "observer_start=REQUESTED", flush=True)
        command(runner, observer, False, 205)
        require(check.run(label, None) == 0, "STARTUP_POSTCHECK_UNVERIFIED")
        install.protected(check, runner)
        for previous in identities:
            require(status(stop, runner, previous, True) == identities[previous],
                    previous + "_PROCESS_IDENTITY_CHANGED")
        print("step=" + label + " PASS", flush=True)
    require(check.run("7.2", None) == 0, "PRE_WATCHDOG_CHECK_UNVERIFIED")
    before = {role: watchdog_snapshot(check, runner, role)[0] for role in ROLES}
    marker("7.3")
    for role in ROLES:
        unit_guard(check, runner, role)
        require(status(stop, runner, role, True) == identities[role], role + "_PROCESS_IDENTITY_CHANGED")
        print(role, "watchdog_timer_start=REQUESTED", flush=True)
        command(runner, names(role)[3], True, 40)
    wait_watchdogs(check, runner, before)
    require(check.run("7", None) == 0, "WATCHDOG_POSTCHECK_UNVERIFIED")
    install.protected(check, runner)
    for role in ROLES:
        cgroup(check, runner, role)
        require(status(stop, runner, role, True) == identities[role], role + "_PROCESS_IDENTITY_CHANGED")
    print("step=7.3 PASS activation_verified=YES trading=OFF reboot=NO")
    return 0


def run(mode, before):
    install = load_install()
    s = install.load_successor()
    check, _, stage, _, _ = s.helpers()
    runner = check.coordinator()
    s.retired(s.previous(check, runner))
    stop = s.load("stop")
    if mode in ("preflight", "start"):
        return run_start(check, stop, stage, install, runner, mode == "start")
    return check.run(mode, before)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--approved-start", action="store_const", const="start", dest="mode")
    actions.add_argument("--check", choices=("6.3", "7.1", "7.2", "7", "8", "9", "10"), dest="mode")
    parser.add_argument("--before")
    args = parser.parse_args()
    mode = args.mode or "preflight"
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    require(os.geteuid() == 0 and ROOT.is_dir() and not ROOT.is_symlink()
            and ROOT.stat().st_uid == 0 and ROOT.stat().st_mode & 0o777 == 0o700,
            "REPORT_DIRECTORY_UNTRUSTED")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="startup-7-", delete=False) as report:
        with contextlib.redirect_stdout(report), open(os.devnull, "w") as sink, contextlib.redirect_stderr(sink):
            print("UTC=" + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "mode=" + mode, "target=" + SHA)
            try:
                fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    rc = run(mode, args.before)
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
