"""Configured MT5 worker client with exclusive terminal ownership and durable reservations."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
from ..contracts import TradeError, identifier, require
from ..units.data import Store, encode
from .transport import TerminalWorker

MUTATIONS = frozenset(("open", "close"))
READS = frozenset(("probe", "snapshot", "exposure", "positions", "status", "configuration", "ready", "check", "recover_acknowledged"))


class Bridge:
    def __init__(self, home, config, worker_factory=TerminalWorker):
        self.store = Store(Path(home) / "broker")
        self.workers = {}
        self.worker_factory = worker_factory
        try:
            self.config = json.loads(Path(config).read_text())
            require(isinstance(self.config, dict) and isinstance(self.config.get("command"), list)
                    and self.config["command"] and all(isinstance(x, str) and x for x in self.config["command"])
                    and isinstance(self.config.get("accounts"), dict), "BRIDGE_CONFIG", "Invalid bridge configuration.")
            terminals = [a["terminal"].casefold() for a in self.config["accounts"].values()]
            require(len(set(terminals)) == len(terminals), "TERMINAL_ASSIGNED", "Each account needs an exclusive Terminal path.")
            identities = [(str(a["login"]), a["server"]) for a in self.config["accounts"].values()]
            require(len(set(identities)) == len(identities), "ACCOUNT_EXISTS", "Duplicate account identity.")
            for alias, a in self.config["accounts"].items():
                identifier(alias)
                require(str(a["login"]).isdigit() and isinstance(a["server"], str) and a["server"]
                        and isinstance(a["password_env"], str) and a["password_env"], "BRIDGE_CONFIG", "Invalid account identity.")
            self.store.db.execute('CREATE TABLE IF NOT EXISTS broker_requests(id TEXT PRIMARY KEY, payload TEXT NOT NULL, result TEXT NOT NULL)')
        except Exception:
            self.store.close()
            raise TradeError("BRIDGE_CONFIG", "Cannot load a valid bridge configuration.") from None

    def close(self):
        for worker in self.workers.values():
            worker.close()
        self.store.close()

    @contextmanager
    def terminal_lock(self, terminal):
        key = hashlib.sha256(terminal.casefold().encode()).hexdigest()
        # Shared by all Bridge processes using this HOME. Keep one HOME per deployment.
        with (self.store.home / (key + ".lock")).open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise TradeError("TERMINAL_BUSY", "Terminal has an in-flight request.") from None
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def request(self, account_id, operation, payload=None, *, request_id=None, timeout=25):
        require(operation in MUTATIONS | READS, "BRIDGE_OPERATION", "Unsupported bridge operation.")
        require(type(timeout) in (int, float) and 0 < timeout <= 120, "INVALID_TIMEOUT", "Timeout must be 0..120 seconds.")
        entry = self.config["accounts"].get(account_id)
        require(entry is not None, "ACCOUNT_NOT_FOUND", "Unknown configured account.")
        terminal = entry["terminal"]
        data = {} if payload is None else payload
        require(isinstance(data, dict), "BRIDGE_PAYLOAD", "Payload must be an object.")
        mutable = operation in MUTATIONS
        if mutable:
            identifier(request_id)
        canonical = encode(dict(account_id=account_id, login=str(entry["login"]), server=entry["server"],
                                terminal=terminal, operation=operation, payload=data))
        with self.terminal_lock(terminal):
            if mutable:
                with self.store.transaction():
                    row = self.store.db.execute("SELECT payload,result FROM broker_requests WHERE id=?", (request_id,)).fetchone()
                    if row:
                        require(row["payload"] == canonical, "REQUEST_CONFLICT", "Request ID reused with another payload.")
                        return json.loads(row["result"]) | {"replayed": True}
            password = os.environ.get(entry["password_env"])
            require(bool(password), "CREDENTIAL_MISSING", "Configured password environment variable is missing.")
            identity = {"login": str(entry["login"]), "server": entry["server"], "password": password, "diagnostics": True}
            if mutable:
                with self.store.transaction():
                    row = self.store.db.execute("SELECT payload,result FROM broker_requests WHERE id=?", (request_id,)).fetchone()
                    if row:
                        require(row["payload"] == canonical, "REQUEST_CONFLICT", "Request ID reused with another payload.")
                        return json.loads(row["result"]) | {"replayed": True}
                    self.store.db.execute("INSERT INTO broker_requests VALUES(?,?,?)", (request_id, canonical,
                        encode({"status": "unknown", "reason": "reserved_before_send", "retry_allowed": False})))
            try:
                if terminal not in self.workers:
                    self.workers[terminal] = self.worker_factory(self.config["command"])
                result = self.workers[terminal].call([terminal, identity, operation, data], timeout=timeout)
                require(isinstance(result, dict), "BRIDGE_PROTOCOL", "Invalid worker result.")
            except Exception:
                worker = self.workers.pop(terminal, None)
                if worker:
                    worker.close()
                if not mutable:
                    raise TradeError("BRIDGE_UNAVAILABLE", "Worker request failed. Check runtime and Terminal configuration.") from None
                result = {"status": "unknown", "reason": "worker_response_unavailable", "retry_allowed": False}
            if mutable:
                # Preserve all ambiguous broker outcomes and never submit them a second time.
                state = result.get("state")
                if state not in ("filled", "closed"):
                    result = {"status": "review", "broker_result": result, "retry_allowed": False}
                with self.store.transaction():
                    self.store.db.execute("UPDATE broker_requests SET result=? WHERE id=?", (encode(result), request_id))
            return result
