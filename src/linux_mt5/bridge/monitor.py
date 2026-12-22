"""Read-only account polling with durable samples, identity-aware caching and backoff."""
from contextlib import nullcontext
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import time
from ..contracts import TradeError, require
from ..units.accounts import Accounts
from ..units.data import Store, encode
from .accounts import BrokerAccounts
from .client import Bridge
from .settings import Settings, terminal_key, runtime_identity

FIELDS = ('balance', 'equity', 'currency', 'trade_mode', 'account_trading', 'expert_allowed',
          'terminal_trading', 'python_api', 'simulated', 'equity_model')


def identity(entry, runtime):
    terminal = entry.get('terminal')
    terminal = terminal_key(terminal) if terminal and runtime[0] == 'mt5' else terminal
    return hashlib.sha256(encode([str(entry['login']), entry['server'], terminal, entry.get('password_env'), runtime]).encode()).hexdigest()


def finite_number(value, name):
    require(not isinstance(value, bool) and isinstance(value, (int, float, str)), 'MONITOR_SAMPLE', 'Invalid numeric observation.')
    try:
        valid = math.isfinite(float(value))
    except (ValueError, OverflowError):
        valid = False
    require(valid, 'MONITOR_SAMPLE', name + ' must be finite.')
    return value


def sample_data(result):
    finite_number(result.get('balance'), 'balance')
    finite_number(result.get('equity'), 'equity')
    require(isinstance(result.get('currency'), str) and 0 < len(result['currency']) <= 16,
            'MONITOR_SAMPLE', 'Currency is unavailable.')
    for key in ('account_trading', 'expert_allowed', 'terminal_trading', 'python_api', 'simulated'):
        require(key not in result or type(result[key]) is bool, 'MONITOR_SAMPLE', 'Invalid permission observation.')
    require('trade_mode' not in result or type(result['trade_mode']) is int, 'MONITOR_SAMPLE', 'Invalid account mode.')
    require('equity_model' not in result or isinstance(result['equity_model'], str), 'MONITOR_SAMPLE', 'Invalid observation model.')
    return {key: result[key] for key in FIELDS if key in result}


class Samples:
    def __init__(self, store, clock=time.time):
        self.store, self.clock = store, clock
        store.db.execute('''CREATE TABLE IF NOT EXISTS monitor_samples(
            scope TEXT NOT NULL, account TEXT NOT NULL, identity TEXT NOT NULL, record TEXT NOT NULL,
            PRIMARY KEY(scope,account))''')

    def get(self, scope, alias, fingerprint):
        row = self.store.db.execute('SELECT identity,record FROM monitor_samples WHERE scope=? AND account=?', (scope, alias)).fetchone()
        return json.loads(row['record']) if row and row['identity'] == fingerprint else None

    def put(self, scope, alias, fingerprint, data, error, interval, cap):
        checked = self.clock()
        with self.store.transaction():
            previous = self.get(scope, alias, fingerprint)
            if error is None:
                record = {'account_id': alias, 'status': 'connected', 'checked_at': checked,
                          'last_success_at': checked, 'data': data, 'error': None,
                          'consecutive_failures': 0, 'next_delay': interval}
            else:
                paused = error in ('TERMINAL_STOPPED', 'TERMINAL_START_UNCONFIRMED')
                failures = 0 if paused else (previous['consecutive_failures'] if previous else 0) + 1
                delay = interval if failures <= 1 else min(cap, max(interval, previous['next_delay'] * 2))
                record = {'account_id': alias, 'status': 'paused' if paused else 'unavailable', 'checked_at': checked,
                          'last_success_at': previous['last_success_at'] if previous else None,
                          'data': previous['data'] if previous else None, 'error': {'code': error},
                          'consecutive_failures': failures, 'next_delay': delay}
            self.store.db.execute('INSERT INTO monitor_samples VALUES(?,?,?,?) ON CONFLICT(scope,account) DO UPDATE SET identity=excluded.identity,record=excluded.record',
                                  (scope, alias, fingerprint, encode(record)))
            if previous is None or (previous['status'], previous['error']) != (record['status'], record['error']):
                self.store.event('account.monitor.changed', {'account_id': alias, 'status': record['status'], 'error': record['error']})
        return record

    def view(self, record, alias, freshness, cached, polled=False, next_poll_in=None):
        if record is None:
            record = {'account_id': alias, 'status': 'not_checked', 'checked_at': None, 'last_success_at': None,
                      'data': None, 'error': None, 'consecutive_failures': 0, 'next_delay': None}
        result = dict(record)
        last = record['last_success_at']
        now = self.clock()
        clock_skew = last is not None and now < last
        age = max(0, now - last) if last is not None else None
        result.update(age_seconds=age, clock_skew=clock_skew, stale=record['status'] != 'connected' or age is None or age > freshness or clock_skew,
                      from_cache=cached, polled=polled, next_poll_in=next_poll_in)
        return result


class MonitorSignal(BaseException):
    def __init__(self, number):
        self.number = number


class Monitor:
    def __init__(self, home, *, backend='mt5', config=None, interval=10, max_backoff=None, freshness=30,
                 bridge_factory=None, clock=time.time, monotonic=time.monotonic, sleep=time.sleep):
        require(backend in ('mt5', 'simulator'), 'BACKEND_UNAVAILABLE', 'Unknown monitoring backend.')
        for value in (interval, freshness):
            require(type(value) in (int, float) and math.isfinite(value) and value >= .1,
                    'MONITOR_INTERVAL', 'Interval and freshness must be finite and at least 0.1 seconds.')
        cap = max(60, interval) if max_backoff is None else max_backoff
        require(type(cap) in (int, float) and math.isfinite(cap) and cap >= interval,
                'MONITOR_INTERVAL', 'max-backoff must be finite and at least interval.')
        require(backend != 'mt5' or config, 'BRIDGE_CONFIG', 'Provide --bridge-config PATH.')
        self.home, self.backend = Path(home), backend
        self.config = str(Path(config).resolve()) if backend == 'mt5' else None
        self.interval, self.cap, self.freshness = interval, cap, freshness
        self.bridge_factory = Bridge if bridge_factory is None else bridge_factory
        self.clock, self.monotonic, self.sleep = clock, monotonic, sleep
        self.scope = self.config if backend == 'mt5' else 'simulator'
        self.store = Store(self.home / 'broker' if backend == 'mt5' else self.home)
        self.samples = Samples(self.store, clock)
        self.workers, self.pool_runtime, self.schedule, self.controls = {}, None, {}, {}

    def close(self):
        for worker in self.workers.values():
            worker.close()
        self.workers.clear()
        self.store.close()

    def runtime(self, config):
        return [self.backend, self.scope, config.get('command'), os.environ.get('WINEPREFIX')]

    def selection(self, entries, alias, all_accounts):
        require((alias is not None) != all_accounts, 'CLI_USAGE', 'Choose one account or --all.')
        if alias is not None:
            require(alias in entries, 'ACCOUNT_NOT_FOUND', 'Account is not registered.')
            return [alias]
        return sorted(entries)

    def _pool(self, bridge, runtime):
        if runtime != self.pool_runtime:
            for worker in self.workers.values():
                worker.close()
            self.workers.clear()
            self.pool_runtime = runtime
        active = {entry.get('terminal') for entry in bridge.config['accounts'].values()}
        for path in list(self.workers):
            if path not in active:
                self.workers.pop(path).close()
        bridge.workers = self.workers

    def control(self, settings, entry):
        path = entry.get('terminal')
        if path is None or not self.store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='terminal_processes'").fetchone():
            return {}
        row = self.store.db.execute('SELECT record FROM terminal_processes WHERE path=?', (terminal_key(path),)).fetchone()
        record = json.loads(row[0]) if row else {}
        return record if record.get('runtime') == runtime_identity(settings.data, settings.path) else {}

    def poll(self, alias=None, *, all_accounts=False):
        bridge = None
        try:
            if self.backend == 'mt5':
                bridge = self.bridge_factory(self.home, self.config)
                runtime = self.runtime(bridge.config)
                self._pool(bridge, runtime)
                entries = bridge.config['accounts']
                accounts = BrokerAccounts(bridge)
            else:
                accounts = Accounts(self.store)
                entries = {entry['id']: entry for entry in accounts.list()}
                runtime = self.runtime({})
            selected = self.selection(entries, alias, all_accounts)
            result = []
            active = set()
            for name in selected:
                fingerprint = identity(entries[name], runtime)
                key = (name, fingerprint)
                active.add(key)
                control = self.control(bridge.settings, entries[name]) if bridge else {}
                control_key = encode(control)
                if self.controls.get(name) != control_key:
                    self.schedule.pop(key, None)
                    self.controls[name] = control_key
                due = self.schedule.get(key, 0)
                if due > self.monotonic():
                    result.append(self.samples.view(self.samples.get(self.scope, name, fingerprint), name, self.freshness,
                                                    cached=True, next_poll_in=due-self.monotonic()))
                    continue
                error = None
                data = None
                try:
                    path = entries[name].get('terminal')
                    lock = bridge.terminal_lock('executor:' + path) if bridge and path else nullcontext()
                    with lock:
                        # Re-read process intent under the same lock as start/stop. A stop
                        # completed after the scheduling check must not be undone by initialize().
                        current = self.control(bridge.settings, entries[name]) if bridge else {}
                        self.controls[name] = encode(current)
                        blocked = current.get('phase') in ('stopped', 'stopping', 'stop_pending', 'starting', 'unknown')
                        if blocked:
                            worker = bridge.workers.pop(path, None)
                            if worker:
                                worker.close()
                            code = 'TERMINAL_START_UNCONFIRMED' if current.get('action') == 'start' else 'TERMINAL_STOPPED'
                            raise TradeError(code, 'Terminal lifecycle requires explicit operator action.')
                        observed = accounts.status(name, record_event=False) if bridge else accounts.status(name)
                        require(observed.get('connected') is True, observed.get('reason', 'TERMINAL_OFFLINE'), 'Connection not observed.')
                        require(not bridge or observed.get('verified') is True, 'CONNECTION_UNVERIFIED', 'Identity not verified.')
                        if not bridge:
                            observed = dict(observed, account_trading=bool(observed['algo']), expert_allowed=bool(observed['algo']),
                                            terminal_trading=bool(observed['algo']), python_api=True)
                        data = sample_data(observed)
                except TradeError as exc:
                    # Codes are the public contract. Exception messages may contain runtime details.
                    error = exc.code if isinstance(exc.code, str) and exc.code.isascii() and len(exc.code) <= 64 and exc.code.replace('_', '').isalnum() else 'MONITOR_CHECK_FAILED'
                except (ValueError, TypeError, ArithmeticError, KeyError):
                    error = 'MONITOR_SAMPLE'
                record = self.samples.put(self.scope, name, fingerprint, data, error, self.interval, self.cap)
                self.schedule[key] = self.monotonic() + record['next_delay']
                result.append(self.samples.view(record, name, self.freshness, cached=False, polled=True,
                                                next_poll_in=record['next_delay']))
            self.schedule = {key: value for key, value in self.schedule.items() if key in active}
            self.controls = {name: value for name, value in self.controls.items() if name in selected}
            due_by_name = {name: due for (name, _), due in self.schedule.items()}
            return [self.samples.view(item, item['account_id'], self.freshness, item['from_cache'], item['polled'],
                                      max(0, due_by_name[item['account_id']] - self.monotonic())) for item in result]
        finally:
            if bridge is not None:
                # Preserve idle workers, release DB/config locks between polling cycles.
                self.workers = bridge.workers
                bridge.workers = {}
                bridge.close()

    def last(self, alias=None, *, all_accounts=False):
        settings = None
        try:
            if self.backend == 'mt5':
                settings = Settings(self.config)
                entries, runtime = settings.data['accounts'], self.runtime(settings.data)
            else:
                entries = {entry['id']: entry for entry in Accounts(self.store).list()}
                runtime = self.runtime({})
            selected = self.selection(entries, alias, all_accounts)
            result = []
            for name in selected:
                sample = self.samples.view(self.samples.get(self.scope, name, identity(entries[name], runtime)), name,
                                           self.freshness, cached=True)
                control = self.control(settings, entries[name]) if settings else {}
                if control.get('phase') in ('stopped', 'stopping', 'stop_pending', 'starting', 'unknown'):
                    code = 'TERMINAL_START_UNCONFIRMED' if control.get('action') == 'start' else 'TERMINAL_STOPPED'
                    sample.update(status='paused', stale=True, error={'code': code})
                result.append(sample)
            return result
        finally:
            if settings:
                settings.close()

    def run(self, alias=None, *, all_accounts=False, count=0, emit=None):
        emit = (lambda value: print(encode(value), flush=True)) if emit is None else emit
        cycle, last_code, global_failures = 0, 0, 0
        old_handler = None
        installed = False
        def terminate(number, _):
            raise MonitorSignal(number)
        try:
            require(type(count) is int and count >= 0, 'MONITOR_COUNT', 'Count must be non-negative. Zero means continuous.')
            self.selection({alias: {}} if alias is not None else {}, alias, all_accounts)
            try:
                old_handler = signal.signal(signal.SIGTERM, terminate)
                installed = True
            except ValueError:
                pass  # API callers outside the main thread still get normal cleanup.
            while count == 0 or cycle < count:
                delay = self.interval
                try:
                    snapshots = self.poll(alias, all_accounts=all_accounts)
                    global_failures = 0
                    last_code = 3 if any(s['status'] != 'connected' or s['stale'] for s in snapshots) else 0
                    envelope = {'schema_version': '1.0', 'ok': True, 'backend': self.backend,
                                'event': 'account.monitor', 'cycle': cycle+1, 'data': snapshots}
                except TradeError as exc:
                    global_failures += 1
                    delay = self.interval if global_failures == 1 else min(self.cap, self._global_delay * 2)
                    self._global_delay = delay
                    last_code = 3
                    envelope = {'schema_version': '1.0', 'ok': False, 'backend': self.backend,
                                'event': 'account.monitor', 'cycle': cycle+1,
                                'error': {'code': exc.code}, 'data': [], 'next_poll_in': delay}
                emit(envelope)
                cycle += 1
                if count == 0 or cycle < count:
                    self.sleep(delay)
            return last_code
        except (KeyboardInterrupt, MonitorSignal) as exc:
            number = exc.number if isinstance(exc, MonitorSignal) else signal.SIGINT
            emit({'schema_version': '1.0', 'ok': True, 'backend': self.backend,
                  'event': 'account.monitor.stopped', 'signal': number, 'cycles': cycle})
            return 128 + number
        except BrokenPipeError:
            return 0
        finally:
            if installed:
                signal.signal(signal.SIGTERM, old_handler)
            self.close()
