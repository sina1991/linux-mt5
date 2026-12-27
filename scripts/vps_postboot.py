"""Read-only postboot protection review for the installed 1f4bb66 deployment."""
import base64
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys
import tempfile

ROOT = Path("/root/linux-mt5-reports")
START = Path("/root/mt5-start-7.py")


class Blocked(Exception):
    pass


def require(ok, code):
    if not ok:
        raise Blocked(code)


def display(path, uid, user):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == uid and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size > 0
            and path.resolve() == path, "XAUTHORITY_UNSAFE")
    result = subprocess.run(["/usr/sbin/runuser", "-u", user, "--", "env", "-i",
                             "DISPLAY=:97", "XAUTHORITY=" + str(path), "/usr/bin/xdpyinfo"],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    require(result.returncode == 0, "DISPLAY_ACCESS_FAILED")


def compare(runner, digest, files, uid):
    auth = runner.config / "Xauthority"
    required = {auth, runner.config / "bridge.json", runner.admin / "policy.json"}
    for role in ("prop", "personal"):
        required.update((runner.admin / "accounts" / (role + ".json"),
                         runner.admin / "credentials" / (role + ".cred")))
    require(all(str(p.relative_to(runner.root)) in files for p in required), "BACKUP_INCOMPLETE")
    for rel, expected in files.items():
        path = runner.root / rel
        if not (path.is_relative_to(runner.config) or path.is_relative_to(runner.admin)):
            continue
        require(".." not in Path(rel).parts and not Path(rel).is_absolute(), "INVALID_PATH")
        if path == auth:
            display(path, uid, runner.user)
        else:
            require(path.resolve() == path and path.is_file() and digest(path) == expected,
                    "PROTECTED_CONFIG_CHANGED")


def review():
    require(START.is_file() and not START.is_symlink() and START.stat().st_uid == 0
            and not START.stat().st_mode & 0o077 and hashlib.sha256(START.read_bytes()).hexdigest()
            == "e65588a8198d8988242522933beba46638bae12475b0ef6d1cd661155c5357cb", "UNTRUSTED_TOOL")
    spec = importlib.util.spec_from_file_location("startup", START)
    start = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(start)
    install = start.load_install()
    successor = install.load_successor()
    check, _, stage, _, _ = successor.helpers()
    runner = check.coordinator()
    stage.state(runner, install.START + [step for _, step in install.STEPS], None)
    require(check.boot() == "2af0970cc88ea9b8", "BOOT_CHANGED")
    check.installed(runner)
    seal = json.loads((runner.run_workspace / "maintenance-evidence.json").read_text())
    require(seal["source_sha"] == runner.sha and seal["boot_id"] != runner.boot_id(),
            "POSTBOOT_CONTEXT_UNVERIFIED")
    check.trusted(runner.backup / "manifest.json")
    runner._verify_interrupted("backed_up")
    files = json.loads((runner.backup / "manifest.json").read_text())["files"]
    compare(runner, install.digest, files, pwd.getpwnam(runner.user).pw_uid)
    require(json.loads((runner.admin / "policy.json").read_text()).get("order_execution_authorized")
            is False, "TRADING_POLICY_REVIEW")
    print("backup=PASS protected_config=PASS display=PASS trading=OFF")
    check.live(("PROP", "PERSONAL"))
    for role in start.ROLES:
        unit = check.unit(runner, start.names(role)[0], True)
        print(role, "wrapper=" + unit["ActiveState"] + "/" + unit["SubState"])
    print("RESULT=REVIEW stage9=OPEN")


def main():
    os.umask(0o077)
    require(os.geteuid() == 0 and not ROOT.is_symlink() and ROOT.stat().st_uid == 0
            and stat.S_IMODE(ROOT.stat().st_mode) == 0o700, "REPORT_DIR_UNSAFE")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False, prefix="postboot-") as report:
        with contextlib.redirect_stdout(report):
            try:
                review()
            except Exception as error:
                print("RESULT=BLOCKED code=" + (str(error) if isinstance(error, Blocked)
                                                 else type(error).__name__))
    data = Path(report.name).read_bytes()
    sys.stdout.buffer.write(data)
    if sys.stdout.isatty():
        sys.stdout.buffer.write(b"\033]52;c;" + base64.b64encode(data) + b"\a")
    return 2 if b"RESULT=BLOCKED" in data else 3


if __name__ == "__main__":
    raise SystemExit(main())
