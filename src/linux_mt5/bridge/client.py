"""Configured MT5 worker client with exclusive terminal ownership and durable reservations."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
from ..contracts import TradeError, identifier, require
from ..units.data import Store, encode
from ..units import latency
from .transport import TerminalWorker
from .evidence import rejected
from .settings import Settings, terminal_key

MUTATIONS = frozenset(("open", "close"))
READS = frozenset(("manual_quote", "manual_positions", "manual_history", "probe", "snapshot", "exposure", "positions", "observer_orders", "observer_history", "status", "configuration", "ready", "check", "recover_acknowledged", "risk_day", "paper_mark", "bars_m1", "time_tick"))


class Bridge:
    def __init__(self, home, config, worker_factory=TerminalWorker):
        self.store = Store(Path(home) / "broker")
        self.workers = {}
        self._lock_guard = threading.Lock()
        self._thread_locks = {}
        self._held_locks = set()
        self.worker_factory = worker_factory
        self.settings = None
        try:
            self.settings = Settings(config)
            self.config = self.settings.data
            self.store.db.execute('CREATE TABLE IF NOT EXISTS broker_requests(id TEXT PRIMARY KEY, payload TEXT NOT NULL, result TEXT NOT NULL)')
        except TradeError:
            self.close()
            raise
        except Exception:
            self.close()
            raise TradeError("BRIDGE_CONFIG", "Cannot load a valid bridge configuration.") from None

    def close(self):
        for worker in self.workers.values():
            worker.close()
        self.store.close()
        if self.settings is not None:
            self.settings.close()

    @contextmanager
    def terminal_lock(self, terminal):
        normalized = ("executor:" + terminal_key(terminal[9:])) if terminal.startswith("executor:") else terminal_key(terminal)
        key = hashlib.sha256(normalized.encode()).hexdigest()
        with self._lock_guard:
            thread_lock = self._thread_locks.setdefault(key, threading.RLock())
        if not thread_lock.acquire(blocking=False):
            raise TradeError("TERMINAL_BUSY", "Terminal has an in-flight request.")
        try:
            if key in self._held_locks:
                yield
                return
            with (self.store.home / (key + ".lock")).open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise TradeError("TERMINAL_BUSY", "Terminal has an in-flight request.") from None
                self._held_locks.add(key)
                try:
                    yield
                finally:
                    self._held_locks.remove(key)
                    fcntl.flock(lock, fcntl.LOCK_UN)
        finally:
            thread_lock.release()

    def terminal_request(self, terminal, operation, payload=None):
        require(operation in ("terminal_start", "terminal_status", "terminal_stop", "terminal_exposure"),
                "TERMINAL_OPERATION", "Unsupported process control operation.")
        require(self.settings.lock is not None, "CONFIG_CLOSED", "Reopen this bridge.")
        with self.terminal_lock(terminal):
            try:
                if terminal not in self.workers:
                    self.workers[terminal] = self.worker_factory(self.config["command"])
                result = self.workers[terminal].call([terminal, {}, operation, payload or {}], timeout=40)
                require(isinstance(result, dict), "BRIDGE_PROTOCOL", "Invalid process-control response.")
                return result
            except Exception:
                worker = self.workers.pop(terminal, None)
                if worker:
                    worker.close()
                raise TradeError("TERMINAL_CONTROL_UNCONFIRMED", "Process operation has no confirmed response. Inspect status before retrying.") from None

    def request(self, account_id, operation, payload=None, *, request_id=None, timeout=25, expected_process=None):
        require(operation in MUTATIONS | READS, "BRIDGE_OPERATION", "Unsupported bridge operation.")
        require(type(timeout) in (int, float) and 0 < timeout <= 120, "INVALID_TIMEOUT", "Timeout must be 0..120 seconds.")
        entry = self.config["accounts"].get(account_id)
        require(entry is not None, "ACCOUNT_NOT_FOUND", "Unknown configured account.")
        require(self.settings.lock is not None, "CONFIG_CLOSED", "Reopen this bridge after configuration contention.")
        terminal = entry.get("terminal")
        require(terminal is not None, "TERMINAL_NOT_ASSIGNED", "Assign a Terminal to this account first.")
        data = {} if payload is None else payload
        require(isinstance(data, dict), "BRIDGE_PAYLOAD", "Payload must be an object.")
        mutable = operation in MUTATIONS
        if mutable:
            require(not entry.get('dry_run', False), 'ACCOUNT_DRY_RUN', 'Account is read-only for trading.')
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
            if expected_process is not None:
                identity['expected_process'] = expected_process
            if operation == 'open':
                from .time_manager import TimeManager
                identity['time_guard'] = TimeManager(self).entry_guard(account_id,data.get('symbol'))
                identity['time_guard_required'] = True
            if mutable:
                with self.store.transaction():
                    row = self.store.db.execute("SELECT payload,result FROM broker_requests WHERE id=?", (request_id,)).fetchone()
                    if row:
                        require(row["payload"] == canonical, "REQUEST_CONFLICT", "Request ID reused with another payload.")
                        return json.loads(row["result"]) | {"replayed": True}
                    if operation == 'open':
                        from ..units.emergency import allow_entry
                        allow_entry(self.store)
                        # Direct transport callers must not bypass a profile hold.
                        if self.store.state('profile-broker-owner:' + account_id) is not None:
                            from ..units.reservations import check_reservation
                            job_id = request_id.removeprefix('entry:')
                            job = self.store.db.execute(
                                "SELECT payload,execution FROM broker_jobs WHERE id=? AND account=? AND state='unknown'",
                                (job_id, account_id)).fetchone()
                            require(request_id == 'entry:' + job_id and job is not None
                                    and job['execution'] == encode(data),
                                    'ACCOUNT_RESERVED', 'Pinned profile requires reserved executor job.')
                            check_reservation(self.store, account_id, json.loads(job['payload']).get('pair_id'))
                    self.store.db.execute("INSERT INTO broker_requests VALUES(?,?,?)", (request_id, canonical,
                        encode({"status": "unknown", "reason": "reserved_before_send", "retry_allowed": False})))
            try:
                if terminal not in self.workers:
                    self.workers[terminal] = self.worker_factory(self.config["command"])
                call = self.workers[terminal].call
                request = [terminal, identity, operation, data]
                result = latency.worker_call(call,request,timeout) if mutable else call(request,timeout=timeout)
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
                skipped = operation == 'close' and data.get('guard_limits') and state == 'guard_skipped' and result.get('submitted') is False
                daily_blocked = operation == 'open' and data.get('daily_gate') and state == 'daily_blocked' and result.get('submitted') is False
                time_blocked = operation == 'open' and state == 'time_blocked' and result.get('submitted') is False
                if state != ('filled' if operation == 'open' else 'closed') and not skipped and not daily_blocked and not time_blocked and not (operation == 'open' and rejected(result)):
                    result = {"status": "review", "broker_result": result, "retry_allowed": False}
                with self.store.transaction():
                    self.store.db.execute("UPDATE broker_requests SET result=? WHERE id=?", (encode(result), request_id))
            return result
