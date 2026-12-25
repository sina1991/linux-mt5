"""Public broker execution over the migrated bridge, with policy and durable decisions."""
import hashlib
from decimal import Decimal
import json
from .evidence import transport_receipt, recover_entry, rejected
from ..contracts import TradeError, identifier, positive, require
from ..units.data import encode
from ..units import latency
from ..units.risk import BrokerRisk, guard_limits


class BrokerExecutor:
    def __init__(self, bridge):
        self.bridge, self.store = bridge, bridge.store
        self.store.db.execute('''CREATE TABLE IF NOT EXISTS broker_jobs(
            id TEXT PRIMARY KEY, account TEXT NOT NULL, payload TEXT NOT NULL,
            result TEXT NOT NULL, state TEXT NOT NULL, execution TEXT NOT NULL)''')

        self.store.db.execute('CREATE INDEX IF NOT EXISTS broker_account_state ON broker_jobs(account,state)')

    def identity(self, account):
        config = self.bridge.config['accounts'].get(account)
        require(config is not None, 'ACCOUNT_NOT_FOUND', 'Unknown configured account.')
        require(config.get('terminal') is not None, 'TERMINAL_NOT_ASSIGNED', 'Assign a Terminal first.')
        return {key: config[key] for key in ('login', 'server', 'terminal')}

    def previous(self, request_id, canonical):
        row = self.store.db.execute('SELECT * FROM broker_jobs WHERE id=?', (request_id,)).fetchone()
        if row:
            require(row['payload'] == canonical, 'REQUEST_CONFLICT', 'Request ID reused with another intent or identity.')
            return json.loads(row['result']) | {'replayed': True}

    def reserve(self, request_id, account, canonical, *, pair_id=None, entry=False):
        with self.store.transaction():
            if entry:
                from ..units.emergency import allow_entry
                allow_entry(self.store)
                from ..units.reservations import check_reservation
                check_reservation(self.store, account, pair_id)
            require(not self.store.db.execute("SELECT 1 FROM broker_jobs WHERE account=? AND state IN ('unknown','review')", (account,)).fetchone(),
                    'ACCOUNT_UNRESOLVED', 'Resolve the previous uncertain operation before submitting another request.')
            self.store.db.execute('INSERT INTO broker_jobs VALUES(?,?,?,?,?,?)',
                (request_id, account, canonical, encode({'status': 'unknown', 'retry_allowed': False}), 'unknown', '{}'))

    def save(self, request_id, result, execution):
        raw = result.get('state', result.get('status', 'unknown'))
        status = {'filled': 'filled', 'closed': 'closed'}.get(raw, 'review')
        if rejected(result) and not execution.get('emergency_close'):
            status = 'rejected'
        if raw == 'guard_skipped' and execution.get('guard_limits') and result.get('submitted') is False:
            status = 'skipped'
        if raw == 'time_blocked' and result.get('submitted') is False:
            status = 'rejected'
        if raw == 'daily_blocked' and execution.get('daily_gate') and result.get('submitted') is False:
            status = 'rejected'
        response = dict(result, status=status, request_id=request_id, retry_allowed=False)
        with self.store.transaction():
            self.store.db.execute('UPDATE broker_jobs SET result=?,state=?,execution=? WHERE id=?',
                                  (encode(response), status, encode(execution), request_id))
        return response

    def entry(self, intent, *, dry_run=False, pair_id=None, owner_run=None):
        require(owner_run is None or dry_run, 'PROFILE_BINDING_CHANGED', 'Ownership hint is preview-only.')
        identity = self.identity(intent.account_id)
        protected = self.bridge.config['accounts'][intent.account_id].get('dry_run',False)
        require(not (protected and pair_id and not dry_run), 'ACCOUNT_DRY_RUN', 'Pair requires preview.')
        dry_run = dry_run or protected
        payload = intent.payload()
        payload.pop('expires_at')  # Retries return original outcome even after expiry.
        canonical = encode({'action': 'entry', 'intent': payload, 'identity': identity} | ({'pair_id': pair_id} if pair_id else {}))
        with self.bridge.terminal_lock('executor:' + identity['terminal']):
            previous = self.previous(intent.request_id, canonical)
            if previous:
                if protected:
                    return {'status':'existing_receipt','submitted':False,'replayed':True,
                            'dry_run':True,'previous':previous}
                return previous
            intent.validate()
            from .lifecycle import terminal_control
            from ..units.reservations import check_reservation
            check_reservation(self.store, intent.account_id, pair_id, owner_run=owner_run)
            require(terminal_control(self.store, self.bridge.settings, self.bridge.config['accounts'][intent.account_id]).get('phase')
                    not in ('stopped', 'stopping', 'stop_pending', 'starting', 'unknown'),
                    'TERMINAL_STOPPED', 'Terminal lifecycle requires explicit operator action.')
            require(len(intent.request_id) <= 100, 'INVALID_ID', 'Broker request IDs must be <=100 characters.')
            policy = self.bridge.config.get('risk_percent')
            positive(policy, 'risk_percent')
            if not dry_run:
                from .time_manager import TimeManager
                TimeManager(self.bridge).entry_guard(intent.account_id,intent.symbol)
                self.reserve(intent.request_id, intent.account_id, canonical, pair_id=pair_id, entry=True)
            try:
                risk_start = latency.monotonic_ns()
                account = self.bridge.request(intent.account_id, 'probe')
                if pair_id and not dry_run:
                    pair = self.store.state('pair:' + pair_id)
                    require(pair and pair['status']=='opening' and intent.payload() in pair['payload']['orders'],
                            'PAIR_CONFLICT', 'Pair reservation no longer matches entry.')
                    if 'expected_funds' in pair:
                        expected = pair['expected_funds'][intent.account_id]
                        require(account.get('currency') == expected['currency'] and
                                Decimal(str(account['balance'])) == Decimal(expected['balance']),
                                'CHAIN_BALANCE', 'Account changed during preflight.')
                budget = BrokerRisk().budget(account, policy)
                role = 'personal' if pair_id and intent.request_id==pair_id+':personal' else 'prop'
                execution = dict(symbol=intent.symbol, side=intent.side.upper(), role=role, volume=float(intent.volume),
                                 deviation=30, id='lm' + hashlib.sha256(intent.request_id.encode()).hexdigest()[:20],
                                 deadline=intent.expires_at, balance=account['balance'], sl=float(budget),
                                 risk_percent=float(policy), measure_margin=True,
                                 bracket={'side': intent.side.upper(), 'unit': intent.unit,
                                          'stop': float(intent.sl), 'take': float(intent.tp)})
                offset = self.bridge.config['accounts'][intent.account_id].get('tick_offset_minutes')
                if offset is not None:
                    require(type(offset) is int and -840 <= offset <= 840, 'TICK_OFFSET_INVALID', 'Invalid broker time offset.')
                    execution['tick_offset_minutes'] = offset
                check = self.bridge.request(intent.account_id, 'check', execution)
                approval = BrokerRisk().approve(check, budget)
                from .daily import DailyGate
                daily = DailyGate(self.bridge).check(intent.account_id, persist=not dry_run)
                require(daily['approved'], 'DAILY_LIMIT', 'Daily policy blocks new entries.')
                if daily.get('enabled'):
                    if 'max_loss_percent' in daily['policy']:
                        from .daily_math import daily_number
                        remaining = daily_number(daily['reference_balance']) * daily_number(daily['policy']['max_loss_percent']) / 100 - daily_number(daily['drawdown'])
                        require(daily_number(approval['estimated_loss']) <= remaining, 'DAILY_RISK_BUDGET', 'Estimated SL exceeds the remaining daily loss budget.')
                    execution['daily_gate'] = {key: daily[key] for key in ('policy', 'window', 'reference_balance')}
                    approval['daily'] = daily
                latency.risk(risk_start)
                if dry_run:
                    return {'status': 'validated', 'submitted': False, 'risk': approval, 'broker_check': check,
                            'dry_run': True, 'account_dry_run':protected, 'intent':intent.payload()}
            except Exception:
                if not dry_run:
                    with self.store.transaction():
                        self.store.db.execute('UPDATE broker_jobs SET result=?,state=? WHERE id=?',
                            (encode({'status': 'rejected', 'reason': 'preflight_failed', 'submitted': False}), 'rejected', intent.request_id))
                raise
            # Persist the exact execution payload before any external order operation.
            with self.store.transaction():
                self.store.db.execute('UPDATE broker_jobs SET execution=? WHERE id=?', (encode(execution), intent.request_id))
            try:
                result = self.bridge.request(intent.account_id, 'open', execution, request_id='entry:' + intent.request_id)
            except TradeError as exc:
                if exc.code not in ('ENTRY_HALTED','CLOCK_EVIDENCE_MISSING','CLOCK_DISCONTINUITY','CLOCK_EVIDENCE_STALE',
                                    'CLOCK_UNCERTAINTY','CLOCK_ERROR','CLOCK_UNVERIFIED','OFFSET_UNVERIFIED',
                                    'OFFSET_VALIDATION_DISABLED','HISTORY_TIME_UNVERIFIED'):
                    raise
                with self.store.transaction():
                    self.store.db.execute('UPDATE broker_jobs SET result=?,state=? WHERE id=?',
                        (encode(dict(status='rejected',reason=exc.code,submitted=False)), 'rejected', intent.request_id))
                raise
            response = self.save(intent.request_id, result, execution)
            if response['status'] == 'rejected' and result.get('daily_report'):
                DailyGate(self.bridge).evaluate(intent.account_id, execution['daily_gate']['policy'], result['daily_report'], persist=True)
            return response

    def close(self, account, ticket, request_id, *, guard=None):
        identifier(request_id)
        require(len(request_id) <= 100, 'INVALID_ID', 'Broker request IDs must be <=100 characters.')
        identity = self.identity(account)
        require(not self.bridge.config['accounts'][account].get('dry_run',False),
                'ACCOUNT_DRY_RUN','Account dry-run prevents automated exits.')
        payload = {'action': 'close', 'account': account, 'ticket': str(ticket), 'identity': identity}
        if guard is not None:
            payload['guard'] = guard_limits(guard.get('loss_limit'), guard.get('profit_limit'))
        canonical = encode(payload)
        with self.bridge.terminal_lock('executor:' + identity['terminal']):
            previous = self.previous(request_id, canonical)
            if previous:
                return previous
            matches = []
            for row in self.store.db.execute("SELECT * FROM broker_jobs WHERE account=? AND state='filled'", (account,)):
                result = json.loads(row['result'])
                if str(result.get('ticket')) == str(ticket):
                    require(json.loads(row['payload'])['identity'] == identity, 'IDENTITY_CHANGED', 'Account assignment changed since entry.')
                    matches.append((row, result))
            require(len(matches) == 1, 'POSITION_NOT_MANAGED', 'Ticket must match a confirmed entry receipt for this account.')
            row, receipt = matches[0]
            self.reserve(request_id, account, canonical)
            execution = json.loads(row['execution'])
            execution.update({k: receipt[k] for k in ('position', 'order_id', 'stop_price', 'target_price')})
            execution['emergency_close'] = True
            if guard is not None:
                execution['guard_limits'] = payload['guard']
            with self.store.transaction():
                self.store.db.execute('UPDATE broker_jobs SET execution=? WHERE id=?', (encode(execution), request_id))
            result = self.bridge.request(account, 'close', execution, request_id='close:' + request_id)
            response = self.save(request_id, result, execution)
            if response['status'] == 'closed':
                self.retire(row['id'])
            return response

    def retire(self, request_id):
        # Preserve the original entry receipt for idempotent replay, retire only its index.
        with self.store.transaction():
            self.store.db.execute("UPDATE broker_jobs SET state='closed' WHERE id=? AND state='filled'", (request_id,))

    def managed(self, account, *, retire_closed=True):
        if not self.store.db.execute("SELECT 1 FROM broker_jobs WHERE account=? AND state='filled'",
                                     (account,)).fetchone():
            return []
        rows = self.store.db.execute("SELECT * FROM broker_jobs WHERE account=? AND state IN ('filled','closed')",
                                     (account,)).fetchall()
        # Older versions kept entry indexes filled after a confirmed close. Match the
        # close's persisted broker identity, position and opening order, never ticket alone.
        closed = set()
        for row in rows:
            payload = json.loads(row['payload'])
            if row['state'] == 'closed' and payload.get('action') == 'close':
                execution = json.loads(row['execution'])
                closed.add(encode([payload['identity'], execution.get('position'), execution.get('order_id')]))
        managed = []
        for row in rows:
            payload = json.loads(row['payload'])
            if row['state'] != 'filled' or payload.get('action') != 'entry':
                continue
            receipt = json.loads(row['result'])
            key = encode([payload['identity'], receipt.get('position'), receipt.get('order_id')])
            if key in closed:
                if retire_closed:
                    self.retire(row['id'])
            else:
                managed.append(row)
        return managed

    def reconcile(self, request_id, *, paired_order=None):
        if paired_order is None:
            row = self.store.db.execute('SELECT account FROM broker_jobs WHERE id=?',(request_id,)).fetchone()
            require(row is not None, 'REQUEST_NOT_FOUND', 'Unknown broker request.')
            account = row['account']
        else:
            account = paired_order.account_id
        with self.bridge.terminal_lock('executor:' + self.identity(account)['terminal']):
            return self._reconcile(request_id, paired_order)

    def _reconcile(self, request_id, paired_order=None):
        row = self.store.db.execute('SELECT * FROM broker_jobs WHERE id=?', (request_id,)).fetchone()
        require(row is not None, 'REQUEST_NOT_FOUND', 'Unknown broker request.')
        original = json.loads(row['payload'])
        if paired_order is not None:
            intent = paired_order.payload()
            intent.pop('expires_at')
            require(row['account'] == paired_order.account_id and request_id == paired_order.request_id
                    and original.get('action') == 'entry' and original.get('intent') == intent
                    and original.get('pair_id') == request_id.rsplit(':',1)[0],
                    'PAIR_CONFLICT','Unrelated broker job cannot be used as evidence.')
        require(original['identity'] == self.identity(row['account']), 'IDENTITY_CHANGED', 'Account assignment changed since request.')
        result = json.loads(row['result'])
        execution = json.loads(row['execution'])
        # If the process died after the transport committed a confirmed receipt, recover
        # that exact receipt. No new order is sent and no absence-of-position inference is used.
        uncertain = result.get('status') in ('unknown','review')
        confirmed = transport_receipt(self.store,row,original,execution) if uncertain else None
        if confirmed:
            daily_rejection = confirmed.get('state') == 'daily_blocked' and confirmed.get('submitted') is False and execution.get('daily_gate')
            opening = original['action']=='entry'
            time_rejection = confirmed.get('state')=='time_blocked' and confirmed.get('submitted') is False
            if confirmed.get('state') == ('filled' if opening else 'closed') or (opening and (daily_rejection or time_rejection or rejected(confirmed))):
                result = self.save(request_id, confirmed, execution)
                if daily_rejection and confirmed.get('daily_report'):
                    from .daily import DailyGate
                    DailyGate(self.bridge).evaluate(row['account'], execution['daily_gate']['policy'], confirmed['daily_report'], persist=True)
            elif opening:
                recovered = recover_entry(self.bridge, row['account'], execution, confirmed)
                if recovered:
                    receipt, execution = recovered
                    result = self.save(request_id, receipt, execution)
        evidence = {}
        if result.get('status') in ('review','unknown'):
            if original['action']=='close' and execution.get('position') and execution.get('order_id'):
                evidence = self.bridge.request(row['account'],'status',execution)
                if evidence.get('state')=='closed':
                    result = self.save(request_id,dict(evidence,resolution='history_closed'),execution)
            else:
                evidence = self.bridge.request(row['account'], 'positions')
        if execution and result.get('status') == 'filled':
            execution.update({k: result[k] for k in ('position', 'order_id', 'stop_price', 'target_price')})
            evidence = self.bridge.request(row['account'], 'status', execution)
            if evidence.get('state') == 'closed' and row['state'] != 'closed':
                self.retire(request_id)
        return {'receipt': result, 'evidence': evidence, 'resend': False, 'status': result.get('status')}
