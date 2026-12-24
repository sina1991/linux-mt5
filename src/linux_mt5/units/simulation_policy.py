"""Deterministic replay of explicitly supplied closed-pair observations; no execution."""
from copy import deepcopy
from decimal import Decimal
from ..contracts import identifier, require
from . import phase_policy as policy


def snapshot(phase):
    fields = ('prop_balance', 'personal_balance', 'phase_pnl', 'day_pnl', 'count', 'losses')
    return dict({k: phase[k] for k in fields}, prop_equity=phase['prop_balance'])


def initial(scenario):
    if isinstance(scenario, dict) and scenario.get('schema_version') == '2.0':
        from .market_simulation import initial as price_initial
        return price_initial(scenario)
    require(isinstance(scenario, dict) and set(scenario) == {'schema_version', 'events'}
            and scenario['schema_version'] == '1.0' and isinstance(scenario['events'], list)
            and scenario['events'], 'SIMULATION_INPUT', 'Provide versioned nonempty events.')
    require(all(isinstance(e, dict) and e.get('type') in ('approve', 'pair', 'day', 'halt')
                for e in scenario['events']), 'SIMULATION_INPUT', 'Unknown event type.')
    require(scenario['events'][0]['type'] == 'approve', 'SIMULATION_INPUT', 'First event must approve phase 1.')
    return dict(cursor=0, status='ready', phases=[], history=[], paused=False, stop_reason=None)


def advance(state, event):
    if state.get('model') == 'price-driven-v2':
        from .market_simulation import advance as price_advance
        return price_advance(state, event)
    state = deepcopy(state)
    kind = event['type']
    phases = state['phases']
    current = phases[-1] if phases else None
    if kind == 'approve':
        require(set(event) == {'type', 'phase', 'config', 'accounts', 'daily_pairs'},
                'SIMULATION_INPUT', 'Explicit approval requires phase, config, accounts and daily_pairs.')
        require(type(event['phase']) is int and event['phase'] == len(phases)+1
                and event['phase'] <= 3 and (not current or current['status'] == 'passed'),
                'SIMULATION_TRANSITION', 'Only the next phase after a pass can be approved.')
        accounts = event['accounts']
        require(isinstance(accounts, dict) and set(accounts) == {'prop', 'personal'},
                'SIMULATION_INPUT', 'Supply both synthetic account IDs.')
        ids = [identifier(accounts[role]) for role in ('prop', 'personal')]
        used = {a for p in phases for a in p['accounts'].values()}
        require(len(set(ids)) == 2 and not used.intersection(ids),
                'SIMULATION_IDENTITY', 'Use new distinct synthetic accounts for every phase.')
        config = policy.normalize(event['phase'], event['config'])
        require(all(p['config']['run_id'] != config['run_id'] for p in phases),
                'SIMULATION_IDENTITY', 'Use a new run_id for each phase.')
        daily_pairs = event['daily_pairs']
        require(type(daily_pairs) is int and daily_pairs > 0,
                'SIMULATION_INPUT', 'daily_pairs must be a positive integer.')
        phases.append(dict(config=config, accounts=accounts, daily_pairs=daily_pairs,
                           day=config['day'], status='active', reason=None, count=0,
                           daily_count=0, losses=0, prop_balance=config['base_balance'],
                           personal_balance=config['personal_base'], phase_pnl='0.00',
                           day_pnl='0.00', peaks={r: config[k] for r,k in
                           (('prop','base_balance'),('personal','personal_base'))},
                           drawdowns={'prop':'0.00','personal':'0.00'}))
        state.update(status='active', stop_reason=None)
    elif kind == 'halt':
        require(set(event) == {'type'}, 'SIMULATION_INPUT', 'Invalid halt event.')
        state.update(status='stopped', stop_reason='SCENARIO_HALT')
    elif kind == 'day':
        require(set(event) == {'type','day'} and current and current['status'] in ('active','day_limit'),
                'SIMULATION_TRANSITION', 'Only an unfinished phase can change day.')
        require(not (current['config']['profile']=='legacy-selected' and current['config']['phase']==1),
                'SIMULATION_TRANSITION', 'Legacy phase 1 cannot continue another day.')
        require(policy.day(event['day']) > current['day'], 'SIMULATION_DAY', 'Day must advance.')
        current.update(day=event['day'], daily_count=0, losses=0, day_pnl='0.00', status='active', reason=None)
        state.update(status='active', stop_reason=None)
    else:
        require(kind == 'pair' and set(event) == {'type','pair_id','legs'} and current
                and current['status'] == 'active' and current['daily_count'] < current['daily_pairs'],
                'SIMULATION_TRANSITION', 'Only an active phase may record a new closed pair.')
        pair_id = identifier(event['pair_id'])
        require(not any(h.get('pair_id') == pair_id for h in state['history']),
                'SIMULATION_IDENTITY', 'Duplicate pair_id.')
        require(isinstance(event['legs'], dict) and set(event['legs']) == {'prop','personal'},
                'SIMULATION_INPUT', 'Both closed observations are required.')
        quote = policy.quote(current['config'], snapshot(current))
        require(quote['entry_allowed'], 'SIMULATION_RISK', quote['reason'] or 'Phase entry blocked.')
        rows = []
        for role in ('prop','personal'):
            leg = event['legs'][role]
            require(isinstance(leg, dict) and set(leg) == {'gross_pnl','commission','swap'},
                    'SIMULATION_INPUT', 'Each leg requires gross_pnl, commission and swap.')
            values = {k:policy.number(v,k) for k,v in leg.items()}
            require(all(policy.cash(v)==v for v in values.values()) and values['commission']<=0,
                    'SIMULATION_INPUT', 'Use cents and nonpositive commission.')
            net = sum(values.values())
            balance_key = role+'_balance'
            balance = policy.cash(Decimal(current[balance_key])+net)
            current[balance_key] = str(balance)
            peak = max(Decimal(current['peaks'][role]),balance)
            drawdown = peak-balance
            current['peaks'][role] = str(peak)
            current['drawdowns'][role] = str(max(Decimal(current['drawdowns'][role]),drawdown))
            if role == 'prop':
                for key in ('phase_pnl','day_pnl'):
                    current[key] = str(policy.cash(Decimal(current[key])+net))
                current['losses'] += int(net<0)
            rows.append(dict(account_role=role, account_id=current['accounts'][role], **leg,
                             net_pnl=str(policy.cash(net)), balance=str(balance), equity=str(balance),
                             drawdown=str(drawdown), volume=quote[role]['volume'],
                             sl=quote[role]['sl_cash'], tp=quote[role]['tp_cash']))
        current['count'] += 1
        current['daily_count'] += 1
        current['status'], current['reason'] = policy.assess(current['config'], policy.snapshot(current['config'],snapshot(current)))
        if current['status']=='active' and current['daily_count']>=current['daily_pairs']:
            current.update(status='day_limit', reason='DAILY_PAIR_LIMIT')
        remaining = max(Decimal('0.00'),Decimal(current['config']['target_balance'])-Decimal(current['prop_balance']))
        state['history'].append(dict(phase_id=current['config']['phase'], chain_id=current['config']['run_id'],
                                     pair_id=pair_id, day=current['day'], trade_number=current['count'],
                                     daily_trade_number=current['daily_count'], legs=rows,
                                     remaining_target=str(remaining), phase_status=current['status'],
                                     stop_reason=current['reason']))
        state.update(status=current['status'], stop_reason=current['reason'])
        if current['status']=='passed':
            state['status'] = 'completed' if current['config']['phase']==3 else 'awaiting_approval'
    state['cursor'] += 1
    return state
