"""Version 2 explicit two-account execution; durable reservation before parallel I/O."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import fcntl
from decimal import Decimal
import json
import time

from ..contracts import OrderIntent, TradeError, identifier, require
from .data import Store
from .accounts import Accounts
from .mt5 import MT5

FINAL = ('completed', 'rejected')


def check_reservation(store, account, pair_id):
    for row in store.db.execute("SELECT value FROM states WHERE key LIKE 'pair:%'"):
        state = json.loads(row[0])
        if account in (state.get('prop'), state.get('personal')) and state['status'] not in FINAL:
            require(state['request_id'] == pair_id, 'ACCOUNT_RESERVED', 'Account has an unresolved pair.')


class Lane:
    """Single-thread-owned database and persistent terminal worker."""
    def __init__(self, store, bridge):
        self.home = store.home
        self.config = bridge.settings.path if bridge else None
        self.factory = bridge.worker_factory if bridge else None
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.bridge = None
        self.store = None

    def initialize(self):
        if self.store is None:
            if self.config:
                from ..bridge.client import Bridge
                from ..bridge.executor import BrokerExecutor
                self.bridge = Bridge(self.home.parent, self.config, worker_factory=self.factory)
                self.store = self.bridge.store
                self.executor = BrokerExecutor(self.bridge)
            else:
                self.store = Store(self.home)
                self.executor = MT5(self.store)

    def call(self, operation, *args):
        return self.pool.submit(self.invoke, operation, *args)

    def invoke(self, operation, *args):
        self.initialize()
        return getattr(self, operation)(*args)

    def entry(self, order, pair_id, dry_run, fault):
        kwargs = dict(pair_id=pair_id, dry_run=dry_run)
        if not self.bridge:
            kwargs['fault'] = fault
            return self.executor.execute(order, **kwargs)
        return self.executor.entry(order, **kwargs)

    def observe(self, order):
        if self.bridge:
            try:
                result = self.executor.reconcile(order.request_id)
            except TradeError as exc:
                if exc.code == 'REQUEST_NOT_FOUND':
                    return {'status': 'unknown'}
                raise
            receipt = result['receipt']
            evidence = result['evidence']
            return dict(status=receipt['status'], ticket=receipt.get('ticket'),
                        closed=evidence.get('state') == 'closed',
                        net=evidence.get('net'), receipt=receipt)
        try:
            result = self.executor.reconcile(order.request_id)
        except TradeError as exc:
            if exc.code == 'REQUEST_NOT_FOUND':
                return {'status': 'unknown'}
            raise
        receipt, position = result['request'], result['position']
        status = receipt['status']
        if position and status == 'unknown':
            status = 'filled' if Decimal(position['volume']) == Decimal(order.volume) else 'partial'
        return dict(status=status, ticket=position['ticket'] if position else None,
                    closed=bool(position and position['status'] == 'closed'), receipt=receipt)

    def exit(self, order, ticket, request_id):
        if self.bridge:
            return self.executor.close(order.account_id, ticket, request_id)
        return self.executor.close_position(order.account_id, ticket, request_id)

    def dispose(self):
        if self.bridge:
            self.bridge.close()
        elif self.store:
            self.store.close()

    def close(self):
        try:
            self.pool.submit(self.dispose).result()
        finally:
            self.pool.shutdown()


class Coordinator:
    """Explicit independent legs; one coordinator per durable pair ID."""
    def __init__(self, store, bridge=None):
        self.store, self.bridge = store, bridge

    @contextmanager
    def lock(self, key):
        identifier(key)
        with (self.store.home / ('pair-v2-' + key + '.lock')).open('a') as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise TradeError('PAIR_BUSY', 'Pair operation already running.') from None
            yield

    def status(self, key):
        state = self.store.state('pair:' + key)
        require(state and state.get('protocol') == 2, 'PAIR_NOT_FOUND', 'Unknown version 2 pair.')
        return state

    def save(self, state):
        with self.store.transaction():
            self.store.set_state('pair:' + state['request_id'], state)

    def identity(self, account):
        if self.bridge:
            from ..bridge.executor import BrokerExecutor
            return BrokerExecutor(self.bridge).identity(account)
        entry = Accounts(self.store).get(account)
        return {k: entry[k] for k in ('login', 'server', 'terminal')}

    @contextmanager
    def lanes(self):
        lanes = [Lane(self.store, self.bridge), Lane(self.store, self.bridge)]
        try:
            yield lanes
        finally:
            for lane in lanes:
                lane.close()

    @staticmethod
    def parallel(lanes, operation, arguments):
        futures = [lane.call(operation, *args) for lane, args in zip(lanes, arguments)]
        results = []
        for future in futures:
            try:
                results.append(future.result())
            except Exception:
                results.append({'status': 'unknown', 'retry_allowed': False})
        return results

    def run(self, key, orders, *, dry_run=False, faults=('none', 'none')):
        identifier(key)
        require(len(key) <= 80 and len(orders) == 2, 'PAIR_INPUT', 'Two orders and a bounded pair ID required.')
        prop, personal = orders
        require(prop.request_id == key+':prop' and personal.request_id == key+':personal'
                and prop.account_id != personal.account_id and prop.side != personal.side,
                'PAIR_INPUT', 'Require distinct accounts, opposite sides and stable child IDs.')
        require(not self.bridge or faults == ('none', 'none'), 'SIMULATOR_FAULT', 'Fault injection is simulator-only.')
        for order in orders:
            order.validate(now=0)
        binding = [self.identity(o.account_id) for o in orders]
        payload = {'orders': [o.payload() for o in orders], 'binding': binding, 'faults': list(faults)}
        with self.lock(key):
            old = self.store.state('pair:' + key)
            if old:
                require(old.get('protocol') == 2 and old['payload'] == payload,
                        'REQUEST_CONFLICT', 'Pair ID reused with another payload.')
                return dict(old, replayed=True)
            for order in orders:
                order.validate()
            with self.lanes() as lanes:
                checks = self.parallel(lanes, 'entry', [(o, key, True, f) for o, f in zip(orders, faults)])
                require(all(x.get('status') == 'validated' for x in checks), 'PAIR_PREFLIGHT', 'Both risk checks must succeed.')
                if dry_run:
                    return {'status': 'validated', 'submitted': False}
                state = dict(protocol=2, request_id=key, prop=prop.account_id, personal=personal.account_id,
                             payload=payload, status='opening', started_at=time.time())
                with self.store.transaction():
                    require(self.store.state('pair:' + key) is None, 'PAIR_EXISTS', 'Pair already exists.')
                    for order in orders:
                        check_reservation(self.store, order.account_id, key)
                        if self.bridge:
                            require(not self.store.db.execute("SELECT 1 FROM broker_jobs WHERE account=? AND state IN ('unknown','review','filled')", (order.account_id,)).fetchone(),
                                    'ACCOUNT_BUSY', 'Account has managed or unresolved exposure.')
                        else:
                            Accounts(self.store).idle(order.account_id)
                    self.store.set_state('pair:' + key, state)
                started = time.monotonic_ns()
                state['results'] = self.parallel(lanes, 'entry', [(o, key, False, f) for o, f in zip(orders, faults)])
                state['dispatch_ms'] = (time.monotonic_ns()-started)/1e6
                state['status'] = 'review'
                self.save(state)
                return self.inspect(state, orders, lanes)

    def inspect(self, state, orders, lanes):
        observed = self.parallel(lanes, 'observe', [(o,) for o in orders])
        state['observed'] = observed
        statuses = [o['status'] for o in observed]
        # Close only a positively identified live leg if its peer is definitively
        # rejected/closed, or when an incomplete pair has a known partial fill.
        compensate = ('rejected' in statuses or 'partial' in statuses
                      or any(o.get('closed') for o in observed) or state.get('closing')
                      or (time.time() >= state['started_at'] + 30 and any(s == 'unknown' or s == 'review' for s in statuses)))
        if compensate:
            state['closing'] = True
            self.save(state)
            for lane, order, evidence in zip(lanes, orders, observed):
                if evidence.get('ticket') and not evidence.get('closed') and evidence['status'] in ('filled', 'partial'):
                    try:
                        lane.call('exit', order, evidence['ticket'], order.request_id+':exit').result()
                    except Exception:
                        pass   # Durable entry/exit receipt remains reserved for inspection.
            observed = self.parallel(lanes, 'observe', [(o,) for o in orders])
            state['observed'] = observed
        if all(o['status'] == 'rejected' for o in observed):
            state['status'] = 'rejected'
        elif all(o['status'] == 'rejected' or o.get('closed') for o in observed):
            state['status'] = 'completed'
        elif not state.get('closing') and all(o['status'] == 'filled' and not o.get('closed') for o in observed):
            state['status'] = 'paired'
        else:
            state['status'] = 'review'
        self.save(state)
        return state

    def reconcile(self, key, *, close=False, lanes=None):
        with self.lock(key):
            state = self.status(key)
            if state['status'] in FINAL:
                return state
            orders = [OrderIntent(**o) for o in state['payload']['orders']]
            require([self.identity(o.account_id) for o in orders] == state['payload']['binding'],
                    'IDENTITY_CHANGED', 'Pair accounts changed.')
            if close:
                state['closing'] = True
                self.save(state)
            if lanes is not None:
                return self.inspect(state, orders, lanes)
            with self.lanes() as local_lanes:
                return self.inspect(state, orders, local_lanes)
