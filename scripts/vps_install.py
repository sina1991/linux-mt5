"""Owner-authorized coordinated steps 5–6; verify each stage, never start services."""
import argparse
import base64
import contextlib
import datetime
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import tempfile

ROOT = Path("/root/linux-mt5-reports")
SUCCESSOR = Path("/root/mt5-successor-tty.py")
SUCCESSOR_HASH = "b67d5b291dafb9d352d603b2023f980c76729e1e94b6fba6047c39c0fef51bf7"
SHA = "1f4bb6644aad9f227a0bd18388c85607c8a96d87"
BASELINE = {
    "src/linux_mt5/bridge/windows_process.py": "7c9e56b8eaa074b9834d842bd2651ee0139915bab45f68eff353bdf2af77a959",
    "src/linux_mt5/management_cli.py": "cc9623e4b8c9800286fb2b99c364f19501af7190511599239b6a5c4e3162a82d",
}
STEPS = (("5.1", "cli_installed"), ("5.2", "adapter_installed"), ("5.3", "units_installed"),
         ("6.1", "migrated"), ("6.2", "verified"), ("6.3", "complete"))
START = ["staged", "quiesced", "backed_up"]


class Halt(Exception):
    pass


def require(condition, code):
    if not condition:
        raise Halt(code)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_successor():
    require(SUCCESSOR.is_file() and not SUCCESSOR.is_symlink() and SUCCESSOR.stat().st_uid == 0
            and SUCCESSOR.stat().st_mode & 0o077 == 0 and digest(SUCCESSOR) == SUCCESSOR_HASH,
            "SUCCESSOR_TOOL_UNTRUSTED")
    spec = importlib.util.spec_from_file_location("install_successor", SUCCESSOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    require(mod.NEW == SHA, "SOURCE_SHA_MISMATCH")
    return mod


def source_entry(path, tracked, source):
    info = path.lstat()
    directory = stat.S_ISDIR(info.st_mode)
    require(info.st_uid == 0 and not info.st_mode & 0o7022 and
            (directory or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                           and path.relative_to(source).as_posix() in tracked)),
            "SOURCE_ACCESS_PATH_UNTRUSTED")
    return directory


def source_paths(runner):
    src = runner.source
    raw = subprocess.check_output(("/usr/bin/git", "-C", str(src), "ls-files", "-z"))
    tracked = {os.fsdecode(p) for p in raw.split(b"\0") if p}
    paths = {src, src / "scripts", src / "scripts/deploy.py", src / "src"}
    for name in ("trade", "mt5", "mt5-admin", "mt5-dashboard"):
        paths.add(src / name)
    for dirname in ("src/linux_mt5", "systemd"):
        tree = src / dirname
        require(source_entry(tree, tracked, src) and tree.is_dir(), "SOURCE_TREE_MISSING")
        paths.add(tree)
        paths.update(tree.rglob("*"))
    result = []
    for path in sorted(paths, key=lambda p: (len(p.parts), str(p))):
        directory = source_entry(path, tracked, src)
        result.append((path, directory))
    expected = {p for p in tracked if p.startswith(("src/linux_mt5/", "systemd/"))}
    require(expected.issubset({p.relative_to(src).as_posix() for p, d in result if not d}),
            "SOURCE_TRACKED_FILE_MISSING")
    return result


def runtime_access(runner, entries):
    # The runtime user's actual effective access, not root's mode-bit guess.
    code = ("import os,sys; a=sys.argv[1:]; "
            "raise SystemExit(0 if all(os.access(a[i+1],int(a[i])) "
            "for i in range(0,len(a),2)) else 1)")
    argv = [arg for path, mode in entries for arg in (str(mode), str(path))]
    result = subprocess.run(("/usr/sbin/runuser", "-u", runner.user, "--",
                             "/usr/bin/python3", "-I", "-B", "-c", code, *argv),
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    return result.returncode == 0


def source_access(check, runner, approved):
    require(runner.user == "mt5-linux", "RUNTIME_USER_CHANGED")
    entries = source_paths(runner)
    require(runtime_access(runner, [(p, os.X_OK) for p in runner.source.parents]),
            "SOURCE_PARENT_RUNTIME_ACCESS_BLOCKED")
    access = [(p, os.R_OK | os.X_OK if directory else os.R_OK) for p, directory in entries]
    if runtime_access(runner, access):
        print("source_runtime_access=PASS permissions_changed=NO")
        return
    require(approved, "SOURCE_RUNTIME_ACCESS_BLOCKED")
    # Only the reviewed source payload; retain root owner, no group/other writes,
    # no changes to .git, credentials, parent dirs, or deployed paths.
    gid = pwd.getpwnam(runner.user).pw_gid
    require(gid != 0, "RUNTIME_GROUP_UNSAFE")
    for path, directory in entries:
        info = path.lstat()
        require(info.st_uid == 0 and not info.st_mode & 0o7022 and not path.is_symlink(),
                "SOURCE_ACCESS_PATH_CHANGED")
        mode = stat.S_IMODE(info.st_mode) | (0o050 if directory else 0o040)
        os.chown(path, -1, gid)
        os.chmod(path, mode)
    require(runtime_access(runner, access), "SOURCE_RUNTIME_ACCESS_BLOCKED")
    check.coordinator()  # reverify exact SHA and clean checkout after mode/group changes
    print("source_runtime_access=PASS permissions_changed=YES root_ownership_preserved=YES")


def baseline(runner):
    current = runner.home / ".local/opt/linux-mt5/current"
    require(all((current / path).is_file() and digest(current / path) == value
                for path, value in BASELINE.items()), "BASELINE_CODE_MISMATCH")
    print("installed_baseline=PASS")


def protected(check, runner):
    manifest = json.loads((runner.backup / "manifest.json").read_text())
    prefixes = tuple(str(path.relative_to("/")) + "/" for path in (runner.admin, runner.config))
    protected_paths = {rel: value for rel, value in manifest["files"].items()
                       if rel.startswith(prefixes)}
    required = {str((runner.admin / "policy.json").relative_to("/"))}
    for role in ("prop", "personal"):
        required.update(str((runner.admin / name).relative_to("/")) for name in
                        ("accounts/" + role + ".json", "credentials/" + role + ".cred"))
    require(required.issubset(protected_paths), "PROTECTED_BACKUP_INCOMPLETE")
    for rel, expected in protected_paths.items():
        path = runner.root / rel
        require(path.is_file() and not path.is_symlink() and digest(path) == expected,
                "PROTECTED_CONFIG_CHANGED")
    policy = json.loads((runner.admin / "policy.json").read_text())
    require(policy.get("order_execution_authorized") is False, "TRADING_AUTHORIZATION_NOT_OFF")
    for account in runner.health()["accounts"].values():
        require(account.get("profile") is True and account.get("enabled") is True
                and account.get("dry_run") is True and account.get("credential_present") is True,
                "ACCOUNT_PROTECTION_CHANGED")
    socket = check.unit(runner, "linux-mt5-dashboard.socket")
    require(socket["ActiveState"] == "active" and socket.get("SubState") == "listening"
            and socket.get("UnitFileState") == "enabled", "DASHBOARD_SOCKET_UNAVAILABLE")
    print("protected_config=PASS dry_run=ON trading_authorization=OFF dashboard_socket=PASS")


def inventory(stop, runner):
    require(all(stop.inspect(runner, role) == "stopped" for role in stop.ROLES),
            "TERMINALS_NOT_BOTH_STOPPED")


def install(check, stop, stage, runner, approved):
    stage.state(runner, START, "cli_installed")
    require(check.run("4", None) == 0, "BACKUP_POSTCHECK_UNVERIFIED")
    baseline(runner)
    protected(check, runner)
    inventory(stop, runner)
    runner.safety()
    check.command(*runner.user_systemctl("show-environment"))
    print("user_systemd_bus=PASS")
    markers = [ROOT / ("attempt-" + label + "-" + SHA) for label, _ in STEPS]
    require(all(not p.exists() and not p.is_symlink() for p in markers),
            "PREVIOUS_ATTEMPT_INSPECT_ONLY")
    source_access(check, runner, approved)
    if not approved:
        print("preflight=PASS installation=NOT_STARTED")
        return 3
    expected = list(START)
    for index, (label, step) in enumerate(STEPS):
        stage.state(runner, expected, step)
        runner.safety()
        markers[index].mkdir(mode=0o700)
        print("advance=" + step + " REQUESTED", flush=True)
        result = runner.advance(authorized=True)
        require(result.get("step") == step and result.get("source_sha") == SHA,
                "ADVANCE_RESULT_UNVERIFIED")
        if step == "complete":
            require(result.get("result", {}).get("activated") is False, "ACTIVATION_UNVERIFIED")
        expected.append(step)
        stage.state(runner, expected, STEPS[index + 1][1] if index + 1 < len(STEPS) else None)
        require(check.run(label, None) == 0, "POSTCHECK_UNVERIFIED")
        protected(check, runner)
        inventory(stop, runner)
        print("step=" + label + " PASS journal_steps=" + str(len(expected)) + "/9", flush=True)
    print("installation_verified=YES journal_steps=9/9 services_started=NO reboot=NO")
    return 0


def run(mode):
    s = load_successor()
    check, stop, stage, _, _ = s.helpers()
    runner = check.coordinator()
    s.retired(s.previous(check, runner))
    if mode in ("preflight", "install"):
        return install(check, stop, stage, runner, mode == "install")
    rc = check.run(mode, None)
    if rc == 0:
        protected(check, runner)
        inventory(stop, runner)
    return rc


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--approved-install", action="store_const", const="install", dest="mode")
    actions.add_argument("--check", choices=("4", *[label for label, _ in STEPS]), dest="mode")
    args = parser.parse_args()
    mode = args.mode or "preflight"
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    for name in ("LINUX_MT5_INSTALL_DIR", "PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE"):
        os.environ.pop(name, None)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    require(os.geteuid() == 0 and ROOT.is_dir() and not ROOT.is_symlink()
            and ROOT.stat().st_uid == 0 and ROOT.stat().st_mode & 0o777 == 0o700,
            "REPORT_DIRECTORY_UNTRUSTED")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="install-5-6-", delete=False) as report:
        with contextlib.redirect_stdout(report), open(os.devnull, "w") as sink, contextlib.redirect_stderr(sink):
            print("UTC=" + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "mode=" + mode, "target=" + SHA)
            try:
                fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    rc = run(mode)
                print("RESULT=" + ("PASS" if rc == 0 else "REVIEW" if rc == 3 else "BLOCKED") +
                      " authorization=NONE")
            except Exception as error:
                # Do not log subprocess arguments, tracebacks, paths or private data.
                code = str(error)
                safe = isinstance(error, Halt) or type(error).__name__ in ("Halt", "Blocked") or (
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
