"""Pair V2 lifecycle, parallel dispatch and compensation."""
from contextlib import contextmanager, nullcontext
import fcntl
import time

from ..contracts import OrderIntent, TradeError, identifier, require
from .accounts import Accounts
from .lane import Lane
from .display_leg import suggestion, verify
from . import paper
from .reservations import FINAL, check_reservation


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

    @staticmethod
    def journal(state):
        legs = state.get('observed', state.get('results', []))
        event = dict(status=state['status'], closing=bool(state.get('closing')),
                     legs=[dict(status='closed' if v.get('closed') else v.get('status'),
                                ticket=v.get('ticket'), net=v.get('net')) for v in legs])
        timeline = state.setdefault('timeline', [])
        if not timeline or timeline[-1]['event'] != event:
            timeline.append(dict(at=time.time(),event=event))

    def save(self, state):
        self.journal(state)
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

    def run(self, key, orders, *, dry_run=False, faults=('none', 'none'),
            lanes=None, on_reserve=None, routing=None):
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
        protected = [o.account_id for o in orders if self.bridge and
                     self.bridge.config['accounts'][o.account_id].get('dry_run',False)]
        if routing:
            require(self.bridge and on_reserve,'DISPLAY_MODE','Account routing requires a configured chain.')
            verify(self.bridge.config,(prop.account_id,personal.account_id),routing)
        dry_run = dry_run or (bool(protected) and not routing)
        route = list(routing or ('broker','broker'))
        payload = {'orders': [o.payload() for o in orders], 'binding': binding, 'faults': list(faults)}
        if routing:
            payload['routing'] = route
        with self.lock(key):
            old = self.store.state('pair:' + key)
            if old:
                require(old.get('protocol') == 2 and {k:v for k,v in old['payload'].items() if k!='paper_entry'} == payload,
                        'REQUEST_CONFLICT', 'Pair ID reused with another payload.')
                return dict(old, replayed=True)
            for order in orders:
                order.validate()
            with (self.lanes() if lanes is None else nullcontext(lanes)) as lanes:
                live = [i for i in range(2) if route[i]=='broker']
                def dispatch(preview):
                    values = self.parallel([lanes[i] for i in live], 'entry',
                        [(orders[i], key, preview, faults[i]) for i in live])
                    results = [None,None]
                    for i,value in zip(live,values):
                        results[i] = value
                    if route[0]=='paper':
                        results[0] = dict(status='paper',submitted=False,entry=payload['paper_entry'])
                    if route[1]=='display':
                        results[1] = suggestion(personal,results[0])
                    return results
                if route[0]=='paper':
                    initial = paper.mark(lanes[0],prop)
                    require(-float(prop.sl) < initial['pnl'] < float(prop.tp),'PAPER_QUOTE','Spread exceeds bracket.')
                    payload['paper_entry'] = initial['entry']
                checks = dispatch(True)
                require(all(checks[i].get('status')=='validated' for i in live),
                        'PAIR_PREFLIGHT','Every executing account must pass risk checks.')
                if dry_run:
                    return {'status': 'validated', 'submitted': False, 'dry_run':True,
                            'protected_accounts':protected, 'checks':checks}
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
                    if on_reserve:
                        on_reserve(state)
                    self.journal(state)
                    self.store.set_state('pair:' + key, state)
                started = time.monotonic_ns()
                state['results'] = dispatch(False)
                state['dispatch_ms'] = (time.monotonic_ns()-started)/1e6
                state['status'] = 'review'
                self.save(state)
                return self.inspect(state, orders, lanes)

    def inspect(self, state, orders, lanes):
        route = state['payload'].get('routing',['broker','broker'])
        display = route[1]=='display'
        def read_legs():
            live = [i for i in range(2) if route[i]=='broker']
            jobs = {i:lanes[i].call('observe',orders[i]) for i in live}
            legs = [None,None]
            if route[0]=='paper':
                legs[0] = paper.observe(lanes[0],orders[0],state,state.get('closing',False))
            for i,job in jobs.items():
                try:
                    legs[i] = job.result()
                except Exception:
                    legs[i] = {'status':'unknown'}
            if display:
                legs[1] = suggestion(orders[1],legs[0])
                if legs[1]['action']=='manual_entry_if_not_open' and (
                        state.get('closing') or orders[1].expires_at<=time.time()):
                    legs[1]['action']='monitor_only'
            state['observed'] = legs
            return legs[:1] if display else legs
        observed = read_legs()
        state['observed_at'] = time.time()
        statuses = [o['status'] for o in observed]
        # Close only a positively identified live leg if its peer is definitively
        # rejected/closed, or when an incomplete pair has a known partial fill.
        compensate = ('rejected' in statuses or 'partial' in statuses
                      or any(o.get('closed') for o in observed) or state.get('closing')
                      or (time.time() >= state['started_at'] + 30 and any(s == 'unknown' or s == 'review' for s in statuses)))
        if compensate:
            state['closing'] = True
            self.save(state)
            exits = [(lane, order, evidence) for lane, order, evidence in zip(lanes, orders, observed)
                     if evidence.get('ticket') and not evidence.get('closed')
                     and evidence['status'] in ('filled', 'partial')]
            if exits:
                state['exits'] = self.parallel([lane for lane, _, _ in exits], 'exit',
                    [(order, item['ticket'], order.request_id+':exit') for _, order, item in exits])
            observed = read_legs()
            state['observed_at'] = time.time()
        if all(o['status'] == 'rejected' for o in observed):
            state['status'] = 'rejected'
        elif all(o['status'] == 'rejected' or o.get('closed') for o in observed):
            state['status'] = 'completed'
        elif not state.get('closing') and all(o['status'] in ('filled','paper') and not o.get('closed') for o in observed):
            state['status'] = ('paper_open' if display else 'personal_open') if route[0]=='paper' else ('prop_open' if display else 'paired')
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
