"""Owner-authorized transition to the reviewed dashboard-socket fix; no installation."""
import argparse
import base64
import contextlib
import datetime
import fcntl
import hashlib
import importlib.util
import os
from pathlib import Path
import select
import sys
import tempfile
import termios
from types import SimpleNamespace

OLD = "c46dd87fcfdf0699dd61b5c4df9cf742bd16417c"
NEW = "1f4bb6644aad9f227a0bd18388c85607c8a96d87"
BASE = Path("/opt/linux-mt5")
ROOT = Path("/root/linux-mt5-reports")
HASHES = {
    "check": "7e209920f0b77caa6111ae9bf2f8e53982e8b658bdfe735694bb003645c9bf35",
    "stop": "56d72afeeefecebf61f569c81d244915c06d66adbb47dd20fa4c88f75e4bd04d",
    "stage": "1b68443ccfdfecee689a2e02334d1424371c889367866cf6d0edc01dc8623717",
    "backup": "755fc5430802dd4fb99d20c7c8e74c7b355fdac4002708482b4abc38499b1c11",
}


class Halt(Exception):
    pass


def require(ok, code):
    if not ok:
        raise Halt(code)


def source(sha):
    return BASE / ("review-" + sha)


def trusted(path):
    for p in (path, *path.parents):
        info = p.lstat()
        require(not p.is_symlink() and info.st_uid == 0 and not info.st_mode & 0o022,
                "UNTRUSTED_PATH")


def load(name):
    path = source(NEW) / "scripts" / ("vps_" + name + ".py")
    trusted(path)
    require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == HASHES[name],
            "HELPER_HASH_MISMATCH")
    spec = importlib.util.spec_from_file_location("successor_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def helpers():
    check = load("check")
    check.SHA, check.SOURCE = NEW, source(NEW)
    check.coordinator()  # verify exact new checkout before importing the other helpers
    stop, stage, backup = (load(n) for n in ("stop", "stage", "backup"))
    stop_proxy = SimpleNamespace(ROLES=stop.ROLES, inspect=stop.inspect, load_checks=lambda: check)
    stage_proxy = SimpleNamespace(load_stop=lambda: stop_proxy, state=stage.state)
    return check, stop_proxy, stage, stage_proxy, backup


def previous(check, runner):
    old_source = source(OLD)
    check.trusted(old_source, True)
    check.trusted(old_source / ".git", True)
    git = ("/usr/bin/git", "-C", str(old_source))
    require(check.command(*git, "rev-parse", "HEAD") == OLD and
            not check.command(*git, "status", "--porcelain"), "OLD_SOURCE_UNVERIFIED")
    for folder in ("src", "deploy/accounts", "systemd"):
        check.trusted(old_source / folder, True)
        for path in (old_source / folder).rglob("*"):
            check.trusted(path, path.is_dir())
    return type(runner)(old_source, OLD)


def retired(old):
    state = old.recovery()
    require(state.get("abandoned_staged") == NEW and state["completed"] == ["staged"]
            and state["next"] is None and state["inflight"] is None and not state["rolled_back"],
            "OLD_RETIREMENT_UNVERIFIED")
    print("old_staged_retired=YES old_staging_preserved=YES")


def transition(check, stop, stage, old, runner):
    stage.state(old, ["staged"], "quiesced")
    stage.state(runner, [], "staged")
    require(not runner.run_workspace.exists() and not runner.run_workspace.is_symlink(),
            "SUCCESSOR_WORKSPACE_EXISTS")
    check.local(runner)
    check.services(runner, "2.5")
    check.rollback_gates(runner, False)
    check.deployment(old, 1)
    check.deployment(runner, 0)
    require(all(stop.inspect(runner, role) == "stopped" for role in stop.ROLES),
            "TERMINALS_NOT_BOTH_STOPPED")
    base = Path("/etc/systemd/system")
    runner.systemd_enablement_target(base / "sockets.target.wants/linux-mt5-dashboard.socket", base)
    print("dashboard_socket_policy=PASS")
    marker = ROOT / ("attempt-successor-" + NEW)
    require(not marker.exists() and not marker.is_symlink(), "PREVIOUS_ATTEMPT_INSPECT_ONLY")
    marker.mkdir(mode=0o700)
    print("retire_old_staged=REQUESTED", flush=True)
    result = runner.supersede_staged(source(OLD), OLD, authorized=True)
    require(result == {"abandoned_staged": OLD, "successor_sha": NEW,
                       "live_paths_changed": False, "successor_started": False},
            "RETIREMENT_RESULT_UNVERIFIED")
    retired(old)
    stage.stage(stop, True)


def run(mode, ask):
    check, stop, stage, stage_proxy, backup = helpers()
    runner = check.coordinator()
    old = previous(check, runner)
    for label, item in (("old", old), ("new", runner)):
        state = item.recovery()
        print(label + "_journal_steps=" + str(len(state["completed"])),
              "inflight=" + ("YES" if state["inflight"] else "NO"),
              "rolled_back=" + ("YES" if state["rolled_back"] else "NO"),
              "retired=" + ("YES" if state.get("abandoned_staged") else "NO"))
    if mode == "transition":
        transition(check, stop, stage, old, runner)
        return 3
    if mode == "backup":
        retired(old)
        stage.state(runner, ["staged"], "quiesced")
        for path in (ROOT / ("attempt-3.2-" + NEW),
                     ROOT / ("attempt-4-" + NEW),
                     runner.run_workspace / "maintenance-evidence.json"):
            require(not path.exists() and not path.is_symlink(),
                    "PREVIOUS_ATTEMPT_INSPECT_ONLY")
        print("previous_attempt_check=PASS")
        return backup.run(stage_proxy, True, ask)
    if mode == "inspect":
        check.local(runner)
        return 3
    retired(old)
    return check.run(mode, None)


def ask(prompt):
    with open("/dev/tty", "w") as out, open("/dev/tty", "r") as inp:
        require(os.isatty(inp.fileno()) and os.isatty(out.fileno()), "OWNER_TTY_REQUIRED")
        # Discard queued pasted commands, then explicitly ask for new input.
        termios.tcflush(inp.fileno(), termios.TCIFLUSH)
        out.write("\n[OWNER INPUT REQUIRED] " + prompt + "\n> ")
        out.flush()
        require(bool(select.select([inp], [], [], 120)[0]), "OWNER_INPUT_TIMEOUT")
        value = inp.readline()
        require(value != "", "OWNER_INPUT_EOF")
        return value.strip()


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--approved-transition", action="store_const", const="transition", dest="mode")
    actions.add_argument("--approved-backup", action="store_const", const="backup", dest="mode")
    actions.add_argument("--check", choices=("3.1", "3.2", "4"), dest="mode")
    args = parser.parse_args()
    mode = args.mode or "inspect"
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    require(os.geteuid() == 0 and ROOT.is_dir() and not ROOT.is_symlink()
            and ROOT.stat().st_uid == 0 and ROOT.stat().st_mode & 0o777 == 0o700,
            "REPORT_DIRECTORY_UNTRUSTED")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="successor-", delete=False) as report:
        with contextlib.redirect_stdout(report), open(os.devnull, "w") as sink, contextlib.redirect_stderr(sink):
            print("UTC=" + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "mode=" + mode, "target=" + NEW)
            try:
                fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    rc = run(mode, ask)
                print("RESULT=" + ("PASS" if rc == 0 else "REVIEW" if rc == 3 else "BLOCKED") +
                      " authorization=NONE")
            except Exception as error:
                # Only reviewed, non-sensitive diagnostic codes may leave the VPS.
                code = str(error)
                allowed = {"BACKUP_SYMLINK_REJECTED", "BACKUP_SPACE_INSUFFICIENT",
                           "BACKUP_EXISTS", "PROFILE_EXECUTION_HELD", "STAGED_ABANDONMENT_NOT_ALLOWED",
                           "STAGED_ABANDONMENT_ARTIFACT_EXISTS", "SERVICE_MAINTENANCE_NOT_QUIESCENT",
                           "EXPOSURE_EVIDENCE_EXPIRED", "STAGED_RENDER_MISMATCH"}
                safe = (isinstance(error, Halt) or type(error).__module__.startswith("successor_")
                        or code in allowed)
                print("code=" + (code if safe and len(code) < 100 and
                                 all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-" for c in code)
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
