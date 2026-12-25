"""Pair V2 lifecycle, parallel dispatch and compensation."""
from contextlib import contextmanager, nullcontext
import fcntl
import threading
import time

from ..contracts import OrderIntent, TradeError, identifier, require
from .accounts import Accounts
from .lane import Lane
from .display_leg import verify
from .personal import PersonalController
from .prop import PropController
from . import pair_supervisor, emergency, recovery, latency
from .reservations import FINAL, check_reservation


class Coordinator:
    """Explicit independent legs; one coordinator per durable pair ID."""
    def __init__(self, store, bridge=None, *, execution=None):
        require(execution is None or bridge is None, 'PAIR_ROUTE', 'Execution adapters are exclusive.')
        self.store, self.bridge, self.execution = store, bridge, execution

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
        event = dict(status=state['status'], decision=state.get('decision'), closing=bool(state.get('closing')),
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
        if self.execution:
            return self.execution.identity(account)
        if self.bridge:
            from ..bridge.executor import BrokerExecutor
            return BrokerExecutor(self.bridge).identity(account)
        entry = Accounts(self.store).get(account)
        return {k: entry[k] for k in ('login', 'server', 'terminal')}

    @contextmanager
    def lanes(self):
        if self.execution:
            with self.execution.lanes() as lanes:
                yield lanes
            return
        lanes = [Lane(self.store, self.bridge), Lane(self.store, self.bridge)]
        gate = threading.RLock()
        for lane in lanes:
            lane.writer_gate = gate
        try:
            yield lanes
        finally:
            for lane in lanes:
                lane.close()

    @staticmethod
    def parallel(lanes, operation, arguments):
        futures = [lane.call(operation, *args) for lane, args in zip(lanes, arguments)]
        return Coordinator.collect(futures)

    @staticmethod
    def collect(futures):
        results = []
        for future in futures:
            try:
                results.append(future.result())
            except Exception:
                results.append({'status': 'unknown', 'retry_allowed': False})
        return results

    def run(self, key, orders, *, dry_run=False, faults=('none', 'none'),
            lanes=None, on_reserve=None, routing=None, exit_policy=None,
            owner_run=None, entry_authorized=None):
        identifier(key)
        mixed = getattr(self.execution,'routing',None)
        require(owner_run is None or (on_reserve is not None and callable(entry_authorized)
                and ((self.bridge is not None and routing is None) or
                     (mixed and owner_run==self.execution.owner and routing==mixed))),
                'PROFILE_BINDING_CHANGED','Pinned broker chain required.')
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
        if self.execution:
            require(tuple(routing or ())==(mixed or ('local','local'))
                    and (not mixed or (owner_run and [o.account_id for o in orders]==self.execution.aliases))
                    and on_reserve and faults==('none','none'),
                    'PAIR_ROUTE','Local account route requires its pinned chain.')
        elif routing:
            require(self.bridge and on_reserve,'DISPLAY_MODE','Account routing requires a configured chain.')
            verify(self.bridge.config,(prop.account_id,personal.account_id),routing)
        dry_run = dry_run or (bool(protected) and not routing)
        route = list(routing or ('broker','broker'))
        payload = {'orders': [o.payload() for o in orders], 'binding': binding, 'faults': list(faults)}
        if routing:
            payload['routing'] = route
        require(exit_policy is None or exit_policy in ('independent','synchronized'),
                'EXIT_POLICY','Choose independent or synchronized.')
        with self.lock(key):
            old = self.store.state('pair:' + key)
            if old:
                if 'exit_policy' in old.get('payload',{}):
                    payload['exit_policy'] = exit_policy or old['payload']['exit_policy']
                else:
                    require(exit_policy in (None,'synchronized'),'REQUEST_CONFLICT','Legacy exit policy.')
                require(old.get('protocol') == 2 and {k:v for k,v in old['payload'].items() if k!='paper_entry'} == payload,
                        'REQUEST_CONFLICT', 'Pair ID reused with another payload.')
                return dict(old, replayed=True)
            payload['exit_policy'] = exit_policy or 'independent'
            for order in orders:
                order.validate()
            with (self.lanes() if lanes is None else nullcontext(lanes)) as lanes:
                live = [i for i in range(2) if route[i] in ('broker','local')]
                controllers = (PropController(lanes[0],prop,key,route[0]),
                               PersonalController(lanes[1],personal,key,route[1]))
                def dispatch(preview):
                    jobs = [controllers[i].entry(preview, faults[i], owner_run=owner_run if preview and route[i]=='broker' else None)
                            for i in live]
                    values = self.collect(jobs)
                    results = [None,None]
                    for i,value in zip(live,values):
                        results[i] = value
                    if route[0]=='paper':
                        results[0] = dict(status='paper',submitted=False,entry=payload['paper_entry'])
                    if route[1]=='display':
                        results[1] = pair_supervisor.notice(personal,results[0],time.time())
                    return results
                if route[0]=='paper':
                    payload['paper_entry'] = controllers[0].paper_entry()
                checking = time.monotonic_ns()
                checks = dispatch(True)
                preflight = latency.ms(checking)
                require(all(checks[i].get('status')=='validated' for i in live),
                        'PAIR_PREFLIGHT','Every executing account must pass risk checks.')
                if dry_run:
                    return {'status': 'validated', 'submitted': False, 'dry_run':True,
                            'protected_accounts':protected, 'checks':checks, 'exit_policy':payload['exit_policy'],
                            'latency_ms':dict(preflight=preflight,**latency.summarize(lanes,live,checking))}
                # Reject known unsafe time on either executing leg before the pair
                # reservation. Per-lane and final worker gates still close races.
                if self.execution:
                    self.execution.entry_guard()
                elif self.bridge:
                    from ..bridge.time_manager import TimeManager
                    manager = TimeManager(self.bridge)
                    for i in live:
                        manager.entry_guard(orders[i].account_id,orders[i].symbol)
                state = dict(protocol=2, request_id=key, prop=prop.account_id, personal=personal.account_id,
                             payload=payload, status='opening', started_at=time.time())
                reserving = time.monotonic_ns()
                with self.store.transaction():
                    emergency.allow_entry(self.store)
                    require(entry_authorized is None or entry_authorized(),
                            'ENTRY_NOT_AUTHORIZED', 'Profile entry authorization withdrawn.')
                    recovery.start(state)
                    require(self.store.state('pair:' + key) is None, 'PAIR_EXISTS', 'Pair already exists.')
                    for order in orders:
                        check_reservation(self.store, order.account_id, key, owner_run=owner_run)
                        if self.execution:
                            self.execution.idle(order.account_id)
                        elif self.bridge:
                            require(not self.store.db.execute("SELECT 1 FROM broker_jobs WHERE account=? AND state IN ('unknown','review','filled')", (order.account_id,)).fetchone(),
                                    'ACCOUNT_BUSY', 'Account has managed or unresolved exposure.')
                        else:
                            Accounts(self.store).idle(order.account_id)
                    if on_reserve:
                        on_reserve(state)
                    require(owner_run is None or state.get('chain',{}).get('run_id')==owner_run,
                            'PROFILE_BINDING_CHANGED','Reserved pair must belong to pinned run.')
                    self.journal(state)
                    self.store.set_state('pair:' + key, state)
                require(entry_authorized is None or entry_authorized(),
                        'ENTRY_NOT_AUTHORIZED', 'Reserved pair requires reconciliation; never replay.')
                started = time.monotonic_ns()
                state['results'] = dispatch(False)
                state['dispatch_ms'] = (time.monotonic_ns()-started)/1e6
                timings = state.setdefault('latency_ms',{})
                timings.update(preflight=preflight,reservation=(started-reserving)/1e6)
                timings.update(latency.summarize(lanes,live,started))
                state['status'] = 'review'
                self.save(state)
                return self.inspect(state, orders, lanes)

    def inspect(self, state, orders, lanes):
        route = state['payload'].get('routing',['broker','broker'])
        display = route[1]=='display'
        key = state['request_id']
        controllers = (PropController(lanes[0],orders[0],key,route[0]),
                       PersonalController(lanes[1],orders[1],key,route[1]))
        policy = state['payload'].get('exit_policy','synchronized')

        def read_legs():
            jobs = {i:controllers[i].observe() for i in range(2) if route[i] in ('broker','local')}
            legs = [None,None]
            if route[0]=='paper':
                legs[0] = controllers[0].paper_status(state['payload']['paper_entry'],
                    state.get('observed',[{}])[0],state.get('closing',False))
            for i,result in zip(jobs,self.collect(jobs.values())):
                legs[i] = result
            if display:
                legs[1] = pair_supervisor.notice(orders[1],legs[0],time.time(),state.get('closing',False))
            state['observed'] = legs
            state['observed_at'] = time.time()
            return legs

        inspect_start = time.monotonic_ns()
        began = recovery.elapsed(state)
        observed = read_legs()
        age = recovery.record(state, began, [o['status'] for o in observed])
        timings = state.setdefault('latency_ms',{})
        timings.setdefault('initial_observation',latency.ms(inspect_start))
        stop = emergency.status(self.store)
        if stop['drain']:
            state['emergency'] = stop
        decision = pair_supervisor.decide(observed,route,policy,age,
            closing=state.get('closing',False),drain=stop['drain'])
        if decision.closing:
            state.update(closing=True, status='review', decision=decision.reason)
            state.setdefault('close_reason',decision.reason)
            self.save(state)
            exiting = time.monotonic_ns()
            exits = [controllers[i].exit(observed[i]) for i in decision.exits]
            if exits:
                state['exits'] = self.collect(exits)
                timings.setdefault('inspect_to_exit',(exiting-inspect_start)/1e6)
                timings.setdefault('exit_dispatch',latency.ms(exiting))
                for name,value in latency.summarize(lanes,decision.exits,exiting,'exit_').items():
                    timings.setdefault(name,value)
            if exits or route[0]=='paper' or display:
                observed = read_legs()
                decision = pair_supervisor.decide(observed,route,policy,age,closing=True)
        state.update(status=decision.status,decision=decision.reason)
        self.save(state)
        return state

    def reconcile(self, key, *, close=False, lanes=None):
        with self.lock(key):
            state = self.status(key)
            if state['status'] in FINAL:
                return state
            route=state['payload'].get('routing',[])
            if 'local' in route and 'broker' in route:
                require(tuple(route)==getattr(self.execution,'routing',None)
                        and state['chain']['run_id']==self.execution.owner,
                        'PROFILE_BINDING_CHANGED','Mixed pair requires the original runtime.')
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

    def drain(self, stop):
        """One pass over V2 only. The persistent drain also covers busy pairs on later checks."""
        results = {}
        with self.lanes() as lanes:
            for state in list(self.store.active_pairs()):
                if state.get('protocol') != 2 or state['status'] in FINAL:
                    continue
                key = state['request_id']
                try:
                    results[key] = self.reconcile(key, lanes=lanes)['status']
                except TradeError as exc:
                    results[key] = exc.code
        return dict(stop, pairs=results, status='review' if any(s not in FINAL for s in results.values())
                    else 'v2_drained')
