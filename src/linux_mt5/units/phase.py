"""Persisted phase lifecycle with opt-in operator-observed closed-ledger policies."""
import json
import hashlib
import time
from decimal import Decimal
from ..contracts import require, identifier
from . import phase_policy as policy
from .data import encode


class Phase:
    def __init__(self, store):
        self.store = store

    def status(self, phase):
        require(phase in (1, 2, 3), "INVALID_PHASE", "Phase must be 1, 2 or 3.")
        return self.store.state(f"phase:{phase}", {"phase": phase, "status": "setup", "target_percent": {1: 8, 2: 5, 3: 6}[phase]})

    def change(self, phase, action):
        with self.store.transaction():
            state = self.status(phase)
            expected, target = {"start": ("setup", "active"), "stop": ("active", "stopped"),
                                "resume": ("stopped", "active")}[action]
            require(state["status"] == expected, "PHASE_TRANSITION", "Invalid phase transition.")
            if target == "active":
                require(all(self.status(i)["status"] != "active" for i in (1, 2, 3) if i != phase),
                        "PHASE_BUSY", "Another phase is active.")
                if 'config' in state:
                    require(all(not self.status(i).get('config') or self.status(i)['status'] == 'setup'
                                for i in (1,2,3) if i != phase),
                            'PHASE_BUSY', 'Archive the previous configured run before activating another phase.')
            state["status"] = target
            self.store.set_state(f"phase:{phase}", state)
            self.store.event("phase." + action, state)
        return state

    def configure(self, phase, value):
        config = policy.normalize(phase, value)
        with self.store.transaction():
            state = self.status(phase)
            if state.get('config') == config:
                return dict(state, replayed=True)
            require(state['status'] == 'setup' and 'config' not in state, 'PHASE_TRANSITION', 'Archive the configured run before replacing it.')
            key = f"phase-run:{phase}:{config['run_id']}"
            require(self.store.state(key) is None, 'PHASE_RUN_EXISTS', 'Run ID has already been used for this phase.')
            state.update(config=config, run_id=config['run_id'], day=config['day'], count=0, losses=0,
                         phase_pnl='0.00', day_pnl='0.00', personal_pnl='0.00',
                         prop_balance=config['base_balance'], personal_balance=config['personal_base'],
                         target_percent=config['target_percent'], broker_verified=False, observation_source='operator')
            self.store.set_state(key, True)
            self.store.set_state(f'phase:{phase}', state)
            self.store.event('phase.configured', {'phase':phase, 'run_id':config['run_id']})
        return state

    def preview(self, phase, equity):
        state = self.status(phase)
        require('config' in state, 'PHASE_NOT_CONFIGURED', 'Configure a closed-ledger phase run first.')
        snapshot = {key: state[key] for key in ('prop_balance','personal_balance','phase_pnl','day_pnl','count','losses')}
        snapshot['prop_equity'] = equity
        result = policy.quote(state['config'], snapshot)
        result['lifecycle'] = state['status']
        if state['status'] != 'active' and result['status'] == 'active':
            result.update(entry_allowed=False, reason='PHASE_NOT_ACTIVE', lifecycle=state['status'])
        return result

    def record(self, phase, value):
        fields = {'event_id','day','prop_net','personal_net'}
        require(isinstance(value, dict) and set(value) == fields, 'PHASE_INPUT', 'Record one completed pair with explicit net observations.')
        identifier(value['event_id']); policy.day(value['day'])
        nets = {role: policy.number(value[role+'_net'], role+'_net') for role in ('prop','personal')}
        require(all(policy.cash(amount) == amount for amount in nets.values()), 'PHASE_INPUT', 'Net observations must fit cents.')
        with self.store.transaction():
            state = self.status(phase)
            require('config' in state, 'PHASE_NOT_CONFIGURED', 'Configure a phase run first.')
            key = 'phase-record:' + hashlib.sha256(encode([phase,state['run_id'],value['event_id']]).encode()).hexdigest()
            previous = self.store.state(key)
            if previous:
                require(previous['input'] == value, 'REQUEST_CONFLICT', 'Event ID reused with another observation.')
                return dict(previous['result'], replayed=True)
            require(state['status'] == 'active' and state['day'] == value['day'], 'PHASE_TRANSITION', 'Record only an active run on its current day.')
            state['count'] += 1
            state['losses'] += int(nets['prop'] < 0)
            for key_name in ('phase_pnl','day_pnl'):
                state[key_name] = str(policy.cash(Decimal(state[key_name])+nets['prop']))
            state['personal_pnl'] = str(policy.cash(Decimal(state['personal_pnl'])+nets['personal']))
            state['prop_balance'] = str(policy.cash(Decimal(state['config']['base_balance'])+Decimal(state['phase_pnl'])))
            state['personal_balance'] = str(policy.cash(Decimal(state['config']['personal_base'])+Decimal(state['personal_pnl'])))
            observed = {name: state[name] for name in ('prop_balance','personal_balance','phase_pnl','day_pnl','count','losses')}
            observed['prop_equity'] = state['prop_balance']
            result = policy.quote(state['config'], observed)
            state.update(status=result['status'], reason=result['reason'], last_event_id=value['event_id'])
            self.store.set_state(f'phase:{phase}', state)
            self.store.set_state(key, {'input':value, 'result':state})
            self.store.event('phase.recorded', {'phase':phase, 'run_id':state['run_id'], 'event_id':value['event_id'], 'status':state['status']})
        return state

    def next_day(self, phase, day):
        policy.day(day)
        with self.store.transaction():
            state = self.status(phase)
            require('config' in state and state['status'] in ('active','day_limit'), 'PHASE_TRANSITION', 'This phase cannot continue on another day.')
            require(not (state['config']['profile'] == 'legacy-selected' and phase == 1), 'PHASE_TRANSITION', 'Legacy-selected phase 1 is a single-pair run.')
            require(day > state['day'], 'PHASE_DAY', 'The next day must be later than the current day.')
            state.update(day=day, losses=0, day_pnl='0.00', status='active', reason=None)
            self.store.set_state(f'phase:{phase}', state)
            self.store.event('phase.day', {'phase':phase, 'run_id':state['run_id'], 'day':day})
        return state

    def archive(self, phase):
        with self.store.transaction():
            state = self.status(phase)
            require('config' in state and state['status'] in ('passed','failed','ended','exhausted','stopped','day_limit'),
                    'PHASE_TRANSITION', 'Stop or finish the run before archiving.')
            archived = dict(state, archived_at=time.time())
            self.store.set_state(f"phase-archive:{phase}:{state['run_id']}", archived)
            self.store.set_state(f'phase:{phase}', {'phase':phase,'status':'setup','target_percent':int(policy.TARGETS[phase])})
            self.store.event('phase.archived', {'phase':phase, 'run_id':state['run_id']})
        return archived

    def history(self, phase):
        self.status(phase)
        return [json.loads(row[0]) for row in self.store.db.execute('SELECT value FROM states WHERE key LIKE ? ORDER BY key', (f'phase-archive:{phase}:%',))]
