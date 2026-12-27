"""Coordinated SHA-pinned maintenance; explicit, auditable steps and safe offline plans.

All host mutations are opt-in. No trading commands, automatic adoption or
credential plaintext handling. Cross-manager updates are NOT atomic.
"""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import importlib.util
import json
import os
import re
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
import tomllib
from .deployment_policy import ROLES, read_ledger, validate_exposure, safe_migration, legacy_receipt_inventory
from .deployment_journal import Journal, STEPS, write

CHECKED_CODE = ("src/linux_mt5/bridge/time_manager.py",
                "src/linux_mt5/bridge/terminal_policy.py",
                "src/linux_mt5/bridge/desired_state.py",
                "src/linux_mt5/ops/deployment_policy.py",
                "scripts/deploy.py", "deploy/accounts/install.py")


# 10a665e observation-mode baseline. These files must be restored together.
PRE_OPTIONAL_ATTEST_FILES = {
    "src/linux_mt5/bridge/time_manager.py": "dbb5b220f1eeb90a206df0d528c38a7423b9ed097cf3164eb290d32a2733dd04",
    "src/linux_mt5/bridge/worker.py": "88d3895961bc87ae21f2031d2bf0255b423f394f4513ec6613840c94ad25c3e9",
}


def fingerprint(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def rollback_code_compatible(prior, source, required):
    if any(not (prior/name).is_file() or (prior/name).is_symlink() for name in required):
        return False
    actual = {name: fingerprint(prior/name) for name in required}
    expected = {name: fingerprint(source/name) for name in required}
    return actual == expected or actual == (expected | PRE_OPTIONAL_ATTEST_FILES)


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
    for dest, rendered in mod.render(home.name, group, uid, str(home), display):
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
        self.user = "mt5-linux" if (self.root/"etc/30na-mt5-linux").is_file() else "linux-mt5"
        self.home = self.root/"home"/self.user
        self.state = self.home/".local/state/linux-mt5"
        self.config = self.home/".config/linux-mt5"
        self.admin = self.root/"etc/linux-mt5"
        self.workspace = self.root/"var/lib/linux-mt5-deployment"
        if self.workspace.is_symlink() or (self.workspace.exists() and not self.workspace.is_dir()):
            raise ValueError("DEPLOYMENT_WORKSPACE_UNTRUSTED")
        # A legacy single-run journal may be reused only for the same SHA. A
        # different SHA may proceed only after that journal is complete; its
        # evidence remains immutable at the legacy paths.
        legacy = self.workspace/"journal.json"
        if legacy.is_symlink():
            raise ValueError("LEGACY_JOURNAL_UNTRUSTED")
        if legacy.is_file():
            previous = json.loads(legacy.read_text())
            steps = previous.get("steps")
            if (previous.get("schema") != 1 or not isinstance(previous.get("source_sha"), str)
                    or len(previous["source_sha"]) != 40 or not isinstance(steps, list)
                    or steps != list(STEPS[:len(steps)])):
                raise ValueError("LEGACY_JOURNAL_UNTRUSTED")
            if previous["source_sha"] == sha:
                self.run_workspace = self.workspace
            elif steps == list(STEPS) and previous.get("inflight") is None:
                self.run_workspace = self.workspace/"runs"/sha
            else:
                raise ValueError("LEGACY_DEPLOYMENT_REVIEW_REQUIRED")
        else:
            self.run_workspace = self.workspace/"runs"/sha
        self.staging = self.run_workspace/"staging"
        self.backup = self.run_workspace/"backup"
        self.journal = Journal(self.run_workspace/"journal.json", sha)

    def ensure_run_workspace(self):
        if self.workspace.is_symlink() or (self.workspace.exists() and not self.workspace.is_dir()):
            raise ValueError("DEPLOYMENT_WORKSPACE_UNTRUSTED")
        self.workspace.mkdir(parents=True, mode=0o700, exist_ok=True)
        if self.run_workspace != self.workspace:
            parent = self.run_workspace.parent
            if parent.is_symlink():
                raise ValueError("JOURNAL_DIRECTORY_SYMLINK")
            parent.mkdir(mode=0o700, exist_ok=True)
        if self.run_workspace.is_symlink():
            raise ValueError("JOURNAL_DIRECTORY_SYMLINK")
        self.run_workspace.mkdir(mode=0o700, exist_ok=True)
        if self.workspace.is_symlink() or self.run_workspace.is_symlink():
            raise ValueError("JOURNAL_DIRECTORY_SYMLINK")

    def ledgers(self):
        return [p for p in (self.state/"simulator.sqlite", self.state/"broker/simulator.sqlite", self.state/"profile-local/simulator.sqlite") if p.is_file()]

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
        legacy = {str(p.relative_to(self.root)): legacy_receipt_inventory(p)
                  for p in self.ledgers()}
        return {"source_sha": self.sha, "read_only": True, "ledgers": ledgers,
                "legacy_terminal_receipts": legacy,
                "fresh_install": not bool(ledgers),
                "roles": roles,
                "code_fingerprints": {x: fingerprint(self.source/x) for x in CHECKED_CODE},
                "adoption": "forbidden", "live_broker_verified": False}

    def user_exec(self, *args):
        """Run as the runtime user with an explicit, independently addressable systemd bus."""
        uid = pwd.getpwnam(self.user).pw_uid if self.live else 1000
        return ("runuser", "-u", self.user, "--", "env",
                "XDG_RUNTIME_DIR=/run/user/"+str(uid),
                "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/"+str(uid)+"/bus", *args)

    def user_systemctl(self, *args):
        """Use the runtime user's own systemd bus, not root's sudo environment."""
        return self.user_exec("systemctl", "--user", *args)

    @staticmethod
    def unit_status(*command, optional_timer=False):
        """Inspect LoadState AND ActiveState; transport failures are never absence."""
        result = subprocess.run(command, capture_output=True, text=True, timeout=20)
        if result.returncode:
            raise ValueError("SERVICE_STATE_UNVERIFIED")
        fields = {}
        for line in result.stdout.splitlines():
            if "=" not in line:
                raise ValueError("SERVICE_STATE_UNVERIFIED")
            key, value = line.split("=", 1)
            if key not in ("LoadState", "ActiveState") or key in fields:
                raise ValueError("SERVICE_STATE_UNVERIFIED")
            fields[key] = value
        if set(fields) != {"LoadState", "ActiveState"}:
            raise ValueError("SERVICE_STATE_UNVERIFIED")
        if fields["LoadState"] == "not-found" and fields["ActiveState"] == "inactive" and optional_timer:
            return "absent"
        if fields["LoadState"] != "loaded" or fields["ActiveState"] not in (
                "inactive", "failed", "active", "activating", "deactivating"):
            raise ValueError("SERVICE_STATE_UNVERIFIED")
        return fields["ActiveState"]

    @staticmethod
    def service_state(*command):
        return Coordinator.unit_status(*command)

    @staticmethod
    def boot_id():
        """Kernel boot identity; never substitute a host wall-clock timestamp."""
        value = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        if not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", value):
            raise ValueError("BOOT_ID_UNAVAILABLE")
        return value

    def seal_maintenance_evidence(self):
        """Validate broker observation under the deployment lock, before quiescing."""
        if not self.evidence:
            raise ValueError("INDEPENDENT_EXPOSURE_EVIDENCE_REQUIRED")
        path = Path(self.evidence)
        if path.is_symlink() or not path.is_file():
            raise ValueError("EVIDENCE_UNTRUSTED")
        before = path.stat()
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("EVIDENCE_UNTRUSTED")
        with path.open("rb") as stream:
            raw = stream.read(1024 * 1024 + 1)
            after = os.fstat(stream.fileno())
        if len(raw) > 1024 * 1024 or not os.path.samestat(before, after):
            raise ValueError("EVIDENCE_UNTRUSTED")
        value = json.loads(raw)
        now = time.time()
        validate_exposure(value, self.sha, now)
        boot = self.boot_id()
        return {"schema": 2, "source_sha": self.sha, "boot_id": boot,
                "maintenance_started_at": now, "captured_at": value["captured_at"],
                "evidence_sha256": hashlib.sha256(raw).hexdigest(),
                "window": "quiesced", "journal_step": "quiesced"}

    def check_maintenance_evidence(self):
        """Require one boot and a sealed quiesce stage in the same journal."""
        sealed = self.run_workspace/"maintenance-evidence.json"
        if sealed.is_symlink() or not sealed.is_file():
            raise ValueError("MAINTENANCE_EVIDENCE_MISSING")
        record = json.loads(sealed.read_text())
        if (record.get("schema") != 2 or record.get("source_sha") != self.sha
                or record.get("boot_id") != self.boot_id()
                or record.get("window") != "quiesced"
                or record.get("journal_step") != "quiesced"
                or not isinstance(record.get("evidence_sha256"), str)
                or re.fullmatch(r"[a-f0-9]{64}", record["evidence_sha256"]) is None
                or type(record.get("captured_at")) not in (int, float)
                or type(record.get("maintenance_started_at")) not in (int, float)
                or not 0 <= record["maintenance_started_at"] - record["captured_at"] <= 60
                or not 0 <= time.time() - record["maintenance_started_at"] <= 86400):
            raise ValueError("MAINTENANCE_EVIDENCE_INVALID")
        steps = self.journal.read()
        if "quiesced" not in steps["steps"] and steps.get("inflight") != "quiesced":
            raise ValueError("MAINTENANCE_WINDOW_UNVERIFIED")
        return record

    @staticmethod
    def systemd_enablement_target(item, base):
        """Resolve only matching project unit/template links within the same unit folder."""
        if not item.parent.name.endswith((".wants", ".requires")):
            raise ValueError("BACKUP_SYMLINK_REJECTED")
        name = item.name
        suffix = ".timer" if name.endswith(".timer") else ".service" if name.endswith(".service") else None
        if suffix is None:
            # Shared Login owns this system socket. Preserve its enablement
            # without permitting arbitrary socket units or external targets.
            if (name != "linux-mt5-dashboard.socket"
                    or item.parent.name != "sockets.target.wants"
                    or base.parts[-3:] != ("etc", "systemd", "system")):
                raise ValueError("BACKUP_SYMLINK_REJECTED")
            suffix = ".socket"
        template = re.fullmatch(r"(linux-mt5-[a-z0-9-]+@)(PROP|PERSONAL)" + re.escape(suffix), name)
        expected = template.group(1) + suffix if template else name
        if not expected.startswith("linux-mt5-"):
            raise ValueError("BACKUP_SYMLINK_REJECTED")
        # Compare lexically: never dereference a link to decide if it is trusted.
        link = item.readlink()
        target = base/expected
        if link.is_absolute():
            if link != target:
                raise ValueError("BACKUP_SYMLINK_REJECTED")
        elif link != Path("..")/expected:
            raise ValueError("BACKUP_SYMLINK_REJECTED")
        if target.is_symlink() or not target.is_file() or target.parent != base:
            raise ValueError("BACKUP_SYMLINK_REJECTED")
        return link

    @contextmanager
    def profile_maintenance_lock(self):
        if self.root != Path("/") or not self.live:
            yield
            return
        directory=Path("/run/linux-mt5-account-admin")
        directory.mkdir(mode=0o700,exist_ok=True)
        if directory.is_symlink() or directory.stat().st_uid!=0 or stat.S_IMODE(directory.stat().st_mode)!=0o700:
            raise ValueError("UNSAFE_ADMIN_LOCK_DIRECTORY")
        fd=os.open(directory/"profile-supervisor.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"a") as lock:
            if os.fstat(lock.fileno()).st_uid!=0:
                raise ValueError("UNSAFE_ADMIN_LOCK")
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("PROFILE_EXECUTION_HELD") from None
            yield

    def profile_execution_idle(self):
        path=self.admin/"account-book/profile-execution-v1.json"
        if path.is_symlink():
            raise ValueError("PROFILE_EXECUTION_REVIEW")
        if path.exists():
            data=json.loads(path.read_text())
            if not ((data.get("schema_version")==1 and "active" in data and data["active"] is None) or
                    (data.get("schema_version")==2 and data.get("active")=={})):
                raise ValueError("PROFILE_EXECUTION_HELD")

    def backup_preflight(self):
        """Read-only backup feasibility checks before any observers are stopped."""
        self.profile_execution_idle()
        self.ensure_run_workspace()
        if self.backup.exists() or self.backup.is_symlink():
            raise ValueError("BACKUP_EXISTS")
        if (self.workspace.is_symlink() or not self.workspace.is_dir()
                or self.run_workspace.parent.is_symlink() or self.run_workspace.is_symlink()
                or not self.run_workspace.is_dir()):
            raise ValueError("BACKUP_WORKSPACE_UNSAFE")
        if not os.access(self.run_workspace, os.W_OK | os.X_OK):
            raise ValueError("BACKUP_WORKSPACE_UNWRITABLE")
        for db in self.ledgers():
            read_ledger(db)
        bases = (self.config, self.admin, self.home/".config/systemd/user",
                 self.root/"etc/systemd/system", self.root/"usr/local/libexec/linux-mt5-accounts",
                 self.root/"etc/polkit-1/rules.d")
        files = []
        size = sum(db.stat().st_size for db in self.ledgers())
        for base in bases:
            if base.is_symlink():
                raise ValueError("BACKUP_SOURCE_UNSAFE")
            if not base.exists():
                continue
            if not base.is_dir():
                raise ValueError("BACKUP_SOURCE_UNSAFE")
            systemd_base = base in (bases[2], bases[3])
            for item in base.rglob("*"):
                if item.is_dir() and not item.is_symlink():
                    continue
                if systemd_base and not item.name.startswith("linux-mt5-"):
                    continue
                if item.is_symlink():
                    if not systemd_base:
                        raise ValueError("BACKUP_SYMLINK_REJECTED")
                    self.systemd_enablement_target(item, base)
                elif item.is_file():
                    with item.open("rb") as stream:
                        stream.read(1)
                    files.append(str(item.relative_to(self.root)))
                    size += item.stat().st_size
                else:
                    raise ValueError("BACKUP_SOURCE_UNSAFE")
        entry = self.root/"usr/local/sbin/mt5-account"
        if entry.is_symlink() or (entry.exists() and not entry.is_file()):
            raise ValueError("BACKUP_SOURCE_UNSAFE")
        if entry.is_file():
            with entry.open("rb") as stream:
                stream.read(1)
            size += entry.stat().st_size
        if self.live:
            for role in ("prop", "personal"):
                for file in (self.admin/"accounts"/(role+".json"),
                             self.admin/"credentials"/(role+".cred")):
                    if file.is_symlink() or not file.is_file():
                        raise ValueError("BACKUP_ACCOUNT_PREREQUISITE_MISSING")
        free = shutil.disk_usage(self.run_workspace).free
        if free < max(16 * 1024 * 1024, size * 2):
            raise ValueError("BACKUP_SPACE_INSUFFICIENT")
        return {"source_files": len(files), "required_bytes": size,
                "free_bytes": free, "backup_prerequisites_verified": True}

    def watchdog_state(self, role):
        return self.unit_status(*self.user_systemctl(
            "show", "--property=LoadState,ActiveState",
            "linux-mt5-watchdog@"+role+".timer"), optional_timer=True)

    def safety(self, *, fresh_rollback_window=False):
        self.profile_execution_idle()
        if self.live:
            if os.geteuid() != 0:
                raise ValueError("ROOT_REQUIRED")
            state = self.journal.read()
            quiesced = "quiesced" in state["steps"] or state.get("inflight") == "quiesced"
            if quiesced and not fresh_rollback_window:
                self.check_maintenance_evidence()
            elif state["steps"] == ["staged"] and not state.get("inflight") and not self.evidence:
                raise ValueError("INDEPENDENT_EXPOSURE_EVIDENCE_REQUIRED")
            # External writers must already have been stopped by A3; do not
            # silently stop a trading/terminal service during deployment.
            for unit in ("linux-mt5-paper.service", "linux-mt5-pair-watch.service",
                         "linux-mt5-monitor.service", "linux-mt5-terminal@PROP.service",
                         "linux-mt5-terminal@PERSONAL.service"):
                state = self.service_state(*self.user_systemctl("show",
                                           "--property=LoadState,ActiveState", unit))
                if state not in ("inactive", "failed"):
                    raise ValueError("SERVICE_MAINTENANCE_NOT_QUIESCENT")
            if quiesced:
                for role in ("prop", "personal"):
                    state = self.service_state("systemctl", "show", "--property=LoadState,ActiveState",
                                               "linux-mt5-account-"+role+".service")
                    if state not in ("inactive", "failed"):
                        raise ValueError("ACCOUNT_OBSERVER_ACTIVE_DURING_MAINTENANCE")
                for role in ROLES:
                    state = self.watchdog_state(role)
                    if state not in ("inactive", "failed", "absent"):
                        raise ValueError("WATCHDOG_ACTIVE_DURING_MAINTENANCE")
        for db in self.ledgers():
            read_ledger(db)
        if self.evidence and not (self.live and quiesced):
            if Path(self.evidence).is_symlink():
                raise ValueError("EVIDENCE_SYMLINK")
            value = json.loads(Path(self.evidence).read_text())
            validate_exposure(value, self.sha, time.time())

    def stage(self):
        self.ensure_run_workspace()
        if self.staging.exists() or self.staging.is_symlink():
            raise ValueError("STAGING_EXISTS")
        uid = pwd.getpwnam(self.user).pw_uid if self.live else 1000
        group = grp.getgrgid(pwd.getpwnam(self.user).pw_gid).gr_name if self.live else "linux-mt5"
        temp = Path(tempfile.mkdtemp(dir=self.run_workspace, prefix="stage-"))
        try:
            result = render_isolated(self.source, temp, uid, group, Path("/home")/self.user, ":97")
            temp.rename(self.staging)
        except BaseException:
            shutil.rmtree(temp)
            raise
        return {"staged_files": len(result), "live_paths_changed": False}

    def snapshot(self):
        """Online SQLite copies after quiesce; protected configs and ciphertext copied."""
        self.backup_preflight()
        temp = Path(tempfile.mkdtemp(dir=self.run_workspace, prefix="backup-"))
        hashes, modes, owners, enablement_links = {}, {}, {}, {}
        try:
            for db in self.ledgers():
                rel = db.relative_to(self.root)
                target = temp/rel
                target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                backup_database(db, target)
                hashes[str(rel)] = fingerprint(target)
                modes[str(rel)] = 0o600
                owners[str(rel)] = [db.stat().st_uid, db.stat().st_gid]
            bases = (self.config, self.admin, self.home/".config/systemd/user",
                     self.root/"etc/systemd/system", self.root/"usr/local/libexec/linux-mt5-accounts",
                 self.root/"etc/polkit-1/rules.d")
            for base in bases:
                if not base.exists():
                    continue
                if base.is_symlink() or not base.is_dir():
                    raise ValueError("BACKUP_SOURCE_UNSAFE")
                for item in base.rglob("*"):
                    systemd_base = base in (bases[2], bases[3])
                    # Ignore unrelated enablement links before validating app entries.
                    if systemd_base and not item.name.startswith("linux-mt5-"):
                        continue
                    if item.is_symlink():
                        if not systemd_base:
                            raise ValueError("BACKUP_SYMLINK_REJECTED")
                        link = self.systemd_enablement_target(item, base)
                        enablement_links[str(item.relative_to(self.root))] = str(link)
                        continue
                    if not item.is_file():
                        continue
                    rel = item.relative_to(self.root)
                    hashes[str(rel)] = safe_copy(item, temp/rel)
                    modes[str(rel)] = stat.S_IMODE(item.stat().st_mode)
                    owners[str(rel)] = [item.stat().st_uid, item.stat().st_gid]
            entry = self.root/"usr/local/sbin/mt5-account"
            if entry.exists():
                rel = entry.relative_to(self.root)
                hashes[str(rel)] = safe_copy(entry, temp/rel)
                modes[str(rel)] = stat.S_IMODE(entry.stat().st_mode)
                owners[str(rel)] = [entry.stat().st_uid, entry.stat().st_gid]
            write(temp/"manifest.json", {"schema": 1, "files": hashes,
                                          "modes": modes, "owners": owners,
                                          "enablement_links": enablement_links})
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
        """Compare installed executables, account adapter and unit files against source."""
        details = {}
        for role in ROLES:
            file = self.admin/"accounts"/(role.lower()+".json")
            credential = self.admin/"credentials"/(role.lower()+".cred")
            if file.is_file() and not file.is_symlink():
                value = json.loads(file.read_text())
                details[role] = {"profile": True, "enabled": value.get("enabled"),
                                 "dry_run": value.get("dry_run"),
                                 "credential_present": credential.is_file() and not credential.is_symlink(),
                                 "connected": None, "terminal_managed": None}
            else:
                details[role] = {"profile": False, "connected": None, "terminal_managed": None}
        checks = {"cli": False, "adapter": False, "units": False}
        current = self.home/".local/opt/linux-mt5/current"
        releases = self.home/".local/opt/linux-mt5/releases"
        if current.is_symlink() and releases.is_dir() and not releases.is_symlink():
            deployed = current.resolve(strict=True)
            if deployed.parent == releases.resolve() and (deployed/".managed").is_file():
                sources = list((self.source/"src/linux_mt5").rglob("*.py"))
                assets = ("index.html", "app.css", "light.css", "themes.css", "app.js")
                if self.sha == "7344ce47c24e1a678b6ce0cb5e9cea76fdd7019d":
                    assets = ("index.html", "app.css", "app.js")
                sources += [self.source/"src/linux_mt5/dashboard/assets"/name for name in assets]
                sources += [self.source/name for name in ("trade", "mt5-admin", "mt5", "mt5-dashboard")]
                sources += [p for p in (self.source/"systemd").glob("linux-mt5-*")
                            if p.suffix in (".service", ".timer")]
                checks["cli"] = bool(sources) and all(
                    p.is_file() and not p.is_symlink()
                    and (deployed/p.relative_to(self.source)).is_file()
                    and not (deployed/p.relative_to(self.source)).is_symlink()
                    and fingerprint(p) == fingerprint(deployed/p.relative_to(self.source))
                    for p in sources)
        if self.staging.is_dir() and not self.staging.is_symlink():
            staged = [p for p in self.staging.rglob("*") if p.is_file() or p.is_symlink()]
            def matches(prefixes):
                expected = [p for p in staged if any(
                    str(p.relative_to(self.staging)).startswith(prefix) for prefix in prefixes)]
                return bool(expected) and all(
                    not p.is_symlink() and not (self.root/p.relative_to(self.staging)).is_symlink()
                    and (self.root/p.relative_to(self.staging)).is_file()
                    and fingerprint(p) == fingerprint(self.root/p.relative_to(self.staging))
                    for p in expected)
            checks["adapter"] = matches(("usr/local/libexec/linux-mt5-accounts/",
                                          "usr/local/sbin/mt5-account", "etc/systemd/system/linux-mt5-account-"))
            checks["units"] = matches((f"home/{self.user}/.config/systemd/user/linux-mt5-",))
        return {"source_sha": self.sha, "accounts": details, "broker_verified": False,
                "requires_independent_A3_checks": True, "local_checks": checks,
                "local_checks_passed": all(checks.values())}

    def advance(self, authorized=False):
        if not authorized:
            raise ValueError("EXPLICIT_MAINTENANCE_AUTHORIZATION_REQUIRED")
        with self.profile_maintenance_lock(), self.journal.lock():
            step = self.journal.next()
            if step is None:
                return {"complete": True, "source_sha": self.sha}
            # Recheck inside the lock; the evidence can expire while waiting.
            self.safety()
            if step == "quiesced":
                self.backup_preflight()
            sealed = self.seal_maintenance_evidence() if self.live and step == "quiesced" else None
            self.journal.begin(step)
            # Errors leave in-flight stage for explicit A1/A3 recovery; never blindly retry.
            if step == "staged":
                result = self.stage()
            elif step == "quiesced":
                # Seal independent exposure evidence before stopping observers.
                if sealed is not None:
                    write(self.run_workspace/"maintenance-evidence.json", sealed)
                # Inspect every timer before any observer is stopped.
                watchdog = {role: self.watchdog_state(role) if self.live else "inactive"
                            for role in ROLES}
                if any(state not in ("absent", "inactive", "failed", "active",
                                     "activating", "deactivating") for state in watchdog.values()):
                    raise ValueError("WATCHDOG_STATE_UNVERIFIED")
                for role in ("prop", "personal"):
                    self.command("systemctl", "stop", "linux-mt5-account-"+role+".service")
                for role, state in watchdog.items():
                    if state in ("active", "activating", "deactivating"):
                        self.command(*self.user_systemctl("stop", "linux-mt5-watchdog@"+role+".timer"))
                result = {"terminal_processes_untouched": True, "watchdogs": watchdog}
            elif step == "backed_up":
                result = self.snapshot()
            elif step == "cli_installed":
                result = self.command("runuser", "-u", self.user, "--", "python3",
                                      str(self.source/"scripts/deploy.py"), "update")
            elif step == "adapter_installed":
                result = self.command("python3", "-I", str(self.source/"deploy/accounts/install.py"),
                                      "install", "--user", self.user, "--display", ":97")
            elif step == "units_installed":
                if self.live:
                    probe = subprocess.run(self.user_systemctl("show-environment"),
                                           capture_output=True, text=True, timeout=15)
                    if probe.returncode:
                        raise ValueError("USER_SYSTEMD_BUS_UNAVAILABLE")
                result = self.command(*self.user_exec(
                    str(self.home/".local/opt/linux-mt5/current/mt5-admin"), "units"))
            elif step == "migrated":
                result = {str(db): safe_migration(db) for db in self.ledgers()
                          if db.parent == self.state/"broker"} if self.live else {"offline": True}
            elif step == "verified":
                result = self.health()
                if self.live and not result["local_checks_passed"]:
                    raise ValueError("INSTALLED_CONTENT_MISMATCH")
                # No service or trading activation is part of deployment.
            else:
                # The manifest excludes credentials and account metadata by design.
                result = {"activated": False}
                write(self.run_workspace/"installed-manifest.json", {
                    "schema": 1, "source_sha": self.sha,
                    "application_version": tomllib.loads((self.source/"pyproject.toml").read_text())["project"]["version"],
                    "fingerprints": {p: fingerprint(self.source/p) for p in CHECKED_CODE},
                    "broker_verified": False})
            self.journal.complete(step)
            return {"step": step, "result": result, "source_sha": self.sha}

    def supersede_staged(self, previous_source, previous_sha, authorized=False):
        """Explicitly retire an untouched staging-only run for this reviewed successor."""
        if not authorized:
            raise ValueError("EXPLICIT_MAINTENANCE_AUTHORIZATION_REQUIRED")
        if previous_sha == self.sha:
            raise ValueError("SUCCESSOR_SHA_REQUIRED")
        previous = Coordinator(previous_source, previous_sha, self.root)
        if previous.run_workspace == previous.workspace:
            raise ValueError("LEGACY_DEPLOYMENT_REVIEW_REQUIRED")
        with self.profile_maintenance_lock(), previous.journal.lock():
            if self.run_workspace.exists() or self.run_workspace.is_symlink():
                raise ValueError("SUCCESSOR_WORKSPACE_EXISTS")
            state = previous.journal.read()
            if (state["steps"] != ["staged"] or state["inflight"] is not None
                    or state.get("rolled_back") or "abandoned_staged" in state):
                raise ValueError("STAGED_ABANDONMENT_NOT_ALLOWED")
            for path in (previous.backup, previous.run_workspace/"maintenance-evidence.json",
                         previous.run_workspace/"installed-manifest.json"):
                if path.exists() or path.is_symlink():
                    raise ValueError("STAGED_ABANDONMENT_ARTIFACT_EXISTS")
            self.profile_execution_idle()
            for db in self.ledgers():
                read_ledger(db)
            if self.live:
                if os.geteuid() != 0:
                    raise ValueError("ROOT_REQUIRED")
                for name in ("linux-mt5-paper.service", "linux-mt5-pair-watch.service",
                             "linux-mt5-monitor.service", "linux-mt5-terminal@PROP.service",
                             "linux-mt5-terminal@PERSONAL.service", "linux-mt5-watchdog@PROP.timer",
                             "linux-mt5-watchdog@PERSONAL.timer", "linux-mt5-watchdog@PROP.service",
                             "linux-mt5-watchdog@PERSONAL.service"):
                    if self.service_state(*self.user_systemctl("show", "--property=LoadState,ActiveState", name)) not in ("inactive", "failed"):
                        raise ValueError("SERVICE_MAINTENANCE_NOT_QUIESCENT")
                for role in ROLES:
                    for name in ("linux-mt5-account-"+role.lower()+".service",
                                 "linux-mt5-terminal-start-"+role+".service",
                                 "linux-mt5-terminal-stop-"+role+".service"):
                        if self.service_state("systemctl", "show", "--property=LoadState,ActiveState", name) not in ("inactive", "failed"):
                            raise ValueError("SERVICE_MAINTENANCE_NOT_QUIESCENT")
            if (previous.staging.is_symlink() or not previous.staging.is_dir()
                    or any(p.is_symlink() for p in previous.staging.rglob("*"))):
                raise ValueError("STAGED_RENDER_MISMATCH")
            previous._verify_interrupted("staged")
            previous.journal.abandon_staged(self.sha)
            return {"abandoned_staged": previous_sha, "successor_sha": self.sha,
                    "live_paths_changed": False, "successor_started": False}

    def rollback(self, authorized=False, *, fresh_window=False):
        """Compatible prior release only; never revert ledgers, profiles or ciphertext."""
        # A previous alpha cannot interpret the local ledger and execution fence.
        if (self.state/"profile-local/simulator.sqlite").exists():
            raise ValueError("PROFILE_LOCAL_LEDGER_REQUIRES_COMPATIBLE_ROLLBACK")
        if not authorized:
            raise ValueError("EXPLICIT_ROLLBACK_AUTHORIZATION_REQUIRED")
        with self.profile_maintenance_lock(), self.journal.lock():
            history = self.journal.read()
            if history["inflight"] or history["steps"] != list(STEPS) or history.get("rolled_back"):
                raise ValueError("INTERRUPTED_OR_INCOMPLETE_DEPLOYMENT")
            self.safety(fresh_rollback_window=fresh_window)
            if fresh_window and self.live:
                self._verify_interrupted("complete")
                if not self.health()["local_checks_passed"]:
                    raise ValueError("INSTALLED_CONTENT_MISMATCH")
            manifest = json.loads((self.backup/"manifest.json").read_text())
            if manifest.get("schema") != 1 or not isinstance(manifest.get("files"), dict):
                raise ValueError("BACKUP_MANIFEST_INVALID")
            for rel, expected in manifest["files"].items():
                item = Path(rel)
                if item.is_absolute() or ".." in item.parts or fingerprint(self.backup/item) != expected:
                    raise ValueError("BACKUP_CHECKSUM_MISMATCH")
            for rel, target in manifest.get("enablement_links", {}).items():
                item = Path(rel)
                actual = self.root/item
                if (item.is_absolute() or ".." in item.parts or not actual.is_symlink()
                        or str(actual.readlink()) != target):
                    raise ValueError("ENABLEMENT_LINK_CHANGED")
            previous = self.home/".local/opt/linux-mt5/previous"
            required = ("src/linux_mt5/bridge/time_manager.py",
                        "src/linux_mt5/bridge/time_policy.py",
                        "src/linux_mt5/bridge/terminal_policy.py",
                        "src/linux_mt5/bridge/desired_state.py",
                        "src/linux_mt5/bridge/settings.py",
                        "src/linux_mt5/bridge/watchdog.py",
                        "src/linux_mt5/bridge/worker.py",
                        "src/linux_mt5/bridge/executor.py")
            if not previous.is_symlink():
                raise ValueError("PREVIOUS_RELEASE_UNAVAILABLE")
            prior = previous.resolve(strict=True)
            releases = (self.home/".local/opt/linux-mt5/releases").resolve(strict=True)
            if prior.parent != releases or not (prior/".managed").is_file():
                raise ValueError("PREVIOUS_RELEASE_UNTRUSTED")
            if not rollback_code_compatible(prior, self.source, required):
                raise ValueError("ROLLBACK_SAFETY_GATES_INCOMPATIBLE")
            # Verify that every staged installed root/user file has a restorable original.
            replacements = []
            additions = []
            for item in self.staging.rglob("*"):
                if not item.is_file():
                    continue
                rel = item.relative_to(self.staging)
                original = self.backup/rel
                target = self.root/rel
                if target.is_symlink() or not target.is_file():
                    raise ValueError("ROLLBACK_DESTINATION_UNTRUSTED")
                if str(rel) not in manifest["files"] or not original.is_file():
                    # Only known additive helpers may be absent from a
                    # previous release backup. Never remove a changed file or data catalogue.
                    if (str(rel) not in ("usr/local/libexec/linux-mt5-accounts/model_book.py",
                                         "usr/local/libexec/linux-mt5-accounts/catalogue_v2.py",
                                         "usr/local/libexec/linux-mt5-accounts/profile_plan.py",
                                         "usr/local/libexec/linux-mt5-accounts/profile_engine.py",
                                         "usr/local/libexec/linux-mt5-accounts/profile_runtime.py")
                            or str(rel) in manifest["files"] or original.exists()
                            or fingerprint(target) != fingerprint(item)):
                        raise ValueError("ROLLBACK_PREEXISTING_FILE_MISSING")
                    additions.append(target)
                    continue
                replacements.append((rel, original, target))
            if self.live:
                if os.geteuid() != 0:
                    raise ValueError("ROOT_REQUIRED")
                # A3 must have quiesced both managers; a failed check is a blocker.
                for role in ("prop", "personal"):
                    status = subprocess.run(["systemctl", "is-active", "--quiet",
                                             "linux-mt5-account-"+role+".service"])
                    if status.returncode == 0:
                        raise ValueError("ACCOUNT_OBSERVER_ACTIVE")
                for role in ROLES:
                    state = self.watchdog_state(role)
                    if state not in ("inactive", "failed", "absent"):
                        raise ValueError("WATCHDOG_TIMER_ACTIVE")
            if fresh_window:
                # Bind a newly observed, quiescent window to this rollback intent.
                seal = self.seal_maintenance_evidence()
                history["rollback_window"] = dict(seal, window="rollback", journal_step="rollback")
            # Persist intent before crossing service-manager and filesystem boundaries.
            history["inflight"] = "rollback"
            write(self.journal.path, history)
            self.command("runuser", "-u", self.user, "--", "python3",
                         str(self.source/"scripts/deploy.py"), "rollback")
            for rel, original, target in replacements:
                mode = manifest["modes"][str(rel)]
                uid, gid = manifest["owners"][str(rel)]
                fd, temporary = tempfile.mkstemp(prefix=".rollback-", dir=target.parent)
                try:
                    with os.fdopen(fd, "wb") as stream:
                        stream.write(original.read_bytes())
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.chmod(temporary, mode)
                    if self.live:
                        os.chown(temporary, uid, gid)
                    os.replace(temporary, target)
                finally:
                    if os.path.exists(temporary):
                        os.unlink(temporary)
            for target in additions:
                target.unlink()
            self.command("systemctl", "daemon-reload")
            self.command(*self.user_systemctl("daemon-reload"))
            # Data/ledger version is never rolled back, nor credentials or offset metadata.
            state = self.journal.read()
            state["inflight"] = None
            state["rolled_back"] = True
            write(self.journal.path, state)
            return {"rollback": "completed", "database_restored": False,
                    "account_profiles_preserved": True,
                    "broker_verified": False, "services_restarted": False}

    def archive_rolled_back(self, baseline_source, baseline_sha, *, authorized=False):
        """Preserve the completed rollback before a second installation of this SHA."""
        if not authorized:
            raise ValueError("EXPLICIT_MAINTENANCE_AUTHORIZATION_REQUIRED")
        baseline = Coordinator(baseline_source, baseline_sha, self.root)
        if baseline_sha == self.sha or self.run_workspace.parent != self.workspace/"runs":
            raise ValueError("ARCHIVE_LAYOUT_UNSUPPORTED")
        with self.profile_maintenance_lock(), self.journal.lock():
            self.profile_execution_idle()
            state = self.journal.read()
            if (state["steps"] != list(STEPS) or state["inflight"] is not None
                    or state.get("rolled_back") is not True):
                raise ValueError("ROLLBACK_NOT_COMPLETE")
            original = baseline.journal.read()
            if (original["steps"] != list(STEPS) or original["inflight"] is not None
                    or original.get("rolled_back") or not baseline.health()["local_checks_passed"]):
                raise ValueError("RESTORED_BASELINE_UNVERIFIED")
            for path in self.run_workspace.parent.glob("*/journal.json"):
                if path.is_symlink() or path.parent.is_symlink():
                    raise ValueError("JOURNAL_UNTRUSTED")
                if json.loads(path.read_text()).get("abandoned_staged") == self.sha:
                    raise ValueError("ROLLBACK_ARCHIVE_REFERENCED")
            archives = self.workspace/"rolled-back"
            archives.mkdir(mode=0o700, exist_ok=True)
            info = archives.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise ValueError("ROLLBACK_ARCHIVE_UNTRUSTED")
            destination = archives/self.sha
            if os.path.lexists(destination):
                raise ValueError("ROLLBACK_ARCHIVE_ALREADY_EXISTS")
            self.run_workspace.rename(destination)
            for directory in (archives, self.run_workspace.parent):
                fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            return {"rollback_archived": True, "source_sha": self.sha,
                    "restored_sha": baseline_sha, "install_started": False}

    def _verify_interrupted(self, step):
        """Check evidence of a finished interrupted stage, never execute it again."""
        if step == "staged":
            if not self.staging.is_dir() or self.staging.is_symlink():
                raise ValueError("STAGE_INCOMPLETE")
            with tempfile.TemporaryDirectory(dir=self.run_workspace) as temporary:
                uid = pwd.getpwnam(self.user).pw_uid if self.live else 1000
                group = grp.getgrgid(pwd.getpwnam(self.user).pw_gid).gr_name if self.live else "linux-mt5"
                expected = Path(temporary)
                render_isolated(self.source, expected, uid, group, Path("/home")/self.user, ":97")
                files = sorted(p.relative_to(expected) for p in expected.rglob("*") if p.is_file())
                actual = sorted(p.relative_to(self.staging) for p in self.staging.rglob("*") if p.is_file())
                if files != actual or any(fingerprint(expected/p) != fingerprint(self.staging/p) for p in files):
                    raise ValueError("STAGED_RENDER_MISMATCH")
        elif step == "quiesced":
            if not self.live:
                return
            self.check_maintenance_evidence()
            for role in ("prop", "personal"):
                state = self.service_state("systemctl", "show", "--property=LoadState,ActiveState",
                                           "linux-mt5-account-"+role+".service")
                if state not in ("inactive", "failed"):
                    raise ValueError("ACCOUNT_OBSERVER_ACTIVE")
            for role in ROLES:
                state = self.watchdog_state(role)
                if state not in ("inactive", "failed", "absent"):
                    raise ValueError("WATCHDOG_TIMER_ACTIVE")
        elif step == "backed_up":
            if not self.backup.is_dir() or (self.backup/"manifest.json").is_symlink():
                raise ValueError("BACKUP_MISSING")
            manifest = json.loads((self.backup/"manifest.json").read_text())
            if manifest.get("schema") != 1 or not isinstance(manifest.get("files"), dict):
                raise ValueError("BACKUP_MANIFEST_INVALID")
            for rel, digest in manifest["files"].items():
                item = Path(rel)
                if item.is_absolute() or ".." in item.parts or fingerprint(self.backup/item) != digest:
                    raise ValueError("BACKUP_CHECKSUM_MISMATCH")
            for rel, target in manifest.get("enablement_links", {}).items():
                item = Path(rel)
                actual = self.root/item
                if (item.is_absolute() or ".." in item.parts or not actual.is_symlink()
                        or str(actual.readlink()) != target):
                    raise ValueError("ENABLEMENT_LINK_CHANGED")
            for db in self.ledgers():
                original = self.backup/db.relative_to(self.root)
                if not original.is_file():
                    raise ValueError("BACKUP_DATABASE_MISSING")
                read_ledger(original)
        elif step == "cli_installed":
            current = self.home/".local/opt/linux-mt5/current"
            if not current.is_symlink():
                raise ValueError("INSTALLED_CLI_MISSING")
            root = current.resolve(strict=True)
            releases = (self.home/".local/opt/linux-mt5/releases").resolve(strict=True)
            if root.parent != releases or not (root/".managed").is_file():
                raise ValueError("INSTALLED_CLI_UNTRUSTED")
            for name in ("src/linux_mt5/bridge/time_manager.py",
                         "src/linux_mt5/bridge/terminal_policy.py",
                         "src/linux_mt5/bridge/desired_state.py"):
                if not (root/name).is_file() or fingerprint(root/name) != fingerprint(self.source/name):
                    raise ValueError("INSTALLED_CLI_INCOMPATIBLE")
        elif step in ("adapter_installed", "units_installed"):
            base = f"home/{self.user}/.config/systemd/user/"
            for item in self.staging.rglob("*"):
                if not item.is_file():
                    continue
                rel = item.relative_to(self.staging)
                is_user = str(rel).startswith(base)
                if is_user != (step == "units_installed"):
                    continue
                live = self.root/rel
                if live.is_symlink() or not live.is_file() or fingerprint(live) != fingerprint(item):
                    raise ValueError("INSTALLED_COMPONENT_MISMATCH")
        elif step == "migrated":
            for db_path in self.ledgers():
                if db_path.parent != self.state/"broker":
                    continue
                read_ledger(db_path)
                backup_db = self.backup/db_path.relative_to(self.root)
                if backup_db.is_symlink() or not backup_db.is_file():
                    raise ValueError("MIGRATION_BASELINE_MISSING")
                with sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True) as db, sqlite3.connect(
                        backup_db.resolve().as_uri() + "?mode=ro", uri=True) as baseline:
                    existing = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    original = {r[0] for r in baseline.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    if "terminal_processes" in existing or "terminal_processes" in original:
                        if "terminal_processes" not in existing or "terminal_processes" not in original:
                            raise ValueError("MIGRATION_RECEIPTS_CHANGED")
                        if list(db.execute("SELECT path, record FROM terminal_processes ORDER BY path")) != list(
                                baseline.execute("SELECT path, record FROM terminal_processes ORDER BY path")):
                            raise ValueError("MIGRATION_RECEIPTS_CHANGED")
                        for path, _ in db.execute("SELECT path, record FROM terminal_processes"):
                            import ntpath
                            key = "terminal-desired:" + ntpath.normcase(ntpath.normpath(path))
                            if db.execute("SELECT 1 FROM states WHERE key=?", (key,)).fetchone() is None:
                                raise ValueError("MIGRATION_MISSING_DESIRED_STATE")
        elif step == "verified":
            if self.live and not self.health()["local_checks_passed"]:
                raise ValueError("INSTALLED_CONTENT_MISMATCH")
        elif step == "complete":
            manifest = json.loads((self.run_workspace/"installed-manifest.json").read_text())
            if manifest.get("source_sha") != self.sha or manifest.get("schema") != 1:
                raise ValueError("INSTALLED_MANIFEST_MISMATCH")
        else:
            raise ValueError("UNKNOWN_RECOVERY_STEP")

    def recovery(self, *, confirm_verified=False, authorized=False):
        if not confirm_verified:
            return self.journal.recovery()
        if not authorized:
            raise ValueError("RECOVERY_AUTHORIZATION_REQUIRED")
        with self.profile_maintenance_lock(), self.journal.lock():
            self.safety()
            state = self.journal.read()
            step = state.get("inflight")
            if not step or step == "rollback":
                raise ValueError("NO_SAFE_INTERRUPTED_DEPLOYMENT_TO_CONFIRM")
            self._verify_interrupted(step)
            self.journal.complete(step)
            return {"verified_stage": step, "continued_automatically": False,
                    "remaining": self.journal.recovery()["next"]}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("plan", "advance", "recover", "rollback", "health", "supersede-staged", "archive-rolled-back"))
    cli.add_argument("--source", required=True)
    cli.add_argument("--sha", required=True)
    cli.add_argument("--root", default="/")
    cli.add_argument("--evidence")
    cli.add_argument("--authorize", action="store_true")
    cli.add_argument("--fresh-rollback-window", action="store_true")
    cli.add_argument("--confirm-verified", action="store_true")
    cli.add_argument("--previous-source")
    cli.add_argument("--previous-sha")
    args = cli.parse_args(argv)
    if args.fresh_rollback_window and args.action != "rollback":
        cli.error("--fresh-rollback-window requires rollback")
    runner = Coordinator(args.source, args.sha, args.root, args.evidence)
    if args.action == "plan":
        value = runner.plan()
    elif args.action == "advance":
        value = runner.advance(authorized=args.authorize)
    elif args.action == "recover":
        value = runner.recovery(confirm_verified=args.confirm_verified, authorized=args.authorize)
    elif args.action == "supersede-staged":
        if not args.previous_source or not args.previous_sha:
            raise ValueError("PREVIOUS_SOURCE_REQUIRED")
        value = runner.supersede_staged(args.previous_source, args.previous_sha, authorized=args.authorize)
    elif args.action == "rollback":
        value = runner.rollback(authorized=args.authorize, fresh_window=args.fresh_rollback_window)
    elif args.action == "archive-rolled-back":
        if not args.previous_source or not args.previous_sha:
            raise ValueError("PREVIOUS_SOURCE_REQUIRED")
        value = runner.archive_rolled_back(args.previous_source, args.previous_sha, authorized=args.authorize)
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
