"""Read-only diagnostic for the approved stage 7.1 PROP observer failure."""
import argparse
import base64
import collections
import contextlib
import datetime
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path("/root/linux-mt5-reports")
START = Path("/root/mt5-start-7.py")
START_HASH = "e65588a8198d8988242522933beba46638bae12475b0ef6d1cd661155c5357cb"
SHA = "1f4bb6644aad9f227a0bd18388c85607c8a96d87"
SINCE = "2026-12-27 03:24:20 UTC"
CODES = frozenset("""
CONNECTION_UNVERIFIED BRIDGE_UNAVAILABLE BRIDGE_CONFIG CONFIG_BUSY TERMINAL_BUSY
CREDENTIAL_MISSING ACCOUNT_NOT_FOUND CONFIG_CLOSED ACCOUNT_BUSY ACCOUNT_UNRESOLVED
EXPOSURE_UNVERIFIED TERMINAL_NOT_READY TERMINAL_STOPPED TERMINAL_START_UNCONFIRMED
TERMINAL_IDENTITY_UNVERIFIED TERMINAL_NOT_REGISTERED STARTUP_WAIT_INVALID
TERMINAL_CONTROL_UNCONFIRMED TERMINAL_CONTROL TERMINAL_DISABLED TERMINAL_STOP_UNCONFIRMED
BOOT_ID_UNAVAILABLE TERMINAL_POLICY_INVALID RUNTIME_PERMISSION_DENIED RUNTIME_FILE_MISSING
CREDENTIAL_ENCODING_INVALID ACCOUNT_OPERATION_FAILED PASSWORD_ENTRY_REQUIRED
SYSTEMD_CREDENTIAL_REQUIRED ACCOUNT_RUNTIME_DIRECTORY_REQUIRED ACCOUNT_DISABLED
MT5_CONNECT MT5_CALL_UNCONFIRMED TERMINAL_OFFLINE NO_ACCOUNT IDENTITY_MISMATCH
MASTER_ACCESS_REQUIRED RC91_AUTHENTICATION_FAILED PROBE_FAILED
ACCOUNT_IDENTITY_MISMATCH MASTER_PERMISSION_REQUIRED DRY_RUN_REQUIRED POLICY_INVALID
ACCOUNT_MODE_UNVERIFIED BRIDGE_ACCOUNT_MISSING CREDENTIAL_INVALID DEMO_CONNECTION_NOT_AUTHORIZED
DISPLAY_UNAVAILABLE HEDGING_ACCOUNT_REQUIRED MASTER_ACCESS_UNVERIFIED NON_ROOT_RUNTIME_REQUIRED
ORDERS_NOT_AUTHORIZED PROFILE_BINDING_CHANGED PROFILE_BRIDGE_MISMATCH PROFILE_BRIDGE_OFFSET_MISMATCH
PROFILE_CREDENTIAL_ID PROFILE_LOGIN PROFILE_PASSWORD_ENV PROFILE_ROLE PROFILE_SERVER PROFILE_SWITCH
PROFILE_TERMINAL PROFILE_VERSION RC91_READ_ONLY RC91_SAFETY SYMLINK_REJECTED SYSTEMD_NOTIFY_UNAVAILABLE
TERMINAL_AMBIGUOUS TERMINAL_ATTACHMENT_CHANGED TERMINAL_AUTOSTART_DISABLED TERMINAL_CGROUP_STATE_UNVERIFIED
TERMINAL_INVENTORY_UNVERIFIED TERMINAL_UNMANAGED UNKNOWN_ROLE USD_ACCOUNT_REQUIRED WINE_LIFECYCLE_BUSY
""".split())


def load_start():
    if (not START.is_file() or START.is_symlink() or START.stat().st_uid != 0
            or START.stat().st_mode & 0o077
            or hashlib.sha256(START.read_bytes()).hexdigest() != START_HASH):
        raise ValueError("START_TOOL_UNTRUSTED")
    spec = importlib.util.spec_from_file_location("diag_start", START)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def journal_codes(raw):
    counts = collections.Counter()
    unclassified = 0
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
            message = entry.get("MESSAGE")
            if not isinstance(message, str):
                continue
            doc = json.loads(message)
        except (ValueError, TypeError, AttributeError):
            continue
        if not isinstance(doc, dict) or doc.get("ok") is not False:
            continue
        code = doc.get("error")
        if isinstance(code, str) and code in CODES:
            counts[code] += 1
        else:
            unclassified += 1
    return counts, unclassified


def observer_state(check, runner):
    fields = ("LoadState,ActiveState,SubState,Result,UnitFileState,NRestarts,ExecMainCode,ExecMainStatus,"
              "NeedDaemonReload")
    raw = check.command("systemctl", "--system", "show", "--property=" + fields,
                        "linux-mt5-account-prop.service")
    state = dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)
    for key in fields.split(","):
        value = state.get(key, "")
        if not re.fullmatch("[a-zA-Z0-9_-]{1,32}", value):
            value = "UNVERIFIED"
        print("observer_" + key + "=" + value)
    return state


def run():
    start = load_start()
    install = start.load_install()
    s = install.load_successor()
    check, _, stage, _, _ = s.helpers()
    runner = check.coordinator()
    s.retired(s.previous(check, runner))
    stage.state(runner, install.START + [step for _, step in install.STEPS], None)
    check.local(runner)
    check.installed(runner)
    install.protected(check, runner)
    stop = s.load("stop")
    for role in start.ROLES:
        for index, name in enumerate(start.names(role)):
            value = check.unit(runner, name, index in (0, 3, 4))
            print(role, name, "state=" + value["ActiveState"])
    state = observer_state(check, runner)
    result = subprocess.run(("journalctl", "--boot", "--unit=linux-mt5-account-prop.service",
                             "--since", SINCE, "-n", "200", "-o", "json", "--no-pager"),
                            capture_output=True, text=True, timeout=30)
    if result.returncode:
        print("journal_status=UNAVAILABLE")
    else:
        counts, other = journal_codes(result.stdout)
        for code, count in sorted(counts.items()):
            print("observer_error=" + code, "count=" + str(count))
        print("observer_known_errors=" + str(sum(counts.values())),
              "observer_unclassified_errors=" + str(other))
    start.unit_guard(check, runner, "PROP")
    start.unit_guard(check, runner, "PERSONAL")
    start.cgroup(check, runner, "PROP")
    start.status(stop, runner, "PROP", True)
    start.status(stop, runner, "PERSONAL", False)
    if state.get("ActiveState") == "active" and state.get("SubState") == "running":
        if check.run("7.1", None) == 0:
            print("prop_observer_current_fresh_check=PASS")
    else:
        print("prop_observer_current_fresh_check=NOT_AVAILABLE")
    print("personal_start_requested=NO watchdog_start_requested=NO")
    return 3


def main():
    argparse.ArgumentParser(allow_abbrev=False).parse_args()
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    if (os.geteuid() != 0 or not ROOT.is_dir() or ROOT.is_symlink()
            or ROOT.stat().st_uid != 0 or ROOT.stat().st_mode & 0o777 != 0o700):
        raise ValueError("REPORT_DIRECTORY_UNTRUSTED")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="observer-7.1-", delete=False) as report:
        with contextlib.redirect_stdout(report), open(os.devnull, "w") as sink, contextlib.redirect_stderr(sink):
            print("UTC=" + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "mode=READ_ONLY_OBSERVER_DIAGNOSTIC", "target=" + SHA)
            try:
                fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    run()
                print("RESULT=REVIEW authorization=NONE")
                rc = 3
            except Exception as error:
                code = str(error)
                safe = type(error).__name__ in ("Halt", "Blocked", "ValueError")
                print("code=" + (code if safe and re.fullmatch("[A-Z][A-Z0-9_]{2,79}", code)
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
