"""Owner window for 10a665e: pause, stop, stage, attest and verify backup."""
import argparse
import base64
import contextlib
import fcntl
import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path("/root/linux-mt5-reports")
TARGET = "10a665ec8d5af86f1a10eee951c5b1ecdf8c3ed6"
ROLES = ("PROP", "PERSONAL")


def require(ok, code):
    if not ok:
        raise RuntimeError(code)


def load_window():
    path = Path("/root/mt5-window-10a665e.py")
    require(path.is_file() and not path.is_symlink() and path.stat().st_uid == 0
            and not path.stat().st_mode & 0o077 and hashlib.sha256(path.read_bytes()).hexdigest()
            == "cf9a4fcc7d95b293fb661f4647d656ccb3177ed2b63942328d5cb3e0dc4628fc", "WINDOW_TOOL_UNTRUSTED")
    spec = importlib.util.spec_from_file_location("admission", path)
    window = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(window)
    require(window.TARGET == TARGET, "TARGET_CHANGED")
    return window


def pause(check, runner):
    timers = ["linux-mt5-watchdog@" + role + ".timer" for role in ROLES]
    check.command(*runner.user_systemctl("stop", *timers))
    deadline = time.monotonic() + 120
    while True:
        states = [check.unit(runner, timer.replace(".timer", ".service"), True)["ActiveState"]
                  for timer in timers]
        if states == ["inactive", "inactive"]:
            break
        require("failed" not in states and time.monotonic() < deadline, "WATCHDOG_DRAIN_FAILED")
        time.sleep(2)
    check.services(runner, "2.2")
    check.local(runner)
    check.helpers(runner)
    check.live(ROLES)
    print("timers=PAUSED fresh_broker=PASS", flush=True)
    check.command("systemctl", "stop", "linux-mt5-account-prop.service", "linux-mt5-account-personal.service")
    check.services(runner, "2.4")
    print("observers=STOPPED", flush=True)


def stop_both(check, stop, start, runner):
    for role in ("PERSONAL", "PROP"):
        check.services(runner, "2.4")
        check.local(runner)
        check.helpers(runner)
        if role == "PROP":
            require(stop.inspect(runner, "PERSONAL") == "stopped", "PERSONAL_REAPPEARED")
        wrapper, helper = start.names(role)[:2]
        expected = "failed" if role == "PERSONAL" else "active"
        require(check.unit(runner, wrapper, True)["ActiveState"] == expected
                and check.unit(runner, helper)["ActiveState"] == "active", role + "_TOPOLOGY_CHANGED")
        start.unit_guard(check, runner, role)
        start.cgroup(check, runner, role)
        require(stop.inspect(runner, role) == "running", role + "_NOT_MANAGED")
        print(role, "stop=REQUESTED", flush=True)
        stop.stop(runner, role)
        require(stop.inspect(runner, role) == "stopped"
                and check.unit(runner, helper)["ActiveState"] == "inactive", role + "_STOP_UNCONFIRMED")
        print(role, "stop=VERIFIED", flush=True)
    check.services(runner, "2.5")


def execute(approved):
    window = load_window()
    window.review()
    if not approved:
        return 3
    start = window.load("mt5-start-7.py", "e65588a8198d8988242522933beba46638bae12475b0ef6d1cd661155c5357cb")
    s = start.load_install().load_successor()
    check, proxy, stage, stage_proxy, backup = s.helpers()
    stop = s.load("stop")
    check.SHA, check.SOURCE = TARGET, s.source(TARGET)
    runner = check.coordinator()
    stage.state(runner, [], "staged")
    for step in ("pause", "3.1", "3.2", "4"):
        marker = ROOT / ("attempt-" + step + "-" + TARGET)
        require(not marker.exists() and not marker.is_symlink(), "PREVIOUS_ATTEMPT_INSPECT_ONLY")
    require(s.ask("Confirm independent device ready and all external writers paused. Type PAUSE: ") == "PAUSE",
            "OWNER_PAUSE_CANCELLED")
    check.local(runner)
    check.services(runner, "1")
    for role in ROLES:
        window.topology(check, runner, role)
        start.cgroup(check, runner, role)
    check.live(ROLES)
    runner.backup_preflight()
    backup.marker(runner, "pause")
    pause(check, runner)
    stop_both(check, stop, start, runner)
    require(check.run("2.5", None) == 3, "STOP_POSTCHECK_FAILED")
    stage.stage(proxy, True)
    return backup.run(stage_proxy, True, s.ask)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--approved-window", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    require(os.geteuid() == 0 and not ROOT.is_symlink() and ROOT.stat().st_uid == 0
            and ROOT.stat().st_mode & 0o777 == 0o700, "REPORT_DIR_UNSAFE")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False, prefix="maintenance-") as report:
        with contextlib.redirect_stdout(report):
            print("UTC=" + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "target=" + TARGET)
            try:
                fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    rc = execute(args.approved_window)
                print("WINDOW_RESULT=" + ("PASS" if rc == 0 else "REVIEW"))
            except Exception as error:
                code = str(error)
                safe = type(error).__name__ in ("RuntimeError", "Blocked", "Halt", "ValueError")
                print("WINDOW_RESULT=BLOCKED NO_RETRY code=" + (code if safe and 0 < len(code) < 90
                      and all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_" for c in code)
                      else type(error).__name__))
                rc = 2
    raw = Path(report.name).read_bytes()
    sys.stdout.buffer.write(raw)
    if sys.stdout.isatty():
        sys.stdout.buffer.write(b"\033]52;c;" + base64.b64encode(raw) + b"\a")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
