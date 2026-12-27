"""Owner steps 3.2 and 4: independent timed attestation, quiesce, verified backup."""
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
import sys
import tempfile
import time

ROOT = Path("/root/linux-mt5-reports")
STAGE = Path("/root/mt5-stage-31.py")
STAGE_HASH = "1b68443ccfdfecee689a2e02334d1424371c889367866cf6d0edc01dc8623717"


class Halt(Exception):
    pass


def require(condition, code):
    if not condition:
        raise Halt(code)


def load_stage():
    require(STAGE.is_file() and not STAGE.is_symlink() and STAGE.stat().st_uid == 0
            and STAGE.stat().st_mode & 0o077 == 0
            and hashlib.sha256(STAGE.read_bytes()).hexdigest() == STAGE_HASH,
            "STAGE_TOOL_UNTRUSTED")
    spec = importlib.util.spec_from_file_location("stage_tool", STAGE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def attestation(sha, ask, clock=time.time, monotonic=time.monotonic):
    require(ask("Independent device ready; all other writers paused. Type READY to begin: ") == "READY",
            "OWNER_ATTESTATION_CANCELLED")
    # Conservative capture bound: immediately BEFORE either fresh observation.
    start, tick = clock(), monotonic()
    confirmed = {}
    accounts = {}
    for role in ("PROP", "PERSONAL"):
        response = ask(f"Now refresh {role} on independent device. Match account and server; "
                       "verify connected, zero positions and zero orders. Type YES only if all true: ")
        require(response == "YES", role + "_OBSERVATION_NOT_ATTESTED")
        confirmed[role] = clock()
        accounts[role] = dict(positions=0, orders=0, identity_verified=True, fresh=True)
    elapsed = monotonic() - tick
    wall = confirmed["PERSONAL"] - start
    require(0 <= confirmed["PROP"] - start <= wall <= 60 and 0 <= elapsed <= 60
            and abs(wall - elapsed) < 2, "EXPOSURE_EVIDENCE_EXPIRED_OR_CLOCK_CHANGED")
    return dict(schema=1, source_sha=sha, captured_at=start, accounts=accounts,
                attestation=dict(source="owner_independent_device",
                                 capture_bound="before_first_fresh_observation",
                                 confirmed_at=confirmed))


def marker(runner, step):
    path = ROOT / ("attempt-" + step + "-" + runner.sha)
    require(not path.exists() and not path.is_symlink(), "PREVIOUS_ATTEMPT_INSPECT_ONLY")
    path.mkdir(mode=0o700)


def save_evidence(evidence):
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="broker-evidence-", suffix=".json",
                                     delete=False) as file:
        json.dump(evidence, file, allow_nan=False)
        file.flush()
        os.fsync(file.fileno())
        return file.name


def run(stage, approved, ask):
    stop = stage.load_stop()
    check = stop.load_checks()
    runner = check.coordinator()
    if approved:
        stage.state(runner, ["staged"], "quiesced")
        require(check.run("3.1", None) == 3, "STAGED_POSTCHECK_UNVERIFIED")
        check.rollback_gates(runner, False)
        require(all(stop.inspect(runner, role) == "stopped" for role in stop.ROLES),
                "TERMINALS_NOT_BOTH_STOPPED")
        # Early feasibility test. Coordinator repeats it under its own lock.
        runner.backup_preflight()
        print("backup_preflight=PASS", flush=True)
        require(not (ROOT / ("attempt-3.2-" + runner.sha)).exists(), "PREVIOUS_ATTEMPT_INSPECT_ONLY")
        evidence = attestation(runner.sha, ask)
        runner.evidence = save_evidence(evidence)
        stage.state(runner, ["staged"], "quiesced")
        marker(runner, "3.2")
        print("advance=quiesced REQUESTED", flush=True)
        result = runner.advance(authorized=True)
        require(result.get("step") == "quiesced" and result.get("source_sha") == runner.sha,
                "QUIESCE_RESULT_UNVERIFIED")
        # Later steps use the sealed evidence rather than the expiring input.
        runner.evidence = None
        stage.state(runner, ["staged", "quiesced"], "backed_up")
        require(check.run("3.2", None) == 0, "QUIESCE_POSTCHECK_UNVERIFIED")
        print("quiesce_verified=YES journal_steps=2/9", flush=True)
        # No installation follows. Backup is separately journaled and tested.
        marker(runner, "4")
        stage.state(runner, ["staged", "quiesced"], "backed_up")
        print("advance=backed_up REQUESTED", flush=True)
        result = runner.advance(authorized=True)
        require(result.get("step") == "backed_up" and result.get("source_sha") == runner.sha
                and result.get("result", {}).get("credentials_preserved_as_ciphertext") is True
                and result["result"].get("state_preserved") is True, "BACKUP_RESULT_UNVERIFIED")
    state = runner.recovery()
    require(state["inflight"] is None and not state["rolled_back"], "JOURNAL_REVIEW_NO_REPLAY")
    if state["completed"] == ["staged", "quiesced"]:
        require(check.run("3.2", None) == 0, "QUIESCE_POSTCHECK_UNVERIFIED")
        print("quiesce_verified=YES backup=NOT_COMPLETED")
        return 3
    stage.state(runner, ["staged", "quiesced", "backed_up"], "cli_installed")
    require(check.run("4", None) == 0, "BACKUP_POSTCHECK_UNVERIFIED")
    print("backup_verified=YES journal_steps=3/9 installation=NOT_STARTED")
    return 0


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--approved-quiesce-backup", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    require(os.geteuid() == 0 and ROOT.is_dir() and not ROOT.is_symlink()
            and ROOT.stat().st_uid == 0 and ROOT.stat().st_mode & 0o777 == 0o700,
            "REPORT_DIRECTORY_UNTRUSTED")
    def ask(prompt):
        # Do not log prompts or responses, and never read piped confirmations.
        with open("/dev/tty", "w") as output, open("/dev/tty", "r") as source:
            output.write("\n" + prompt)
            output.flush()
            return source.readline().strip()
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="quiesce-backup-", delete=False) as report:
        with contextlib.redirect_stdout(report), open(os.devnull, "w") as sink, contextlib.redirect_stderr(sink):
            print("UTC=" + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "steps=3.2,4 mode=" + ("ADVANCE" if args.approved_quiesce_backup else "INSPECT"))
            try:
                fd = os.open(ROOT / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    rc = run(load_stage(), args.approved_quiesce_backup, ask)
                print("RESULT=" + ("PASS" if rc == 0 else "REVIEW") + " authorization=NONE")
            except Exception as error:
                allowed = {"BACKUP_EXISTS", "BACKUP_SPACE_INSUFFICIENT", "BACKUP_SYMLINK_REJECTED",
                           "BACKUP_SOURCE_UNSAFE", "EXPOSURE_EVIDENCE_EXPIRED", "EXPOSURE_EVIDENCE_INVALID",
                           "PROFILE_EXECUTION_HELD", "MAINTENANCE_EVIDENCE_INVALID",
                           "BACKUP_CHECKSUM_MISMATCH", "ENABLEMENT_LINK_CHANGED",
                           "SERVICE_MAINTENANCE_NOT_QUIESCENT"}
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
