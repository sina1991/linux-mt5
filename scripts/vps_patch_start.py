"""Owner-authorized sequential terminal, observer and watchdog startup; no reboot or trades."""
import argparse
import json
from types import SimpleNamespace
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
SHA = "10a665ec8d5af86f1a10eee951c5b1ecdf8c3ed6"
ROLES = ("PROP", "PERSONAL")


class Halt(Exception):
    pass


def require(ok, code):
    if not ok:
        raise Halt(code)


def pinned(name, digest):
    path = Path("/root") / name
    require(path.is_file() and not path.is_symlink() and path.stat().st_uid == 0
            and not path.stat().st_mode & 0o077 and hashlib.sha256(path.read_bytes()).hexdigest() == digest,
            "TOOL_UNTRUSTED")
    spec = importlib.util.spec_from_file_location(name.split(".")[0], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def delivery(role):
    name = role.lower()
    result = subprocess.run(["systemd-run", "--quiet", "--wait", "--collect", "--service-type=exec",
                             "--property=User=mt5-linux", "--property=NoNewPrivileges=yes",
                             "--property=LimitCORE=0", "--property=RuntimeMaxSec=20",
                             "--property=LoadCredentialEncrypted=mt5-" + name +
                             "-password:/etc/linux-mt5/credentials/" + name + ".cred",
                             "/usr/bin/true"], stdin=subprocess.DEVNULL, capture_output=True, timeout=35)
    require(result.returncode == 0, role + "_CREDENTIAL_DELIVERY_FAILED")
    print(role, "credential_delivery=PASS")


def read_status(args, *pos, **kwargs):
    require(tuple(args[-3:-1]) == ("terminal", "status") and args[-1] in ROLES, "STATUS_ONLY")
    for attempt in range(4):
        result = subprocess.run(args, *pos, **kwargs)
        if result.returncode == 0:
            return result
        error = json.loads(result.stdout).get("error")
        code = error.get("code") if isinstance(error, dict) else error
        if code != "TERMINAL_BUSY":
            return result
        if attempt < 3:
            time.sleep(2)
    raise Halt("TERMINAL_BUSY_READ_LIMIT")


def start_observer(cont, diag, check, runner, unit):
    since = int(time.time())
    try:
        command(runner, unit, False, 205)
    except Halt as error:
        if str(error) != "SYSTEMD_START_FAILED":
            raise
        print("observer_initial_failure=YES waiting_for_systemd=YES", flush=True)
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
            cont.wait_observer(diag, check, runner, unit, since)
        print(unit, "observer_auto_recovered=YES")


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


def run_start(check, stop, stage, install, runner, approved, cont, diag):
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
    for role in ROLES:
        delivery(role)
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
        start_observer(cont, diag, check, runner, observer)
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


def observation_integration(check, runner):
    """Check the installed CLI and host NTP for observation-mode acceptance."""
    cli = str(runner.home / ".local/bin/mt5")
    version = check.command(*runner.user_exec("env", "PYTHONDONTWRITEBYTECODE=1", cli, "--version"))
    require(version == check.version(runner), "CLI_VERSION_MISMATCH")
    print("cli_version=PASS")
    synchronized = check.command("timedatectl", "show", "--property=NTPSynchronized", "--value")
    require(synchronized == "yes", "HOST_NTP_NOT_SYNCHRONIZED")
    print("host_ntp=SYNCHRONIZED")


def dashboard_unit_reader(read_unit):
    """Adapt the legacy listening check for an active socket serving requests."""
    def read(runner, name, user=False):
        fields = read_unit(runner, name, user)
        if (name == "linux-mt5-dashboard.socket" and not user
                and fields.get("ActiveState") == "active"
                and fields.get("SubState") == "running"
                and fields.get("UnitFileState") == "enabled"):
            service = read_unit(runner, "linux-mt5-dashboard.service", False)
            require(service.get("ActiveState") == "active"
                    and service.get("SubState") == "running",
                    "DASHBOARD_SERVICE_NOT_RUNNING")
            print("dashboard_socket_state=RUNNING service=RUNNING")
            return dict(fields, SubState="listening")
        return fields
    return read


def run(mode, before):
    patch = pinned("mt5-patch-install.py", "b040e4e6191f7b436270304a6a7e22bff622b4d3f3d1cbdb46fd9f188707d612")
    cont = pinned("mt5-start-continue.py", "55a8fd76a2f2ae90c39fb9f5c0eb26a027cad7f5f4b57f52f2e37e7cc8b58c22")
    diag = cont.load_diag()
    install, check, _, stage, old, runner = patch.tools()
    require(runner.sha == SHA, "TARGET_CHANGED")
    patch.verify_helper(install, runner, True)
    check.integration = lambda current: observation_integration(check, current)
    if mode in ("8", "9", "10"):
        check.unit = dashboard_unit_reader(check.unit)
    stop = install.load_successor().load("stop")
    stop.subprocess = SimpleNamespace(run=read_status, DEVNULL=subprocess.DEVNULL)
    if mode in ("preflight", "start"):
        result = run_start(check, stop, stage, install, runner, mode == "start", cont, diag)
        if result != 0:
            return result
        print("step=8 CHECK", flush=True)
        return check.run("8", None)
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
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="patch-start-", delete=False) as report:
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
