"""Owner-authorized step 3.1 only, with private report and post-stage verification."""
import argparse
import base64
import contextlib
import datetime
import fcntl
import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path("/root/linux-mt5-reports")
STOP = Path("/root/mt5-stop-25.py")
STOP_HASH = "56d72afeeefecebf61f569c81d244915c06d66adbb47dd20fa4c88f75e4bd04d"


class Halt(Exception):
    pass


def require(ok, code):
    if not ok:
        raise Halt(code)


def load_stop():
    require(STOP.is_file() and not STOP.is_symlink() and STOP.stat().st_uid == 0
            and STOP.stat().st_mode & 0o077 == 0
            and hashlib.sha256(STOP.read_bytes()).hexdigest() == STOP_HASH,
            "STOP_TOOL_UNTRUSTED")
    spec = importlib.util.spec_from_file_location("stop_tool", STOP)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def state(runner, expected, next_step):
    result = runner.recovery()
    require(result["completed"] == expected and result["inflight"] is None
            and not result["rolled_back"] and result["next"] == next_step,
            "JOURNAL_REVIEW_NO_REPLAY")


def stage(stop, approved):
    check = stop.load_checks()
    runner = check.coordinator()
    if approved:
        state(runner, [], "staged")
        check.local(runner)
        check.services(runner, "2.5")
        check.rollback_gates(runner, False)
        check.deployment(runner, 0)
        require(all(stop.inspect(runner, r) == "stopped" for r in stop.ROLES),
                "TERMINALS_NOT_BOTH_STOPPED")
        marker = ROOT / ("attempt-3.1-" + runner.sha)
        require(not marker.exists() and not marker.is_symlink(),
                "PREVIOUS_ATTEMPT_INSPECT_ONLY")
        marker.mkdir(mode=0o700)
        state(runner, [], "staged")
        print("advance=staged REQUESTED", flush=True)
        result = runner.advance(authorized=True)
        require(result.get("step") == "staged" and result.get("source_sha") == runner.sha
                and result.get("result", {}).get("live_paths_changed") is False,
                "STAGE_RESULT_UNVERIFIED")
        print("advance=staged COMPLETED")
    state(runner, ["staged"], "quiesced")
    require(check.run("3.1", None) == 3, "STAGE_POSTCHECK_UNVERIFIED")
    print("stage_verified=YES journal_steps=1/9 evidence=NOT_WRITTEN")


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--approved-stage", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    require(os.geteuid() == 0 and ROOT.is_dir() and not ROOT.is_symlink()
            and ROOT.stat().st_uid == 0 and ROOT.stat().st_mode & 0o777 == 0o700,
            "REPORT_DIRECTORY_UNTRUSTED")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="stage-3.1-", delete=False) as report:
        with contextlib.redirect_stdout(report), open(os.devnull, "w") as sink, contextlib.redirect_stderr(sink):
            print("UTC=" + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "step=3.1 mode=" + ("STAGE" if args.approved_stage else "INSPECT"))
            try:
                fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    stage(load_stop(), args.approved_stage)
                print("RESULT=REVIEW authorization=NONE")
                rc = 3
            except Exception as error:
                allowed = {"SOURCE_DIRTY", "PROFILE_EXECUTION_HELD", "STAGING_EXISTS",
                           "SERVICE_MAINTENANCE_NOT_QUIESCENT", "JOURNAL_MISMATCH"}
                code = str(error)
                print("code=" + (code if isinstance(error, Halt) or code in allowed else type(error).__name__))
                print("RESULT=BLOCKED NO_RETRY")
                rc = 2
    raw = Path(report.name).read_bytes()
    sys.stdout.buffer.write(raw)
    if sys.stdout.isatty():
        sys.stdout.buffer.write(b"\033]52;c;" + base64.b64encode(raw) + b"\a")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
