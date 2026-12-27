"""Read-only admission checks for the 10a665e maintenance window."""
import base64
import contextlib
import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import tempfile

TARGET = "10a665ec8d5af86f1a10eee951c5b1ecdf8c3ed6"
CURRENT = "1f4bb6644aad9f227a0bd18388c85607c8a96d87"
ROOT = Path("/root/linux-mt5-reports")


def require(ok, code):
    if not ok:
        raise RuntimeError(code)


def load(name, digest):
    path = Path("/root") / name
    require(path.is_file() and not path.is_symlink() and path.stat().st_uid == 0
            and not path.stat().st_mode & 0o077 and hashlib.sha256(path.read_bytes()).hexdigest() == digest,
            "UNTRUSTED_TOOL")
    spec = importlib.util.spec_from_file_location(name.split(".")[0], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def topology(check, runner, role):
    wrapper = check.unit(runner, "linux-mt5-terminal@" + role + ".service", True)
    helper = check.unit(runner, "linux-mt5-terminal-start-" + role + ".service")
    expected = "failed" if role == "PERSONAL" else "active"
    require(wrapper["ActiveState"] == expected and helper["ActiveState"] == "active"
            and helper["SubState"] == "running", role + "_TOPOLOGY_CHANGED")
    timer = check.unit(runner, "linux-mt5-watchdog@" + role + ".timer", True)
    require(timer["ActiveState"] == "active", role + "_TIMER_INACTIVE")
    print(role, "wrapper=" + expected, "start=active")


def review():
    post = load("mt5-postboot-93.py", "6d2a43af54494132bdd76a8f3f3565baa903fc560254084cf791685212b505bf")
    start = load("mt5-start-7.py", "e65588a8198d8988242522933beba46638bae12475b0ef6d1cd661155c5357cb")
    post.review()
    successor = start.load_install().load_successor()
    check, _, stage, _, _ = successor.helpers()
    current = check.coordinator()
    require(current.sha == CURRENT, "BASELINE_CHANGED")
    check.local(current)
    check.helpers(current)
    current._verify_interrupted("adapter_installed")
    current._verify_interrupted("units_installed")
    for role in start.ROLES:
        start.unit_guard(check, current, role)
        topology(check, current, role)
        start.cgroup(check, current, role)
    check.SHA = TARGET
    check.SOURCE = successor.source(TARGET)
    # The coordinator is loaded from the installed review. Compare all its
    # package sources before reusing the interpreter for the new target.
    for folder in ("src/linux_mt5", "systemd"):
        def inventory(root):
            directory = root / folder
            return {p.relative_to(directory): hashlib.sha256(p.read_bytes()).digest()
                    for p in directory.rglob("*") if p.is_file() and not p.is_symlink()}
        require(inventory(current.source) == inventory(check.SOURCE), "PACKAGE_DIFF_REVIEW")
    candidate = check.coordinator()
    stage.state(candidate, [], "staged")
    require(not candidate.run_workspace.exists() and not candidate.run_workspace.is_symlink(),
            "CANDIDATE_WORKSPACE_EXISTS")
    check.local(candidate)
    check.rollback_gates(candidate, False)
    check.deployment(candidate, 0)
    check.services(candidate, "1")
    check.live(start.ROLES)
    print("new_journal=EMPTY runtime_payload=MATCH maintenance=NOT_STARTED")


def main():
    os.umask(0o077)
    require(os.geteuid() == 0 and not ROOT.is_symlink() and ROOT.stat().st_uid == 0
            and ROOT.stat().st_mode & 0o777 == 0o700, "REPORT_DIR_UNSAFE")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False, prefix="window-") as report:
        with contextlib.redirect_stdout(report):
            print("mode=ADMISSION target=" + TARGET)
            try:
                review()
                print("WINDOW_PREFLIGHT=PASS authorization=NONE")
                rc = 0
            except Exception as error:
                code = str(error)
                safe = type(error).__name__ in ("RuntimeError", "Blocked", "Halt", "ValueError")
                print("WINDOW_PREFLIGHT=BLOCKED code=" + (code if safe and 0 < len(code) < 90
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
