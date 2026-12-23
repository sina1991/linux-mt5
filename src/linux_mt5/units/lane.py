"""Thread-local simulator or MT5 execution adapter."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
from ..contracts import TradeError, require
from .data import Store
from . import latency
from .mt5 import MT5


class Lane:
    """Single-thread-owned database and persistent terminal worker."""
    def __init__(self, store, bridge):
        self.home = store.home
        self.config = bridge.settings.path if bridge else None
        self.factory = bridge.worker_factory if bridge else None
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.bridge = None
        self.store = None
        self.writer_gate = None
        self.timing = {}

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
            if self.writer_gate is not None:
                self.store.writer_gate = self.writer_gate

    def call(self, operation, *args):
        return self.pool.submit(self.invoke, operation, *args)

    def invoke(self, operation, *args):
        if operation in ('entry','exit'):
            self.timing = {}
            self.initialize()
            return latency.measure(self.timing,getattr(self,operation),*args)
        self.initialize()
        return getattr(self, operation)(*args)

    def read(self, account, operation, payload=None):
        from ..bridge.lifecycle import terminal_control
        entry = self.bridge.config['accounts'][account]
        if operation=='paper_mark':
            payload = dict(payload,tick_offset_minutes=entry.get('tick_offset_minutes'))
        with self.bridge.terminal_lock('executor:' + entry['terminal']):
            require(terminal_control(self.store, self.bridge.settings, entry).get('phase')
                    not in ('stopped', 'starting', 'stopping', 'stop_pending', 'unknown'),
                    'TERMINAL_STOPPED', 'Check the terminal lifecycle before reading.')
            return self.bridge.request(account, operation, payload)

    def entry(self, order, pair_id, dry_run, fault):
        kwargs = dict(pair_id=pair_id, dry_run=dry_run)
        if not self.bridge:
            kwargs['fault'] = fault
            return self.executor.execute(order, **kwargs)
        return self.executor.entry(order, **kwargs)

    def observe(self, order):
        if self.bridge:
            row = self.store.db.execute('SELECT payload FROM broker_jobs WHERE id=?',(order.request_id,)).fetchone()
            if row:
                stored = json.loads(row['payload'])
                intent = order.payload()
                intent.pop('expires_at')
                require(stored.get('action')=='entry' and stored.get('intent')==intent
                        and stored.get('pair_id')==order.request_id.rsplit(':',1)[0],
                        'PAIR_CONFLICT', 'Unrelated broker job cannot be used as evidence.')
            try:
                result = self.executor.reconcile(order.request_id)
            except TradeError as exc:
                if exc.code == 'REQUEST_NOT_FOUND':
                    return {'status': 'unknown'}
                raise
            receipt = result['receipt']
            evidence = result['evidence']
            if receipt['status'] == 'filled' and not (
                    evidence.get('state') == 'closed' or
                    (evidence.get('state') == 'open' and receipt.get('ticket')
                     and evidence.get('ticket') == receipt['ticket'])):
                return {'status': 'unknown', 'reason': 'position_unverified'}
            if receipt["status"] == "filled" and evidence.get("state") == "closed":
                exit_id = order.request_id + ':exit'
                pending = self.store.db.execute(
                    "SELECT payload,execution FROM broker_jobs WHERE id=? AND state IN ('review','unknown')",
                    (exit_id,)).fetchone()
                if pending:
                    close = json.loads(pending['payload'])
                    execution = json.loads(pending['execution'])
                    require(close.get('action')=='close' and close.get('account')==order.account_id
                            and close.get('ticket')==str(receipt.get('ticket'))
                            and all(execution.get(k)==receipt.get(k) for k in ('position','order_id')),
                            'PAIR_CONFLICT', 'Unrelated close job.')
                    if self.executor.reconcile(exit_id)['status'] != 'closed':
                        return dict(status='review', reason='exit_unverified')
            return dict(status='partial' if receipt.get('partial_fill') else receipt['status'], ticket=receipt.get('ticket'),
                        partial_pending=(receipt.get('broker_result') or {}).get('state')=='partial',
                        closed=receipt["status"]=="filled" and evidence.get("state")=="closed",
                        net=evidence.get('net'), receipt=receipt, closed_at_ms=evidence.get('closed_at'),
                        reason=evidence.get('reason'))
        try:
            result = self.executor.reconcile(order.request_id)
        except TradeError as exc:
            if exc.code == 'REQUEST_NOT_FOUND':
                return {'status': 'unknown'}
            raise
        row = self.store.db.execute('SELECT payload FROM requests WHERE id=?',(order.request_id,)).fetchone()
        stored = json.loads(row['payload'])
        require(stored.get('intent')==order.payload() and stored.get('pair_id')==order.request_id.rsplit(':',1)[0],
                'PAIR_CONFLICT','Unrelated simulator job cannot be used as evidence.')
        receipt, position = result['request'], result['position']
        status = receipt['status']
        if position and status == 'unknown':
            status = 'filled' if Decimal(position['volume']) == Decimal(order.volume) else 'partial'
        return dict(status=status, ticket=position['ticket'] if position else None,
                    closed=bool(position and position['status'] == 'closed'), receipt=receipt)

    def exit(self, order, ticket, request_id):
        require(request_id == order.request_id+':exit', 'PAIR_CONFLICT', 'Unexpected exit ID.')
        if self.bridge:
            row = self.store.db.execute('SELECT payload,result FROM broker_jobs WHERE id=?',
                                        (order.request_id,)).fetchone()
            require(row and json.loads(row['result']).get('ticket') == ticket and
                    json.loads(row['payload']).get('pair_id')==order.request_id.rsplit(':',1)[0],
                    'PAIR_CONFLICT','Ticket does not match the paired entry.')
            return self.executor.close(order.account_id, ticket, request_id)
        require(ticket=='SIM:'+order.request_id,'PAIR_CONFLICT','Unexpected simulator ticket.')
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
