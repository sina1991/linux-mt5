"""Owner step 2.5 for the reviewed failed PERSONAL and active PROP topology."""
import argparse
import base64
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
import tempfile

ROOT = Path("/root/linux-mt5-reports")
CHECKER = Path("/root/mt5-vps-check-7e209920.py")
DIGEST = "7e209920f0b77caa6111ae9bf2f8e53982e8b658bdfe735694bb003645c9bf35"
ROLES = ("PERSONAL", "PROP")


class Halt(Exception):
    pass


def require(condition, code):
    if not condition:
        raise Halt(code)


def load_checks():
    require(not CHECKER.is_symlink() and CHECKER.is_file() and CHECKER.stat().st_uid == 0
            and CHECKER.stat().st_mode & 0o077 == 0
            and hashlib.sha256(CHECKER.read_bytes()).hexdigest() == DIGEST, "CHECKER_UNTRUSTED")
    spec = importlib.util.spec_from_file_location("owner_check", CHECKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def runtime(runner, cli, *args):
    home = str(runner.home)
    uid = pwd.getpwnam(runner.user).pw_uid
    cmd = ["runuser", "-u", runner.user, "--", "env", "-i", "HOME=" + home,
           "USER=" + runner.user, "LOGNAME=" + runner.user, "LANG=C.UTF-8",
           "PATH=" + home + "/.local/bin:/usr/local/bin:/usr/bin:/bin",
           f"XDG_RUNTIME_DIR=/run/user/{uid}", f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{uid}/bus",
           "DISPLAY=:97", "XAUTHORITY=" + home + "/.config/linux-mt5/Xauthority",
           "WINEPREFIX=" + home + "/.local/share/linux-mt5/wine", "WINEDLLOVERRIDES=mscoree,mshtml=",
           "LINUX_MT5_BRIDGE_CONFIG=" + home + "/.config/linux-mt5/bridge.json",
           "LINUX_MT5_HOME=" + home + "/.local/state/linux-mt5", "PYTHONDONTWRITEBYTECODE=1",
           home + "/.local/bin/" + cli, *args]
    p = subprocess.run(cmd, cwd=home, capture_output=True, stdin=subprocess.DEVNULL,
                       timeout=560 if cli == "mt5" else 100)
    doc = json.loads(p.stdout)
    require(p.returncode == 0 and doc.get("ok") is True, "CLI_UNCONFIRMED")
    return doc["data"]


def inspect(runner, role):
    row = runtime(runner, "trade", "--backend", "mt5", "mt5", "terminal", "status", role)
    require(row.get("terminal_id") == role and row.get("runtime_matches") is True
            and row.get("boot_id") == row.get("record_boot_id") == runner.boot_id(),
            role + "_STALE_OR_FOREIGN")
    if (row.get("status") == "running" and row.get("managed") is True
            and row.get("lifecycle_status") == "running_managed"
            and row.get("last_operation") == "running" and len(row["processes"]) == 1):
        print(role, "inventory=ONE_MANAGED")
        return "running"
    if (row.get("status") == "stopped" and row.get("processes") == []
            and row.get("last_operation") == "stopped"):
        print(role, "inventory=EMPTY receipt=STOPPED")
        return "stopped"
    raise Halt(role + "_INVENTORY_REVIEW")


def gate(v, runner, pending):
    v.journal(runner, "2.4")
    v.local(runner)
    v.services(runner, "2.4")
    v.helpers(runner)
    for role in pending:
        expected = "failed" if role == "PERSONAL" else "active"
        wrapper = v.unit(runner, "linux-mt5-terminal@" + role + ".service", True)
        start = v.unit(runner, "linux-mt5-terminal-start-" + role + ".service")
        require(wrapper["ActiveState"] == start["ActiveState"] == expected, role + "_UNIT_CHANGED")
        require(wrapper.get("NeedDaemonReload") == "no" and not wrapper.get("DropInPaths"),
                role + "_OVERRIDE_REVIEW")
        unit = runner.home / ".config/systemd/user/linux-mt5-terminal@.service"
        require(wrapper.get("FragmentPath") == str(unit) and not unit.is_symlink()
                and unit.read_bytes() == (runner.source / "systemd" / unit.name).read_bytes(),
                role + "_WRAPPER_MISMATCH")
        require(inspect(runner, role) == "running", role + "_NOT_RUNNING")


def stop(runner, role):
    if role == "PERSONAL":
        # The failed wrapper cannot fire ExecStop. Use the same credential-backed STOP helper.
        p = subprocess.run(["systemctl", "--system", "start", "linux-mt5-terminal-stop-PERSONAL.service"],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=365)
        require(p.returncode == 0, "PERSONAL_STOP_UNCONFIRMED")
    else:
        require(role == "PROP", "UNEXPECTED_ROLE")
        runtime(runner, "mt5", "terminal", "stop", "--role", "prop", "--confirm-quiesced", "--json")


def perform(v, runner, marker):
    require(not marker.exists() and not marker.is_symlink(), "PREVIOUS_ATTEMPT_INSPECT_ONLY")
    gate(v, runner, ROLES)
    marker.mkdir(mode=0o700)
    for role in ROLES:
        if role == "PROP":
            gate(v, runner, ("PROP",))
            require(inspect(runner, "PERSONAL") == "stopped", "PERSONAL_REAPPEARED")
        print(role, "stop=REQUESTED", flush=True)
        stop(runner, role)
        require(inspect(runner, role) == "stopped", role + "_STOP_UNCONFIRMED")
        print(role, "stop=VERIFIED")


def execute(approved):
    v = load_checks()
    runner = v.coordinator()
    if approved:
        perform(v, runner, ROOT / ("attempt-2.5-" + runner.sha))
    states = [inspect(runner, role) for role in ROLES]
    if states != ["stopped", "stopped"]:
        v.services(runner, "2.4")
        raise Halt("TERMINALS_NOT_BOTH_STOPPED")
    require(v.run("2.5", None) == 3, "UNEXPECTED_POSTCHECK")
    print("inventory=EMPTY_BOTH deployment=NOT_STARTED evidence=NOT_WRITTEN")


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--approved-stop", action="store_true",
                        help="Owner only, after fresh independent checks and full writer pause")
    args = parser.parse_args()
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    if (os.geteuid() != 0 or ROOT.is_symlink() or not ROOT.is_dir()
            or ROOT.stat().st_uid != 0 or ROOT.stat().st_mode & 0o777 != 0o700):
        raise SystemExit("REPORT_DIRECTORY_UNTRUSTED")
    import contextlib
    import fcntl
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="stop-2.5-", delete=False) as report:
        with contextlib.redirect_stdout(report):
            print("UTC=" + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "step=2.5", "mode=STOP" if args.approved_stop else "mode=INSPECT")
            try:
                with (ROOT / ".lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    execute(args.approved_stop)
                print("RESULT=REVIEW authorization=NONE")
                rc = 3
            except Exception as error:
                print("code=" + (str(error) if isinstance(error, Halt) else type(error).__name__))
                print("RESULT=BLOCKED NO_RETRY")
                rc = 2
    raw = Path(report.name).read_bytes()
    sys.stdout.buffer.write(raw)
    if sys.stdout.isatty():
        sys.stdout.buffer.write(b"\033]52;c;" + base64.b64encode(raw) + b"\a")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
