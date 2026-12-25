"""Broker-only chain. Commit the pending pair with its reservation and settle once."""
import time
from decimal import Decimal
from math import isfinite

from ..contracts import identifier, require
from .chain_policy import equity_breach, pair_orders, news_blocked
from . import phase_policy as policy, latency
from .coordinator import Coordinator, FINAL
from .chain_ledger import ChainLedger
from .legacy_m1 import trading_session
from .legacy_signals import generate, validate_source


class Chain:
    def __init__(self, bridge, spec, *, account_modes=False, execution=None, owner_run=None, entry_authorized=None):
        fields = {'phase', 'config', 'prop', 'personal', 'strategy', 'armed_at',
                  'daily_pairs', 'news_utc', 'news_valid_until'}
        require(isinstance(spec, dict) and fields <= set(spec) <= fields | {'personal_brackets','exit_policy'}, 'CHAIN_INPUT', 'Invalid chain specification.')
        self.config = policy.normalize(spec['phase'], spec['config'])
        from .personal import validate_brackets
        self.brackets = spec.get('personal_brackets')
        if 'personal_brackets' in spec:
            validate_brackets(self.brackets, self.config['max_pairs'])
        require(spec.get('exit_policy','independent') in ('independent','synchronized'),
                'EXIT_POLICY','Choose independent or synchronized.')
        self.accounts = [identifier(spec[k]) for k in ('prop','personal')]
        require(self.accounts[0] != self.accounts[1] and spec['strategy'] in ('immediate','spike')
                and self.config['symbol'] == 'XAUUSD' and type(spec['daily_pairs']) is int
                and spec['daily_pairs'] > 0 and isinstance(spec['news_utc'], list)
                and all(type(t) in (float,int) and isfinite(t) and t > 0
                        for t in [spec['armed_at'], spec['news_valid_until'], *spec['news_utc']]),
                'CHAIN_INPUT', 'Invalid accounts, market, daily cap or UTC calendar.')
        from .display_leg import modes
        require(execution is None or (bridge is None and not account_modes),
                'CHAIN_ROUTE','Local execution cannot share the legacy broker or display route.')
        self.routing = getattr(execution,'routing',('local','local')) if execution is not None else (modes(bridge.config,self.accounts) if account_modes else None)
        self.personal_display = bool(self.routing and self.routing[1]=='display')
        self.paper = bool(self.routing and self.routing[0]=='paper')
        if self.routing:
            spec = dict(spec, routing=list(self.routing))
        self.spec = spec
        require(owner_run is None or ((bridge is not None or getattr(execution,'owner',None)==owner_run) and not account_modes
                and owner_run == self.config['run_id'] and callable(entry_authorized)),
                'PROFILE_BINDING_CHANGED', 'Broker ownership requires a pinned run.')
        self.owner_run, self.entry_authorized = owner_run, entry_authorized
        self.unit = Coordinator(execution.store if execution else bridge.store, bridge, execution=execution)
        self.binding = [self.unit.identity(a) for a in self.accounts]
        self.ledger = ChainLedger(self.unit.store, spec, self.config, self.accounts, self.binding)

    def state(self):
        return self.ledger.state()

    def probes(self, lanes):
        values = self.unit.parallel(lanes, 'read', [(a,'probe') for a in (self.accounts[:1] if self.personal_display else self.accounts)])
        return self.verify_probes(values)

    def verify_probes(self, values):
        for item, identity in zip(values, self.binding):
            require(item.get('connected') is True and str(item.get('login')) == str(identity['login'])
                    and item.get('server') == identity['server'] and item.get('currency') == self.config['currency'],
                    'CHAIN_IDENTITY', 'Fresh account identity and currency required.')
        return values

    def news(self, now, lead):
        return news_blocked(self.spec, now, lead)

    def step(self, lanes, execute=False, *, allow_entry=True):
        now = time.time()
        session = trading_session(now)
        state = self.state()
        if state['pending']:
            key = state['pending']
            if not execute:
                return self.unit.status(key)
            pair = self.unit.reconcile(key, lanes=lanes, close=self.news(now,600))
            if pair['status'] not in FINAL:
                if pair['status'] in ('paired','prop_open','paper_open','personal_open'):
                    probes = self.probes(lanes)
                    equity = (Decimal(state['prop_balance']) + Decimal(str(pair['observed'][0]['floating']))
                              if self.paper else probes[0]['equity'])
                    if equity_breach(self.config, state, equity):
                        return self.unit.reconcile(key, close=True, lanes=lanes)
                return pair
            if self.owner_run and any(o.get('status') in ('rejected','partial') or o.get('partial_pending')
                                      for o in pair.get('observed',())):
                return dict(status='review',reason='PAIR_RESOLUTION_REQUIRED',pending=key)
            if pair['status'] == 'rejected':
                return {'status':'review','reason':'BOTH_REJECTED','pending':key}
            result = self.ledger.settle(pair, self.probes(lanes))
            if self.personal_display:
                result = dict(result,personal_notice=pair['observed'][1])
            return result
        if self.owner_run is not None and not self.entry_authorized():
            return dict(status='hold',reason='ENTRY_NOT_AUTHORIZED')
        if not allow_entry:
            return dict(status='paused',reason='ENTRY_PAUSED')
        if execute:
            from .emergency import status
            if status(self.unit.store)['halted']:
                return dict(status='hold',reason='ENTRY_HALTED')
            from ..bridge.time_manager import TimeManager
            if self.unit.execution:
                self.unit.execution.entry_guard()
            else:
                TimeManager(self.unit.bridge).require_clock()
        if state['status'] not in ('active','day_limit'):
            return state
        if state['day'] == session['day'] and state['status']=='day_limit':
            return state
        if not session['active'] or self.news(now,3600) or now <= state['armed_at']:
            return {'status':'hold','reason':'SESSION_CALENDAR_OR_ARM'}
        if state['day'] != session['day']:
            require(state['day'] < session['day'] and state.get('last_pair')
                    and not (self.config['phase']==1 and self.config['profile']=='legacy-selected'),
                    'CHAIN_DAY', 'Check run start day or legacy single-session restriction.')
            state.update(day=session['day'], losses=0, day_pnl='0.00', daily_count=0, status='active')
        if state['daily_count'] >= self.spec['daily_pairs'] or state['status']=='day_limit':
            return {'status':'day_limit'}
        reading = time.monotonic_ns()
        candles = lanes[0].call('read',self.accounts[0],'bars_m1',{'symbol':'XAUUSD','count':31})
        # Same-account operations remain serialized. The other lane need not wait for M1.
        personal = None if self.personal_display else lanes[1].call('read',self.accounts[1],'probe')
        try:
            bars = candles.result()
        except BaseException:
            if personal is not None:
                personal.cancel()
            raise
        metrics = {'bars_roundtrip':latency.ms(reading)}
        require(bars.get('state') == 'bars_m1', 'BARS_UNAVAILABLE', 'Verified M1 bars required.')
        for field in ('rates_ms','candle_validation_ms'):
            duration = bars.get(field)
            if type(duration) in (float,int) and 0<=duration<1e12:
                metrics[field[:-3]] = duration
        jobs = [lanes[0].call('read',self.accounts[0],'probe')]
        if personal is not None:
            jobs.append(personal)
        probes = self.verify_probes(self.unit.collect(jobs))
        metrics['market_and_probes'] = latency.ms(reading)
        if self.paper:
            probes[0] = dict(probes[0], balance=state['prop_balance'], equity=state['prop_balance'])
        for role, probe in zip(('prop','personal'),probes):
            require(Decimal(state[role+'_balance']) == Decimal(str(probe['balance'])),
                    'CHAIN_BALANCE','Unexpected change in balance.')
        snapshot = self.ledger.snapshot(state, probes)
        quote = policy.quote(self.config, {k:str(v) if isinstance(v,Decimal) else v for k,v in snapshot.items()})
        if not quote['entry_allowed']:
            return quote
        prop, personal = quote['prop'], quote['personal']
        template = dict(account_id=self.accounts[0], symbol='XAUUSD', volume=prop['volume'],
                        sl=prop['sl_cash'], tp=prop['tp_cash'], unit='cash')
        detecting = time.monotonic_ns()
        signal = generate(dict(schema_version='1.0',strategy=self.spec['strategy'],scope=self.config['run_id'],
                               symbol='XAUUSD',armed_at=state['armed_at'],bars=bars['bars'],order=template))
        metrics['signal'] = latency.ms(detecting)
        if signal['status'] != 'signal':
            return dict(signal,latency_ms=metrics)
        request = signal['request']
        metrics['confirmation_age'] = (time.time()-request['source']['confirmed_at'])*1000
        key = request['signal_id']
        bracket = self.brackets[state['count']] if self.brackets else None
        orders = pair_orders(request, personal, self.accounts[1], bracket)
        # Keep runs created before the controller on their recorded legacy contract.
        exit_policy = state.get('exit_policy','synchronized')

        def reserve(pair):
            stamp = time.time()
            validate_source(request, now=stamp)
            require(not self.news(stamp,3600), 'CHAIN_NEWS', 'Calendar blocks entry.')
            pair['latency_ms'] = metrics
            self.ledger.reserve(pair, state, request)
        result = self.unit.run(key, orders, dry_run=not execute, lanes=lanes, on_reserve=reserve,
                               routing=self.routing, exit_policy=exit_policy,
                               owner_run=self.owner_run, entry_authorized=self.entry_authorized)
        if result.get('dry_run'):
            result['latency_ms'] = {**metrics, **result.get('latency_ms',{})}
        return result
