"""Coordinated SHA-pinned maintenance; explicit, auditable steps and safe offline plans.

All host mutations are opt-in. No trading commands, automatic adoption or
credential plaintext handling. Cross-manager updates are NOT atomic.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import grp
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from .deployment_policy import ROLES, read_ledger, validate_exposure, safe_migration
from .deployment_journal import Journal, write

CHECKED_CODE = ("src/linux_mt5/bridge/time_manager.py",
                "src/linux_mt5/bridge/terminal_policy.py",
                "src/linux_mt5/bridge/desired_state.py",
                "src/linux_mt5/ops/deployment_policy.py",
                "scripts/deploy.py", "deploy/accounts/install.py")


def fingerprint(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified_source(path, sha, production=False):
    path = Path(path).resolve(strict=True)
    actual = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
    if actual != sha or len(sha) != 40:
        raise ValueError("SOURCE_SHA_MISMATCH")
    if subprocess.check_output(["git", "-C", str(path), "status", "--porcelain"], text=True):
        raise ValueError("SOURCE_DIRTY")
    if production:
        for directory in (path, *path.parents):
            if directory == Path("/"):
                break
            info = directory.stat()
            if info.st_uid != 0 or info.st_mode & 0o022:
                raise ValueError("SOURCE_NOT_ADMIN_OWNED")
    for item in CHECKED_CODE:
        file = path/item
        if not file.is_file() or file.is_symlink():
            raise ValueError("SOURCE_FILE_INVALID")
    return path


def backup_database(src, dst):
    source = sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        target = sqlite3.connect(dst)
        try:
            source.backup(target)
            target.execute("PRAGMA journal_mode=DELETE")
        finally:
            target.close()
    finally:
        source.close()
    read_ledger(dst)
    dst.chmod(0o600)


def safe_copy(src, dst):
    if src.is_symlink() or not src.is_file() or dst.exists() or dst.is_symlink():
        raise ValueError("UNSAFE_BACKUP_FILE")
    dst.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    shutil.copyfile(src, dst, follow_symlinks=False)
    dst.chmod(0o600)
    return fingerprint(dst)


def render_isolated(source, destination, uid, group, home, display):
    """Use actual account adapter renderer and user-unit templates, but never live paths."""
    spec = importlib.util.spec_from_file_location("coordinated_renderer", source/"deploy/accounts/install.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    paths = []
    for dest, rendered in mod.render("linux-mt5", group, uid, str(home), display):
        if not dest.is_absolute():
            raise ValueError("UNSAFE_RENDER_DESTINATION")
        target = destination/dest.relative_to("/")
        target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        target.write_text(rendered)
        target.chmod(0o600)
        paths.append(str(dest))
    for src in sorted((source/"systemd").glob("linux-mt5-*")):
        if src.suffix not in (".service", ".timer"):
            continue
        target = destination/home.relative_to("/")/".config/systemd/user"/src.name
        target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        target.write_bytes(src.read_bytes())
        target.chmod(0o600)
        paths.append(str(home/".config/systemd/user"/src.name))
    return paths


class Coordinator:
    """One maintenance stage per invocation; interrupted stages never auto-replay."""
    def __init__(self, source, sha, root="/", evidence=None):
        self.root = Path(root).resolve()
        self.live = self.root == Path("/")
        self.source = verified_source(source, sha, production=self.live)
        self.sha = sha
        self.evidence = evidence
        self.home = self.root/"home/linux-mt5"
        self.state = self.home/".local/state/linux-mt5"
        self.config = self.home/".config/linux-mt5"
        self.admin = self.root/"etc/linux-mt5"
        self.workspace = self.root/"var/lib/linux-mt5-deployment"
        self.staging = self.workspace/"staging"
        self.backup = self.workspace/"backup"
        self.journal = Journal(self.workspace/"journal.json", sha)

    def ledgers(self):
        return [p for p in (self.state/"simulator.sqlite", self.state/"broker/simulator.sqlite") if p.is_file()]

    def plan(self):
        """Read-only; reports unknown independent broker status as unknown."""
        ledgers = {str(p.relative_to(self.root)): read_ledger(p) for p in self.ledgers()}
        roles = {}
        for role in ROLES:
            profile = self.admin/"accounts"/(role.lower()+".json")
            credential = self.admin/"credentials"/(role.lower()+".cred")
            roles[role] = {"profile_present": profile.is_file(),
                           "encrypted_credential_present": credential.is_file(),
                           "broker_connected": None, "exposure_verified": False}
        return {"source_sha": self.sha, "read_only": True, "ledgers": ledgers,
                "fresh_install": not bool(ledgers),
                "roles": roles,
                "code_fingerprints": {x: fingerprint(self.source/x) for x in CHECKED_CODE},
                "adoption": "forbidden", "live_broker_verified": False}

    def safety(self):
        if self.live:
            if os.geteuid() != 0:
                raise ValueError("ROOT_REQUIRED")
            if not self.evidence:
                raise ValueError("INDEPENDENT_EXPOSURE_EVIDENCE_REQUIRED")
        for db in self.ledgers():
            read_ledger(db)
        if self.evidence:
            if Path(self.evidence).is_symlink():
                raise ValueError("EVIDENCE_SYMLINK")
            value = json.loads(Path(self.evidence).read_text())
            validate_exposure(value, self.sha, time.time())

    def stage(self):
        if self.staging.exists() or self.staging.is_symlink():
            raise ValueError("STAGING_EXISTS")
        uid = pwd.getpwnam("linux-mt5").pw_uid if self.live else 1000
        group = grp.getgrgid(pwd.getpwnam("linux-mt5").pw_gid).gr_name if self.live else "linux-mt5"
        temp = Path(tempfile.mkdtemp(dir=self.workspace, prefix="stage-"))
        try:
            result = render_isolated(self.source, temp, uid, group, Path("/home/linux-mt5"), ":97")
            temp.rename(self.staging)
        except BaseException:
            shutil.rmtree(temp)
            raise
        return {"staged_files": len(result), "live_paths_changed": False}

    def snapshot(self):
        """Online SQLite copies after quiesce; protected configs and ciphertext copied."""
        if self.backup.exists() or self.backup.is_symlink():
            raise ValueError("BACKUP_EXISTS")
        temp = Path(tempfile.mkdtemp(dir=self.workspace, prefix="backup-"))
        hashes = {}
        try:
            for db in self.ledgers():
                rel = db.relative_to(self.root)
                target = temp/rel
                target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                backup_database(db, target)
                hashes[str(rel)] = fingerprint(target)
            bases = (self.config, self.admin, self.home/".config/systemd/user",
                     self.root/"etc/systemd/system", self.root/"usr/local/libexec/linux-mt5-accounts")
            for base in bases:
                if not base.exists():
                    continue
                if base.is_symlink() or not base.is_dir():
                    raise ValueError("BACKUP_SOURCE_UNSAFE")
                for item in base.rglob("*"):
                    if item.is_symlink():
                        raise ValueError("BACKUP_SYMLINK_REJECTED")
                    if not item.is_file():
                        continue
                    if base in (bases[2], bases[3]) and not item.name.startswith("linux-mt5-"):
                        continue
                    rel = item.relative_to(self.root)
                    hashes[str(rel)] = safe_copy(item, temp/rel)
            write(temp/"manifest.json", {"schema": 1, "files": hashes})
            temp.rename(self.backup)
        except BaseException:
            shutil.rmtree(temp)
            raise
        return {"file_count": len(hashes), "state_preserved": True,
                "credentials_preserved_as_ciphertext": True}

    def command(self, *args):
        if not self.live:
            return {"offline_only": list(args)}
        subprocess.run(args, check=True, stdout=subprocess.DEVNULL, timeout=180)
        return {"completed": True}

    def health(self):
        details = {}
        for role in ROLES:
            file = self.admin/"accounts"/(role.lower()+".json")
            credential = self.admin/"credentials"/(role.lower()+".cred")
            if file.is_file() and not file.is_symlink():
                value = json.loads(file.read_text())
                details[role] = {"profile": True, "enabled": value.get("enabled"),
                                 "dry_run": value.get("dry_run"),
                                 "credential_present": credential.is_file(),
                                 "connected": None, "terminal_managed": None}
            else:
                details[role] = {"profile": False, "connected": None, "terminal_managed": None}
        return {"source_sha": self.sha, "accounts": details, "broker_verified": False,
                "requires_independent_A3_checks": True, "local_checks_passed": True}

    def advance(self, authorized=False):
        if not authorized:
            raise ValueError("EXPLICIT_MAINTENANCE_AUTHORIZATION_REQUIRED")
        self.safety()
        with self.journal.lock():
            step = self.journal.next()
            if step is None:
                return {"complete": True, "source_sha": self.sha}
            self.journal.begin(step)
            # Errors leave in-flight stage for explicit A1/A3 recovery; never blindly retry.
            if step == "staged":
                result = self.stage()
            elif step == "quiesced":
                for role in ("prop", "personal"):
                    self.command("systemctl", "stop", "linux-mt5-account-"+role+".service")
                for role in ROLES:
                    self.command("runuser", "-u", "linux-mt5", "--", "systemctl", "--user", "stop",
                                 "linux-mt5-watchdog@"+role+".timer")
                result = {"terminal_processes_untouched": True}
            elif step == "backed_up":
                result = self.snapshot()
            elif step == "cli_installed":
                result = self.command("runuser", "-u", "linux-mt5", "--", "python3",
                                      str(self.source/"scripts/deploy.py"), "update")
            elif step == "adapter_installed":
                result = self.command("python3", "-I", str(self.source/"deploy/accounts/install.py"),
                                      "install", "--user", "linux-mt5", "--display", ":97")
            elif step == "units_installed":
                result = self.command("runuser", "-u", "linux-mt5", "--",
                                      str(self.home/".local/opt/linux-mt5/current/mt5-admin"), "units")
            elif step == "migrated":
                result = {str(db): safe_migration(db) for db in self.ledgers()
                          if db.parent == self.state/"broker"} if self.live else {"offline": True}
            elif step == "verified":
                result = self.health()
                # No service or trading activation is part of deployment.
            else:
                # The manifest excludes credentials and account metadata by design.
                result = {"activated": False}
                write(self.workspace/"installed-manifest.json", {
                    "schema": 1, "source_sha": self.sha,
                    "application_version": "1.0.0rc9",
                    "fingerprints": {p: fingerprint(self.source/p) for p in CHECKED_CODE},
                    "broker_verified": False})
            self.journal.complete(step)
            return {"step": step, "result": result, "source_sha": self.sha}

    def rollback(self, authorized=False):
        """Reject rollback that might erase the new time/desired-state guards."""
        if not authorized:
            raise ValueError("EXPLICIT_ROLLBACK_AUTHORIZATION_REQUIRED")
        self.safety()
        with self.journal.lock():
            history = self.journal.read()
            if history["inflight"] or "backed_up" not in history["steps"]:
                raise ValueError("INTERRUPTED_OR_UNBACKED_DEPLOYMENT")
            manifest = json.loads((self.backup/"manifest.json").read_text())
            for rel, expected in manifest["files"].items():
                if fingerprint(self.backup/rel) != expected:
                    raise ValueError("BACKUP_CHECKSUM_MISMATCH")
            previous = self.home/".local/opt/linux-mt5/previous"
            required = ("src/linux_mt5/bridge/time_manager.py",
                        "src/linux_mt5/bridge/terminal_policy.py",
                        "src/linux_mt5/bridge/desired_state.py")
            if previous.is_symlink():
                old = previous.resolve(strict=True)
                if any(not (old/x).is_file() or fingerprint(old/x) != fingerprint(self.source/x)
                       for x in required):
                    raise ValueError("ROLLBACK_SAFETY_GATES_INCOMPATIBLE")
            elif self.live:
                raise ValueError("PREVIOUS_RELEASE_UNAVAILABLE")
            # Deliberately do not restore databases, credentials or profile metadata.
            # Root adapter/unit restoration requires an independently approved A3 plan.
            if self.live:
                raise ValueError("COORDINATED_ROLLBACK_REQUIRES_A1_REVIEW")
            return {"rollback": "blocked_offline", "database_restored": False}

    def recovery(self):
        return self.journal.recovery()


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("plan", "advance", "recover", "rollback", "health"))
    cli.add_argument("--source", required=True)
    cli.add_argument("--sha", required=True)
    cli.add_argument("--root", default="/")
    cli.add_argument("--evidence")
    cli.add_argument("--authorize", action="store_true")
    args = cli.parse_args(argv)
    runner = Coordinator(args.source, args.sha, args.root, args.evidence)
    if args.action == "plan":
        value = runner.plan()
    elif args.action == "advance":
        value = runner.advance(authorized=args.authorize)
    elif args.action == "recover":
        value = runner.recovery()
    elif args.action == "rollback":
        value = runner.rollback(authorized=args.authorize)
    else:
        value = runner.health()
    print(json.dumps(value, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as err:
        print(json.dumps({"ok": False, "reason": str(err).split(":")[0]}), file=sys.stderr)
        sys.exit(2)
