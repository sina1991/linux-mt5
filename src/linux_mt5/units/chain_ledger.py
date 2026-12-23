"""Durable chain accounting. No terminal connection or order submission."""
import hashlib
import time
from decimal import Decimal
from ..contracts import require
from . import phase_policy as policy
from .data import encode


class ChainLedger:
    def __init__(self, store, spec, config, accounts, binding):
        self.store, self.spec, self.config = store, spec, config
        self.accounts, self.binding = accounts, binding
        self.key = 'chain:' + config['run_id']
        self.fingerprint = hashlib.sha256(encode([self.binding, {k:v for k,v in spec.items()
            if k not in ('news_utc','news_valid_until')}]).encode()).hexdigest()

    def state(self):
        saved = self.store.state(self.key)
        if saved:
            require(saved['fingerprint'] == self.fingerprint, 'CHAIN_CHANGED', 'Run settings or accounts changed.')
            return saved
        return dict(fingerprint=self.fingerprint, run_id=self.config['run_id'], phase=self.config['phase'],
                    accounts=self.accounts, target_balance=self.config['target_balance'],
                    currency=self.config['currency'], max_pairs=self.config['max_pairs'], day=self.config['day'], phase_pnl='0.00',
                    day_pnl='0.00', personal_balance=self.config['personal_base'],
                    prop_balance=self.config['base_balance'], count=0, losses=0, daily_count=0,
                    status='active', pending=None, armed_at=self.spec['armed_at'])

    def settle(self, pair, probes):
        with self.store.transaction():
            state = self.state()
            if state['pending'] != pair['request_id']:
                require(state.get('last_pair') == pair['request_id'], 'CHAIN_CONFLICT', 'Unexpected pair.')
                return state
            require(len(probes) == 2 and pair.get('chain',{}).get('run_id')==state['run_id']
                    and pair['chain']['phase']==state['phase'] and pair['chain']['number']==state['count']+1,
                    'CHAIN_CONFLICT', 'Pair does not match pending phase sequence.')
            require(pair['status'] == 'completed' and pair['payload']['binding'] == self.binding
                    and len(pair['observed']) == 2, 'CHAIN_REVIEW', 'Incomplete execution.')
            for role, observation, probe in zip(('prop','personal'), pair['observed'], probes):
                require(observation.get('closed') and observation['status'] == 'filled'
                        and type(observation.get('net')) in (int,float), 'CHAIN_REVIEW', 'Both closed nets required.')
                net = policy.number(str(observation['net']), 'net')
                balance = Decimal(state[role+'_balance']) + net
                require(net == policy.cash(net) and balance == Decimal(str(probe['balance'])),
                        'CHAIN_BALANCE', 'History net and fresh account balance disagree.')
                state[role+'_balance'] = str(policy.cash(balance))
                if role == 'prop':
                    for key in ('phase_pnl','day_pnl'):
                        state[key] = str(policy.cash(Decimal(state[key])+net))
                    state['losses'] += int(net < 0)
            state['count'] += 1
            state['daily_count'] += 1
            state.update(last_pair=state['pending'], pending=None, armed_at=time.time())
            state['status'], state['reason'] = policy.assess(self.config, self.snapshot(state, probes))
            pair['settlement'] = dict(at=time.time(), prop_balance=state['prop_balance'],
                                      personal_balance=state['personal_balance'], phase_pnl=state['phase_pnl'],
                                      remaining_target=str(max(Decimal('0.00'),Decimal(state['target_balance'])-Decimal(state['prop_balance']))),
                                      phase_status=state['status'])
            self.store.set_state('pair:'+pair['request_id'],pair)
            self.store.set_state(self.key, state)
            self.store.event('chain.settled', {'run':self.key, 'state':state})
            return state

    def snapshot(self, state, probes):
        fields = ('phase_pnl','prop_balance','personal_balance','day_pnl','count','losses')
        return policy.snapshot(self.config, dict({k:state[k] for k in fields},
                                                  prop_equity=str(probes[0]['equity'])))

    def reserve(self, pair, state, request):
        """Called inside the pair reservation transaction."""
        key = pair['request_id']
        current = self.state()
        require(not current['pending'] and current['count']==state['count'], 'CHAIN_CONFLICT', 'Run advanced.')
        state['pending'] = key
        pair['chain'] = dict(phase=self.config['phase'], run_id=self.config['run_id'],
                             number=state['count']+1, day=state['day'], day_number=state['daily_count']+1,
                             max_pairs=state['max_pairs'], currency=state['currency'],
                             target_balance=state['target_balance'], prop_before=state['prop_balance'],
                             personal_before=state['personal_balance'])
        pair['source'] = request['source']
        pair['expected_funds'] = {a: {'balance':state[role+'_balance'], 'currency':self.config['currency']}
                                  for role,a in zip(('prop','personal'),self.accounts)}
        self.store.set_state(self.key, state)
