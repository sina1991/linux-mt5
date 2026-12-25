"""Pure fail-closed deployment compatibility and ledger inspection.

No broker imports, network, terminal initialization, or database mutations.
"""
import json
from pathlib import Path
import sqlite3

ROLES = ("PROP", "PERSONAL")
UNRESOLVED = {"unknown", "review", "pending", "submitted", "partial", "filled", "running", "starting", "stopping", "stop_pending"}
SAFE_REQUESTS = {"closed", "completed", "rejected", "cancelled", "time_blocked"}


def read_ledger(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("LEDGER_UNAVAILABLE")
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        db.row_factory = sqlite3.Row
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("LEDGER_CORRUPT")
        if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
            raise ValueError("LEDGER_VERSION_UNSUPPORTED")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"states", "requests", "positions"}.issubset(tables):
            raise ValueError("LEDGER_SCHEMA_UNKNOWN")
        for r in db.execute("SELECT status FROM positions"):
            if r[0] != "closed":
                raise ValueError("POSITION_NOT_CLOSED")
        for r in db.execute("SELECT result FROM requests"):
            state = json.loads(r[0])
            if not isinstance(state, dict) or state.get("state", state.get("status")) not in SAFE_REQUESTS:
                raise ValueError("REQUEST_UNRESOLVED")
        if "broker_requests" in tables:
            for r in db.execute("SELECT * FROM broker_requests"):
                state = json.loads(r['result'])
                if state.get('status')=='review' and {'id','payload'}<=set(r.keys()):
                    marker=db.execute('SELECT value FROM states WHERE key=?',('resolved-transport:'+r['id'],)).fetchone()
                    if marker and json.loads(marker[0])=={k:r[k] for k in ('payload','result')}:
                        continue
                if state.get("state") not in SAFE_REQUESTS:
                    raise ValueError("BROKER_REQUEST_UNRESOLVED")
        if "broker_jobs" in tables:
            for r in db.execute("SELECT state FROM broker_jobs"):
                if r[0] not in ("closed", "rejected", "cancelled"):
                    raise ValueError("BROKER_JOB_UNRESOLVED")
        legacy = {}
        for r in db.execute("SELECT key,value FROM states"):
            key, raw = r
            if key.startswith(("profile-broker-owner:", "mixed-owner:")) and json.loads(raw) is not None:
                raise ValueError("PROFILE_BROKER_RESERVED")
            if key.startswith(("local-account:", "local-order:")):
                value=json.loads(raw)
                if (key.startswith("local-account:") and value.get("open_request") is not None
                        or key.startswith("local-order:") and value.get("closed") is not True):
                    raise ValueError("LOCAL_EXPOSURE_UNRESOLVED")
            if key.startswith(("pair:", "chain:", "terminal-desired:")):
                value = json.loads(raw)
                if key.startswith("pair:") and value.get("status") not in ("completed", "rejected"):
                    raise ValueError("PAIR_RESERVED")
                if key.startswith("chain:") and value.get("pending") is not None:
                    raise ValueError("CHAIN_PENDING")
                if key.startswith("terminal-desired:"):
                    from linux_mt5.bridge.terminal_policy import validate_policy
                    validate_policy(value)
        if "terminal_processes" in tables:
            for r in db.execute("SELECT path,record FROM terminal_processes"):
                rec = json.loads(r[1])
                if rec.get("phase") in ("unknown", "starting", "stopping", "stop_pending"):
                    raise ValueError("TERMINAL_RECEIPT_UNRESOLVED")
                legacy[r[0]] = rec.get("phase")
        return {"schema": db.execute("PRAGMA user_version").fetchone()[0], "legacy": legacy, "local_idle": True}
    finally:
        db.close()


def validate_exposure(evidence, sha, now):
    """Operator-supplied independent broker observations; not cryptographic proof."""
    if not isinstance(evidence, dict) or evidence.get("schema") != 1 or evidence.get("source_sha") != sha:
        raise ValueError("EXPOSURE_EVIDENCE_INVALID")
    captured = evidence.get("captured_at")
    if type(captured) not in (int, float) or not 0 <= now-captured <= 60:
        raise ValueError("EXPOSURE_EVIDENCE_EXPIRED")
    accounts = evidence.get("accounts")
    if not isinstance(accounts, dict) or set(accounts) != set(ROLES):
        raise ValueError("BOTH_ACCOUNT_OBSERVATIONS_REQUIRED")
    for role in ROLES:
        a = accounts[role]
        if (not isinstance(a, dict) or type(a.get("positions")) is not int or a["positions"] != 0
                or type(a.get("orders")) is not int or a["orders"] != 0
                or a.get("identity_verified") is not True or a.get("fresh") is not True):
            raise ValueError("EXPOSURE_NOT_CLEAR_" + role)
    return True



def legacy_receipt_inventory(db_path):
    """Read-only legacy ownership report; missing boot/uid never implies ownership."""
    db = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "terminal_processes" not in tables:
            return {"legacy": 0, "uncertain": 0, "requires_explicit_review": False}
        legacy, uncertain = 0, 0
        for path, raw in db.execute("SELECT path, record FROM terminal_processes"):
            if not isinstance(path, str) or not path.lower().endswith("terminal64.exe"):
                raise ValueError("LEGACY_TERMINAL_PATH_INVALID")
            record = json.loads(raw)
            if not isinstance(record, dict):
                raise ValueError("LEGACY_TERMINAL_RECEIPT_INVALID")
            if not record.get("boot_id") or type(record.get("runtime_uid")) is not int:
                legacy += 1
            if record.get("phase") in ("unknown", "starting", "stopping", "stop_pending"):
                uncertain += 1
        return {"legacy": legacy, "uncertain": uncertain,
                "requires_explicit_review": bool(legacy or uncertain)}
    finally:
        db.close()


def safe_migration(db_path):
    """Persist only missing fail-closed desired states. Never edit lifecycle identity."""
    import ntpath
    from linux_mt5.bridge.terminal_policy import defaults, validate_policy
    read_ledger(db_path)
    legacy_receipt_inventory(db_path)
    db = sqlite3.connect(db_path)
    try:
        db.execute("BEGIN IMMEDIATE")
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        changed = 0
        if "terminal_processes" in names:
            for path, record in db.execute("SELECT path,record FROM terminal_processes"):
                if not isinstance(path, str) or not path.lower().endswith("terminal64.exe"):
                    raise ValueError("LEGACY_TERMINAL_PATH_INVALID")
                if json.loads(record).get("phase") in ("unknown", "starting", "stopping", "stop_pending"):
                    raise ValueError("LEGACY_LIFECYCLE_UNRESOLVED")
                key = "terminal-desired:" + ntpath.normcase(ntpath.normpath(path))
                old = db.execute("SELECT value FROM states WHERE key=?", (key,)).fetchone()
                if old:
                    validate_policy(json.loads(old[0]))
                else:
                    db.execute("INSERT INTO states(key,value) VALUES(?,?)", (key, json.dumps(defaults())))
                    changed += 1
        db.commit()
        return changed
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()
