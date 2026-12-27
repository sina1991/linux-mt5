"""Coordinated 1f4bb66 to 10a665e installation with explicit ownership-helper verification."""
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
CURRENT = "1f4bb6644aad9f227a0bd18388c85607c8a96d87"
TARGET = "10a665ec8d5af86f1a10eee951c5b1ecdf8c3ed6"
FIX = "ba1356c08661db5c1226badf3646eeba60e222580c1bdc65aaeaeab0fa7b7bb3"
HELPER = Path("/usr/local/libexec/linux-mt5-accounts/start_preflight.py")


def require(ok, code):
    if not ok:
        raise RuntimeError(code)


def tools():
    path = Path("/root/mt5-install-56.py")
    require(path.is_file() and not path.is_symlink() and path.stat().st_uid == 0
            and not path.stat().st_mode & 0o077 and hashlib.sha256(path.read_bytes()).hexdigest()
            == "58d188d9ba068294e2073281824d5f68b388b09de164e976f1ecd6e81c6fc31c",
            "INSTALL_TOOL_UNTRUSTED")
    spec = importlib.util.spec_from_file_location("prior_install", path)
    install = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(install)
    successor = install.load_successor()
    check, stop, stage, _, _ = successor.helpers()
    old = check.coordinator()
    require(old.sha == CURRENT, "BASELINE_CHANGED")
    check.SHA, check.SOURCE = TARGET, successor.source(TARGET)
    runner = check.coordinator()
    require(runner.sha == TARGET, "TARGET_CHANGED")
    return install, check, stop, stage, old, runner


def verify_helper(install, runner, installed):
    source = runner.source / "deploy/accounts/start_preflight.py"
    staged = runner.staging / HELPER.relative_to("/")
    for path in (source, staged, HELPER) if installed else (source, staged):
        require(path.is_file() and not path.is_symlink() and path.stat().st_uid == 0
                and not path.stat().st_mode & 0o022 and install.digest(path) == FIX,
                "OWNERSHIP_HELPER_MISMATCH")
    if installed:
        print("ownership_helper=VERIFIED budget_seconds=15")


def advance(install, check, stop, stage, runner):
    steps = install.STEPS
    completed = list(install.START)
    markers = [ROOT / ("attempt-" + label + "-" + TARGET) for label, _ in steps]
    require(all(not p.exists() and not p.is_symlink() for p in markers), "PREVIOUS_ATTEMPT_INSPECT_ONLY")
    for index, (label, step) in enumerate(steps):
        stage.state(runner, completed, step)
        runner.safety()
        markers[index].mkdir(mode=0o700)
        print("step=" + label, "advance=" + step, "REQUESTED", flush=True)
        result = runner.advance(authorized=True)
        require(result.get("step") == step and result.get("source_sha") == TARGET, "ADVANCE_RESULT_UNVERIFIED")
        if step == "complete":
            require(result.get("result", {}).get("activated") is False, "ACTIVATION_UNVERIFIED")
        completed.append(step)
        stage.state(runner, completed, steps[index + 1][1] if index + 1 < len(steps) else None)
        require(check.run(label, None) == 0, "POSTCHECK_UNVERIFIED")
        if index >= 1:
            verify_helper(install, runner, True)
            runner._verify_interrupted("adapter_installed")
        if index >= 2:
            runner._verify_interrupted("units_installed")
        install.protected(check, runner)
        install.inventory(stop, runner)
        print("step=" + label, "PASS journal_steps=" + str(len(completed)) + "/9", flush=True)
    print("installation_verified=YES services_started=NO reboot=NO")


def run(mode):
    install, check, stop, stage, old, runner = tools()
    if mode not in ("install", "preflight"):
        require(check.run(mode, None) == 0, "CHECK_FAILED")
        if mode not in ("4", "5.1"):
            verify_helper(install, runner, True)
        install.protected(check, runner)
        install.inventory(stop, runner)
        return
    stage.state(runner, install.START, "cli_installed")
    require(check.run("4", None) == 0, "BACKUP_CHECK_FAILED")
    stage.state(old, install.START + [step for _, step in install.STEPS], None)
    check.installed(old)
    old._verify_interrupted("adapter_installed")
    old._verify_interrupted("units_installed")
    install.protected(check, runner)
    install.inventory(stop, runner)
    runner.safety()
    check.command(*runner.user_systemctl("show-environment"))
    install.source_access(check, runner, False)
    verify_helper(install, runner, False)
    print("baseline=PASS staged_fix=PASS")
    if mode == "install":
        advance(install, check, stop, stage, runner)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--approved-install", action="store_const", const="install", dest="mode")
    actions.add_argument("--check", choices=("4", "5.1", "5.2", "5.3", "6.1", "6.2", "6.3"), dest="mode")
    mode = parser.parse_args().mode or "preflight"
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    for name in ("LINUX_MT5_INSTALL_DIR", "PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE"):
        os.environ.pop(name, None)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    require(os.geteuid() == 0 and not ROOT.is_symlink() and ROOT.stat().st_uid == 0
            and ROOT.stat().st_mode & 0o777 == 0o700, "REPORT_DIR_UNSAFE")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False, prefix="patch-install-") as report:
        with contextlib.redirect_stdout(report):
            print("UTC=" + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "mode=" + mode, "target=" + TARGET)
            try:
                fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    run(mode)
                print("PATCH_RESULT=PASS")
                rc = 0
            except Exception as error:
                code = str(error)
                safe = type(error).__name__ in ("RuntimeError", "Blocked", "Halt", "ValueError")
                print("PATCH_RESULT=BLOCKED NO_RETRY code=" + (code if safe and 0 < len(code) < 90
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
