"""SQLite state and durable receipts for the simulator, with atomic transactions."""
from contextlib import contextmanager, nullcontext
import json
from pathlib import Path
import sqlite3
import time
from ..contracts import require


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


# Match the legacy ASCII case-insensitive prefix. Missing status must stay visible.
ACTIVE = ("lower(substr(key,1,5))='pair:' AND "
          "coalesce(json_extract(value,'$.status'),'') NOT IN ('completed','rejected')")


PENDING = "lower(substr(key,1,6))='chain:' AND json_extract(value,'$.pending') IS NOT NULL"


class Store:
    def __init__(self, home):
        self.home = Path(home)
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.home / "simulator.sqlite", timeout=10, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        require(version in (0, 1), "DB_VERSION", "Unsupported database version.")
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS terminals(id TEXT PRIMARY KEY, running INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS accounts(
          id TEXT PRIMARY KEY, login TEXT NOT NULL, server TEXT NOT NULL,
          terminal TEXT UNIQUE REFERENCES terminals(id), algo INTEGER NOT NULL DEFAULT 0,
          balance TEXT NOT NULL DEFAULT '10000', UNIQUE(login, server));
        CREATE TABLE IF NOT EXISTS requests(
          id TEXT PRIMARY KEY, payload TEXT NOT NULL, result TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS positions(
          ticket TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES accounts(id),
          symbol TEXT NOT NULL, side TEXT NOT NULL, volume TEXT NOT NULL,
          entry TEXT NOT NULL, sl TEXT NOT NULL, tp TEXT NOT NULL,
          request_id TEXT UNIQUE NOT NULL, status TEXT NOT NULL DEFAULT 'open');
        CREATE TABLE IF NOT EXISTS events(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS states(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS open_positions_by_account ON positions(account) WHERE status='open';
        ''')
        self.writer_gate = nullcontext()
        if not version:
            self.db.execute('PRAGMA user_version=1')
        try:
            self.db.execute("SELECT json_extract('{}','$.status')")
        except sqlite3.OperationalError:
            self.pending_sql = "SELECT value FROM states WHERE key LIKE 'chain:%'"
            self.active_sql = "SELECT value FROM states WHERE key LIKE 'pair:%'"
        else:
            self.db.execute('CREATE INDEX IF NOT EXISTS pending_chains ON states(key) WHERE '+PENDING)
            self.pending_sql = 'SELECT value FROM states INDEXED BY pending_chains WHERE '+PENDING
            self.db.execute('CREATE INDEX IF NOT EXISTS unresolved_pairs ON states(key) WHERE '+ACTIVE)
            self.active_sql = 'SELECT value FROM states INDEXED BY unresolved_pairs WHERE '+ACTIVE
        (self.home / "simulator.sqlite").chmod(0o600)

    def pending_chains(self):
        for row in self.db.execute(self.pending_sql):
            chain = json.loads(row[0])
            if chain.get('pending') is not None:
                yield chain

    def active_pairs(self):
        for row in self.db.execute(self.active_sql):
            pair = json.loads(row[0])
            if pair.get('status') not in ('completed','rejected'):
                yield pair

    @contextmanager
    def transaction(self):
        # Paired lanes share only this in-process gate. SQLite remains the durable lock.
        with self.writer_gate:
            with self._transaction():
                yield

    @contextmanager
    def _transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def close(self):
        self.db.close()

    def event(self, kind, payload):
        self.db.execute("INSERT INTO events(at,kind,payload) VALUES(?,?,?)", (time.time(), kind, encode(payload)))

    def state(self, key, default=None):
        row = self.db.execute("SELECT value FROM states WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_state(self, key, value):
        self.db.execute("INSERT INTO states VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, encode(value)))

    def events(self, limit=100):
        return [dict(row) | {"payload": json.loads(row["payload"])} for row in
                self.db.execute("SELECT * FROM events ORDER BY seq DESC LIMIT ?", (limit,))]


@contextmanager
def report_snapshot(home):
    """Read the same WAL snapshot for runs and pairs without taking a writer lock."""
    path = Path(home).resolve() / 'simulator.sqlite'
    require(path.is_file(), 'LEDGER_MISSING', 'No ledger at this backend and home.')
    db = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, isolation_level=None)
    try:
        db.execute('BEGIN')
        yield db
    finally:
        db.close()
