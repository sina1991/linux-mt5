"""Versioned strategy plans and durable dispatch through existing execution units."""
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import sys
import time
from ..contracts import OrderIntent, TradeError, identifier, require
from .data import encode
from .mt5 import MT5
from .pair import Pair


MAX_INPUT = 65536


def strict_json(text):
    def pairs(values):
        result = {}
        for key, value in values:
            require(key not in result, 'STRATEGY_INPUT', 'Duplicate JSON keys are not allowed.')
            result[key] = value
        return result
    def constant(_):
        raise TradeError('STRATEGY_INPUT', 'Non-finite JSON numbers are not allowed.')
    try:
        value = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except (json.JSONDecodeError, RecursionError):
        raise TradeError('STRATEGY_INPUT', 'Provide a bounded valid JSON object.') from None
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        require(depth <= 32, 'STRATEGY_INPUT', 'Strategy JSON nesting exceeds 32 levels.')
        if isinstance(item, dict):
            pending.extend((child, depth+1) for child in item.values())
        elif isinstance(item, list):
            pending.extend((child, depth+1) for child in item)
    return value


def read_request(path):
    if path == '-':
        text = sys.stdin.read(MAX_INPUT+1)
    else:
        with Path(path).open(encoding='utf-8') as stream:
            text = stream.read(MAX_INPUT+1)
    require(len(text.encode('utf-8')) <= MAX_INPUT, 'STRATEGY_INPUT', 'Strategy input exceeds 64 KiB.')
    return strict_json(text)


def strategy_key(name, version, signal_id):
    for value in (name, version, signal_id):
        identifier(value)
    return 'st-' + hashlib.sha256(encode([name, version, signal_id]).encode()).hexdigest()[:48]


@dataclass(frozen=True)
class StrategyPlan:
    strategy: str
    version: str
    signal_id: str
    action: str
    mode: str
    orders: tuple
    request_id: str
    source: dict | None = None

    def payload(self):
        value = {'schema_version': '1.0', 'strategy': self.strategy, 'strategy_version': self.version,
                'signal_id': self.signal_id, 'action': self.action, 'mode': self.mode,
                'request_id': self.request_id, 'orders': [order.payload() for order in self.orders],
                'execution': False}
        if self.source is not None:
            value['source'] = dict(self.source)
        return value


def manual_orders(request, request_id):
    require('personal_account' not in request, 'STRATEGY_INPUT', 'manual-entry accepts one account.')
    return (order_from(request['order'], request_id),)


def pair_orders(request, request_id):
    require('personal_account' in request, 'STRATEGY_INPUT', 'two-sides needs personal_account.')
    identifier(request['personal_account'])
    prop = order_from(request['order'], request_id+':prop')
    require(prop.account_id != request['personal_account'], 'SAME_ACCOUNT', 'Pair accounts must differ.')
    require(prop.unit != 'price', 'PAIR_PRICE_UNSUPPORTED', 'This pair adapter supports cash or distance brackets.')
    return (prop, replace(prop, request_id=request_id+':personal', account_id=request['personal_account'],
                          side='sell' if prop.side == 'buy' else 'buy'))


def order_from(value, request_id):
    fields = {'account_id', 'symbol', 'side', 'volume', 'sl', 'tp', 'unit', 'expires_at'}
    require(isinstance(value, dict) and set(value) == fields, 'STRATEGY_INPUT', 'Order fields must match the strategy contract.')
    require(all(isinstance(value[key], str) for key in ('volume', 'sl', 'tp')),
            'STRATEGY_INPUT', 'Financial values must be decimal strings.')
    require(type(value['expires_at']) in (int, float), 'INVALID_EXPIRY', 'Expiry must be numeric Unix seconds.')
    return OrderIntent(request_id=request_id, **value)


class StrategyEngine:
    def __init__(self):
        self.providers = {}
        self.register('manual-entry', '1.0', 'single', manual_orders)
        self.register('two-sides', '1.0', 'pair', pair_orders)

    def register(self, name, version, mode, builder):
        identifier(name); identifier(version)
        require(mode in ('single', 'pair') and callable(builder), 'STRATEGY_PROVIDER', 'Invalid strategy provider.')
        require((name, version) not in self.providers, 'STRATEGY_EXISTS', 'Strategy version already registered.')
        self.providers[name, version] = (mode, builder)

    def list(self):
        return [{'strategy': name, 'strategy_version': version, 'mode': mode, 'actions': ['entry', 'hold']}
                for (name, version), (mode, _) in sorted(self.providers.items())]

    def evaluate(self, request, *, check_expiry=True, now=None):
        require(isinstance(request, dict), 'STRATEGY_INPUT', 'Strategy input must be an object.')
        common = {'schema_version', 'strategy', 'strategy_version', 'signal_id', 'action'}
        require(common <= set(request) and set(request) <= common | {'order', 'personal_account', 'source'}, 'STRATEGY_INPUT', 'Unexpected or missing strategy fields.')
        require(request['schema_version'] == '1.0', 'SCHEMA_VERSION', 'Unsupported strategy schema.')
        key = strategy_key(request['strategy'], request['strategy_version'], request['signal_id'])
        provider = self.providers.get((request['strategy'], request['strategy_version']))
        require(provider is not None, 'STRATEGY_NOT_FOUND', 'Unknown strategy version.')
        require(request['action'] in ('entry', 'hold'), 'INVALID_SIGNAL', 'Use entry or hold.')
        mode, builder = provider
        if request['action'] == 'hold':
            require(set(request) == common, 'STRATEGY_INPUT', 'hold must not contain order fields.')
            orders = ()
        else:
            require('order' in request, 'STRATEGY_INPUT', 'Entry needs an explicit order.')
            orders = tuple(builder(request, key))
            require(len(orders) == (1 if mode == 'single' else 2) and all(isinstance(order, OrderIntent) for order in orders),
                    'STRATEGY_PROVIDER', 'Strategy must return typed order intents.')
            for order in orders:
                order.validate(now=(time.time() if now is None else now) if check_expiry else 0)
            if 'source' in request:
                from .legacy_signals import validate_source
                validate_source(request, now=(time.time() if now is None else now) if check_expiry else None)
            if mode == 'pair':
                first, second = orders
                require(first.request_id == key+':prop' and second.request_id == key+':personal'
                        and first.account_id != second.account_id and first.symbol == second.symbol
                        and first.side != second.side and first.unit != 'price'
                        and all(getattr(first, field) == getattr(second, field) for field in ('volume','sl','tp','unit','expires_at')),
                        'STRATEGY_PROVIDER', 'Pair provider must match the existing Pair execution contract.')
            else:
                require(orders[0].request_id == key, 'STRATEGY_PROVIDER', 'Single order request ID must match the plan.')
        return StrategyPlan(request['strategy'], request['strategy_version'], request['signal_id'], request['action'], mode, orders, key,
                            dict(request['source']) if 'source' in request else None)


class StrategyRunner:
    def __init__(self, store, *, bridge=None, engine=None):
        self.store, self.bridge = store, bridge
        self.engine = StrategyEngine() if engine is None else engine
        self.backend = 'mt5' if bridge is not None else 'simulator'
        self.store.db.execute('''CREATE TABLE IF NOT EXISTS strategy_runs(
            id TEXT PRIMARY KEY, payload TEXT NOT NULL, plan TEXT NOT NULL, result TEXT NOT NULL)''')

    def row(self, name, version, signal_id):
        row = self.store.db.execute('SELECT * FROM strategy_runs WHERE id=?', (strategy_key(name, version, signal_id),)).fetchone()
        require(row is not None, 'STRATEGY_RUN_NOT_FOUND', 'Unknown strategy signal receipt.')
        return row

    def status(self, name, version, signal_id):
        return json.loads(self.row(name, version, signal_id)['result'])

    def identities(self, accounts):
        if self.bridge:
            from ..bridge.executor import BrokerExecutor
            executor = BrokerExecutor(self.bridge)
            return [executor.identity(account) for account in accounts]
        from .accounts import Accounts
        return [{key: value[key] for key in ('login', 'server', 'terminal')}
                for value in (Accounts(self.store).get(account) for account in accounts)]

    def run(self, request, *, dry_run=False, fault='none'):
        # Structural validation precedes lookup; expiry is checked only for a new dispatch.
        plan = self.engine.evaluate(request, check_expiry=False)
        if plan.action == 'entry':
            require(not (self.bridge and plan.mode == 'pair'), 'BACKEND_OPERATION_UNAVAILABLE', 'Broker Pair coordination is not implemented.')
        executor = None
        if self.bridge:
            from ..bridge.executor import BrokerExecutor
            executor = BrokerExecutor(self.bridge)
            dry_run = dry_run or any(self.bridge.config['accounts'].get(o.account_id,{}).get('dry_run',False)
                                     for o in plan.orders)
            require(fault == 'none', 'SIMULATOR_FAULT', 'Fault injection is simulator-only.')
        binding = self.identities(order.account_id for order in plan.orders)
        canonical = encode({'input': request, 'backend': self.backend, 'binding': binding, 'fault': fault, 'plan': plan.payload()})
        with self.store.transaction():
            previous = self.store.db.execute('SELECT payload,result FROM strategy_runs WHERE id=?', (plan.request_id,)).fetchone()
            if previous:
                require(previous['payload'] == canonical, 'REQUEST_CONFLICT', 'Signal ID reused with another input, plan or account identity.')
                return json.loads(previous['result']) | {'replayed': True}
            # Include expiry even when the signal is new but the lower request ID already exists.
            for order in plan.orders:
                order.validate()
            if 'source' in request:
                from .legacy_signals import validate_source
                validate_source(request, now=time.time())
            if not dry_run and plan.action == "entry":
                from .emergency import allow_entry
                allow_entry(self.store)
            initial = {'status': 'review', 'reason': 'reserved_before_dispatch', 'plan': plan.payload(), 'retry_allowed': False}
            if not dry_run:
                self.store.db.execute('INSERT INTO strategy_runs VALUES(?,?,?,?)',
                                      (plan.request_id, canonical, encode(plan.payload()), encode(initial)))
        if plan.action == 'hold':
            result = {'status': 'hold', 'submitted': False, 'plan': plan.payload()}
        else:
            # Any exception leaves the durable reservation in review, never automatic replay.
            if plan.mode == 'pair':
                parent = replace(plan.orders[0], request_id=plan.request_id)
                execution = Pair(self.store).run(parent, plan.orders[1].account_id, dry_run=dry_run, fault=fault)
            elif self.bridge:
                execution = executor.entry(plan.orders[0], dry_run=dry_run)
            else:
                execution = MT5(self.store).execute(plan.orders[0], dry_run=dry_run, fault=fault)
            status = execution.get('status', 'review')
            result = {'status': 'review' if status in ('unknown', 'partial', 'opening') else status,
                      'plan': plan.payload(), 'execution': execution}
        if dry_run:
            result['submitted'] = False
        if not dry_run:
            with self.store.transaction():
                self.store.db.execute('UPDATE strategy_runs SET result=? WHERE id=?', (encode(result), plan.request_id))
        return result

    def reconcile(self, name, version, signal_id):
        row = self.row(name, version, signal_id)
        result, plan = json.loads(row['result']), json.loads(row['plan'])
        if plan['action'] == 'hold':
            return dict(result, resend=False)
        saved = json.loads(row['payload'])
        require(self.identities(order['account_id'] for order in plan['orders']) == saved['binding'],
                'IDENTITY_CHANGED', 'Account identity changed since this strategy signal.')
        try:
            if self.bridge:
                from ..bridge.executor import BrokerExecutor
                executor = BrokerExecutor(self.bridge)
                lower_row = self.store.db.execute('SELECT payload FROM broker_jobs WHERE id=?', (plan['orders'][0]['request_id'],)).fetchone()
                if lower_row:
                    payload = json.loads(lower_row['payload'])
                    expected = {key: value for key, value in plan['orders'][0].items() if key != 'expires_at'}
                    require(payload.get('action') == 'entry' and payload.get('intent') == expected and payload.get('identity') == saved['binding'][0],
                            'REQUEST_CONFLICT', 'Lower broker receipt does not match the strategy plan.')
                evidence = executor.reconcile(plan['orders'][0]['request_id'])
                lower = evidence['receipt']
            elif plan['mode'] == 'pair':
                pair = Pair(self.store).status(plan['request_id'])
                expected = dict(plan['orders'][0], request_id=plan['request_id'])
                require(pair['payload'] == {'intent': expected, 'personal': plan['orders'][1]['account_id'], 'fault': saved['fault']},
                        'REQUEST_CONFLICT', 'Lower pair receipt does not match the strategy plan.')
                evidence = Pair(self.store).reconcile(plan['request_id'])
                lower = evidence['state']
            else:
                lower_row = self.store.db.execute('SELECT payload FROM requests WHERE id=?', (plan['orders'][0]['request_id'],)).fetchone()
                if lower_row:
                    require(json.loads(lower_row['payload']) == {'intent': plan['orders'][0], 'fault': saved['fault'], 'pair_id': None},
                            'REQUEST_CONFLICT', 'Lower simulator receipt does not match the strategy plan.')
                evidence = MT5(self.store).reconcile(plan['orders'][0]['request_id'])
                lower = evidence['request']
        except TradeError as exc:
            if exc.code not in ('REQUEST_NOT_FOUND', 'PAIR_NOT_FOUND'):
                raise
            return dict(result, evidence={'error': {'code': exc.code}}, resend=False)
        if result['status'] == 'review' and lower.get('status') in ('filled', 'closed', 'rejected', 'paired', 'completed'):
            result = dict(result, status=lower['status'], execution=lower, reconciled=True)
            with self.store.transaction():
                self.store.db.execute('UPDATE strategy_runs SET result=? WHERE id=?', (encode(result), row['id']))
        return dict(result, evidence=evidence, resend=False)
