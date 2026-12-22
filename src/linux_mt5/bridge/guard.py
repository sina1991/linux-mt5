"""Explicitly started account-scoped exit guard using fresh managed-position evidence."""
from decimal import Decimal
import json
import math
import signal
import time
import uuid
from ..contracts import TradeError, require
from ..units.data import encode
from ..units.risk import guard_limits, guard_decision
from .client import Bridge
from .executor import BrokerExecutor
from .lifecycle import terminal_control
from .settings import runtime_identity


class GuardSignal(BaseException):
    def __init__(self, number):
        self.number = number


class Guard:
    def __init__(self, home, config, account, *, loss_limit=None, profit_limit=None,
                 interval=1, dry_run=False, bridge_factory=None, sleep=time.sleep):
        require(bool(config), 'BRIDGE_CONFIG', 'Provide --bridge-config PATH.')
        require(type(interval) in (int, float) and math.isfinite(interval) and interval > 0,
                'GUARD_INTERVAL', 'Interval must be finite and positive.')
        self.home, self.config, self.account = home, config, account
        self.limits = guard_limits(loss_limit, profit_limit)
        self.interval, self.dry_run, self.sleep = interval, dry_run, sleep
        self.factory = Bridge if bridge_factory is None else bridge_factory
        self.workers, self.runtime = {}, None

    def close(self):
        for worker in self.workers.values():
            worker.close()
        self.workers.clear()

    def poll(self):
        bridge = self.factory(self.home, self.config)
        try:
            runtime = runtime_identity(bridge.config, bridge.settings.path)
            if self.runtime != runtime:
                self.close()
                self.runtime = runtime
            active = {entry.get('terminal') for entry in bridge.config['accounts'].values()}
            for path in list(self.workers):
                if path not in active:
                    self.workers.pop(path).close()
            bridge.workers = self.workers
            executor = BrokerExecutor(bridge)
            identity = executor.identity(self.account)
            with bridge.terminal_lock('executor:' + identity['terminal']):
                entry = bridge.config['accounts'][self.account]
                control = terminal_control(bridge.store, bridge.settings, entry)
                if control.get('phase') in ('stopped', 'stopping', 'stop_pending', 'starting', 'unknown'):
                    worker = bridge.workers.pop(identity['terminal'], None)
                    if worker:
                        worker.close()
                    return {'status': 'paused', 'reason': 'TERMINAL_LIFECYCLE', 'account_id': self.account}
                unresolved = bridge.store.db.execute("SELECT id FROM broker_jobs WHERE account=? AND state IN ('review','unknown')", (self.account,)).fetchall()
                if unresolved:
                    return {'status': 'review', 'account_id': self.account, 'requests': [row['id'] for row in unresolved], 'resend': False}
                managed = executor.managed(self.account, retire_closed=not self.dry_run)
                require(len(managed) <= 1, 'GUARD_POSITION_LIMIT', 'Guard currently supports one managed position per account.')
                if not managed:
                    return {'status': 'idle', 'account_id': self.account, 'reason': 'NO_MANAGED_POSITION'}
                row = managed[0]
                require(json.loads(row['payload'])['identity'] == identity, 'IDENTITY_CHANGED', 'Account assignment changed since entry.')
                receipt = json.loads(row['result'])
                execution = json.loads(row['execution'])
                execution.update({key: receipt[key] for key in ('position', 'order_id', 'stop_price', 'target_price')})
                observed = bridge.request(self.account, 'status', execution)
                if observed.get('state') == 'closed':
                    if not self.dry_run:
                        executor.retire(row['id'])
                    return {'status': 'closed', 'account_id': self.account, 'submitted': False}
                require(observed.get('state') == 'open' and str(observed.get('ticket')) == str(receipt['ticket']),
                        'GUARD_EVIDENCE', 'A matching open position was not confirmed.')
                require('floating' in observed and 'floating_swap' in observed, 'GUARD_EVIDENCE', 'Profit and swap observations are required.')
                pnl = Decimal(str(observed['floating'])) + Decimal(str(observed['floating_swap']))
                decision = guard_decision(pnl, self.limits)
                result = dict(decision, status='watching', account_id=self.account, ticket=receipt['ticket'],
                              limits=self.limits, dry_run=self.dry_run, submitted=False)
                if decision['close_required'] and not self.dry_run:
                    permissions = bridge.request(self.account, 'probe')
                    require(permissions.get('connected') is True, 'CONNECTION_UNVERIFIED', 'Connection was not confirmed.')
                    require(str(permissions.get('login')) == str(identity['login']) and permissions.get('server') == identity['server'],
                            'IDENTITY_CHANGED', 'Broker identity does not match the managed position.')
                    if not all(permissions.get(key) is True for key in ('account_trading', 'expert_allowed', 'terminal_trading', 'python_api')):
                        return dict(result, status='blocked', reason='TRADING_DISABLED')
                    # A fresh ID is safe only while reserve() proves no uncertain prior operation.
                    # Only an explicit worker guard_skipped response permits a subsequent attempt.
                    closed = executor.close(self.account, receipt['ticket'], 'guard-' + uuid.uuid4().hex, guard=self.limits)
                    result.update(status=closed['status'], request_id=closed['request_id'],
                                  submitted=False if closed['status'] == 'skipped' else None,
                                  close_requested=True, retry_allowed=False)
                return result
        finally:
            self.workers = bridge.workers
            bridge.workers = {}
            bridge.close()

    def run(self, *, count=0, emit=None):
        emit = (lambda value: print(encode(value), flush=True)) if emit is None else emit
        cycle, code, installed, old, failures = 0, 0, False, None, 0
        def terminate(number, _):
            raise GuardSignal(number)
        try:
            require(type(count) is int and count >= 0, 'GUARD_COUNT', 'Count must be non-negative. Zero means continuous.')
            try:
                old = signal.signal(signal.SIGTERM, terminate)
                installed = True
            except ValueError:
                pass
            while count == 0 or cycle < count:
                delay, stop = self.interval, False
                try:
                    result = self.poll()
                    failures = 0
                    code = 3 if result['status'] in ('paused', 'blocked', 'review', 'unknown') else 0
                    stop = result['status'] in ('review', 'unknown')
                    envelope = {'ok': True, 'data': result}
                except TradeError as exc:
                    code = 3
                    failures += 1
                    stop = exc.code not in ('BRIDGE_UNAVAILABLE', 'TERMINAL_BUSY', 'CONFIG_BUSY')
                    delay = min(max(30, self.interval), self.interval * (2 ** min(failures - 1, 10)))
                    envelope = {'ok': False, 'error': {'code': exc.code}}
                except (ValueError, TypeError, ArithmeticError, KeyError):
                    code, stop = 3, True
                    envelope = {'ok': False, 'error': {'code': 'GUARD_EVIDENCE'}}
                emit(dict(envelope, schema_version='1.0', backend='mt5', event='risk.guard', cycle=cycle+1))
                cycle += 1
                if stop:
                    # Uncertainty and malformed evidence require operator review, never a new close.
                    return code
                if count == 0 or cycle < count:
                    self.sleep(delay)
            return code
        except (KeyboardInterrupt, GuardSignal) as exc:
            number = exc.number if isinstance(exc, GuardSignal) else signal.SIGINT
            emit({'schema_version': '1.0', 'ok': True, 'backend': 'mt5', 'event': 'risk.guard.stopped', 'signal': number, 'cycles': cycle})
            return 128 + number
        except BrokenPipeError:
            return 0
        finally:
            if installed:
                signal.signal(signal.SIGTERM, old)
            self.close()
