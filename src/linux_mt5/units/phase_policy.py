"""Pure closed-ledger phase policy and broker-grid sizing; no order transport."""
from datetime import date
from decimal import Decimal, ROUND_DOWN, ROUND_CEILING, ROUND_HALF_EVEN
from ..contracts import identifier, positive, require

TARGETS = {1: '8', 2: '5', 3: '6'}
RATIOS = {1: '12.5', 2: '22.5', 3: '33.75'}
COSTS = {1: '50', 2: '110', 3: '177.5'}
PAYOUTS = {1: '0', 2: '0', 3: '80'}
CENT = Decimal('.01')


def number(value, field):
    require(isinstance(value, str), 'PHASE_INPUT', field+' must be a decimal string.')
    result = Decimal(value)
    require(result.is_finite(), 'PHASE_INPUT', field+' must be finite.')
    return result


def cash(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_EVEN)


def day(value):
    require(isinstance(value, str) and date.fromisoformat(value).isoformat() == value, 'PHASE_DAY', 'Use an ISO date.')
    return value


def defaults(phase):
    require(type(phase) is int and phase in TARGETS, 'INVALID_PHASE', 'Phase must be 1, 2 or 3.')
    return {'target_percent': TARGETS[phase], 'trade_risk_percent': '2', 'daily_loss_percent': '5',
            'total_loss_percent': '10', 'daily_max_losses': 2, 'previous_cost': COSTS[phase],
            'payout_percent': PAYOUTS[phase], 'guard_margin': '5', 'personal_ratio_percent': RATIOS[phase],
            'profiles': {'five-pairs': {'max_pairs': 5, 'resize': True},
                         'legacy-selected': {'max_pairs': 1 if phase == 1 else 5, 'resize': phase != 1}}}


def normalize(phase, value):
    base = defaults(phase)
    required = {'schema_version', 'run_id', 'profile', 'day', 'base_balance', 'personal_base', 'currency', 'symbol', 'prop', 'personal'}
    optional = {'target_percent', 'trade_risk_percent', 'daily_loss_percent', 'total_loss_percent',
                'daily_max_losses', 'max_pairs', 'previous_cost', 'payout_percent', 'guard_margin'}
    require(isinstance(value, dict) and required <= set(value) and set(value) <= required | optional,
            'PHASE_INPUT', 'Unexpected or missing phase settings.')
    require(value['schema_version'] == '1.0' and value['profile'] in base['profiles'], 'PHASE_POLICY', 'Choose five-pairs or legacy-selected.')
    identifier(value['run_id']); day(value['day'])
    require(isinstance(value['currency'], str) and 0 < len(value['currency']) <= 16
            and isinstance(value['symbol'], str) and 0 < len(value['symbol']) <= 128
            and all(ord(c) >= 32 for c in value['symbol']), 'PHASE_INPUT', 'Invalid currency or symbol.')
    result = dict(value)
    for key in ('base_balance', 'personal_base'):
        result[key] = str(positive(number(value[key], key), key))
        require(cash(result[key]) == Decimal(result[key]), 'PHASE_INPUT', 'Base balances must fit cents.')
    for key in ('target_percent', 'trade_risk_percent', 'daily_loss_percent', 'total_loss_percent'):
        amount = positive(number(value.get(key, base[key]), key), key)
        require(key == 'target_percent' or amount <= 100, 'PHASE_POLICY', 'Risk percentages must be <=100.')
        result[key] = str(amount)
    for key in ('previous_cost', 'payout_percent', 'guard_margin'):
        amount = number(value.get(key, base[key]), key)
        require(amount >= 0 and (key != 'payout_percent' or amount <= 100), 'PHASE_POLICY', 'Invalid cost, margin or payout.')
        result[key] = str(amount)
    for key, fallback in (('daily_max_losses', 2), ('max_pairs', base['profiles'][value['profile']]['max_pairs'])):
        amount = value.get(key, fallback)
        require(type(amount) is int and amount > 0, 'PHASE_POLICY', 'Counters must be positive integers.')
        result[key] = amount
    for role in ('prop', 'personal'):
        keys = {'volume', 'minimum', 'step', 'maximum'} | ({'stop_cash'} if role == 'prop' else set())
        spec = value[role]
        require(isinstance(spec, dict) and set(spec) == keys, 'PHASE_INPUT', 'Provide explicit volume grids and baseline stop estimate.')
        parsed = {key: positive(number(spec[key], role+'.'+key), key) for key in keys}
        require(parsed['minimum'] <= parsed['volume'] <= parsed['maximum']
                and all(parsed[key] % parsed['step'] == 0 for key in ('minimum','volume','maximum')),
                'PHASE_GRID', 'Volumes must fit a zero-anchored broker grid.')
        result[role] = {key: str(amount) for key, amount in parsed.items()}
    result['resize'] = base['profiles'][value['profile']]['resize']
    result['phase'] = phase
    result['target_balance'] = str(cash(Decimal(result['base_balance'])*(1+Decimal(result['target_percent'])/100)))
    require(Decimal(result['target_balance']) > Decimal(result['base_balance']), 'PHASE_POLICY', 'Target must exceed the base balance.')
    return result


def snapshot(config, value):
    fields = {'prop_balance','prop_equity','personal_balance','phase_pnl','day_pnl','count','losses'}
    require(isinstance(value, dict) and set(value) == fields, 'PHASE_INPUT', 'Unexpected phase observation fields.')
    result = {key: number(value[key], key) for key in fields - {'count','losses'}}
    for key in ('prop_balance','personal_balance','phase_pnl','day_pnl'):
        require(cash(result[key]) == result[key], 'PHASE_INPUT', 'Closed ledger amounts must fit cents.')
    for key in ('count','losses'):
        require(type(value[key]) is int and value[key] >= 0, 'PHASE_INPUT', 'Invalid phase counter.')
        result[key] = value[key]
    require(result['losses'] <= result['count'] and result['count'] <= config['max_pairs'], 'PHASE_INPUT', 'Inconsistent phase counters.')
    require(result['prop_balance'] == Decimal(config['base_balance']) + result['phase_pnl'],
            'PHASE_BALANCE', 'Balance does not match the phase closed ledger.')
    return result


def assess(config, observed):
    base = Decimal(config['base_balance'])
    if observed['personal_balance'] <= 0:
        return 'exhausted', 'PERSONAL_EXHAUSTED'
    if observed['prop_balance'] <= 0 or observed['phase_pnl'] <= -base*Decimal(config['total_loss_percent'])/100:
        return 'failed', 'TOTAL_LOSS_LIMIT'
    if observed['day_pnl'] <= -base*Decimal(config['daily_loss_percent'])/100:
        return 'failed', 'DAILY_LOSS_LIMIT'
    if observed['prop_balance'] >= Decimal(config['target_balance']):
        return 'passed', 'TARGET_REACHED'
    if observed['count'] >= config['max_pairs']:
        return 'ended', 'PAIR_LIMIT'
    if observed['losses'] >= config['daily_max_losses']:
        return 'day_limit', 'DAILY_LOSS_COUNT'
    return 'active', None


def quote(config, value):
    observed = snapshot(config, value)
    status, reason = assess(config, observed)
    personal_pnl = observed['personal_balance'] - Decimal(config['personal_base'])
    cash_net = cash(personal_pnl - Decimal(config['previous_cost']))
    payout = cash(max(Decimal(0), observed['phase_pnl'])*Decimal(config['payout_percent'])/100) if status == 'passed' else Decimal('0.00')
    result = {'schema_version': '1.0', 'phase': config['phase'], 'run_id': config['run_id'], 'status': status,
              'profile': config['profile'], 'scope': 'phase-policy-only',
              'entry_allowed': False, 'reason': reason, 'execution': False, 'broker_verified': False,
              'target_balance': config['target_balance'], 'currency': config['currency'],
              'personal_pnl': str(cash(personal_pnl)), 'project_cash_net': str(cash_net),
              'hypothetical_payout': str(payout), 'project_net_with_hypothetical_payout': str(cash(cash_net+payout))}
    if status != 'active':
        return result
    funds = min(Decimal(config['base_balance']), observed['prop_balance'], observed['prop_equity'])
    if funds <= 0:
        return dict(result, reason='NO_RISK_FUNDS')
    budget = (funds*Decimal(config['trade_risk_percent'])/100).quantize(CENT, rounding=ROUND_DOWN)
    prop, personal = config['prop'], config['personal']
    initial_loss, initial_volume = Decimal(prop['stop_cash']), Decimal(prop['volume'])
    ratio = min(Decimal(1), budget/initial_loss) if config['resize'] else Decimal(1)
    prop_volume = (initial_volume*ratio/Decimal(prop['step'])).to_integral_value(rounding=ROUND_DOWN)*Decimal(prop['step'])
    if prop_volume < Decimal(prop['minimum']):
        return dict(result, reason='PROP_VOLUME_BELOW_MINIMUM')
    stop = (initial_loss*prop_volume/initial_volume).quantize(CENT, rounding=ROUND_CEILING)
    if stop > budget:
        return dict(result, reason='TRADE_RISK_LIMIT')
    ratio = prop_volume/initial_volume
    personal_volume = (Decimal(personal['volume'])*ratio/Decimal(personal['step'])).to_integral_value(rounding=ROUND_DOWN)*Decimal(personal['step'])
    if personal_volume < Decimal(personal['minimum']):
        return dict(result, reason='PERSONAL_VOLUME_BELOW_MINIMUM')
    base = Decimal(config['base_balance'])
    if observed['day_pnl']-stop < -base*Decimal(config['daily_loss_percent'])/100:
        return dict(result, reason='PROJECTED_DAILY_LOSS')
    if observed['phase_pnl']-stop < -base*Decimal(config['total_loss_percent'])/100:
        return dict(result, reason='PROJECTED_TOTAL_LOSS')
    take = cash(Decimal(config['target_balance']) - observed['prop_balance'])
    expected = cash(take*personal_volume/prop_volume)
    return dict(result, entry_allowed=True, reason=None, risk_budget=str(budget),
                prop={'symbol':config['symbol'], 'volume':str(prop_volume), 'sl_cash':str(stop), 'tp_cash':str(take)},
                personal={'symbol':config['symbol'], 'volume':str(personal_volume), 'expected_loss':str(expected),
                          'guard_loss':str(cash(expected+Decimal(config['guard_margin']))),
                          'sl_cash':str(cash(expected+Decimal(config['guard_margin']))),
                          'tp_cash':str(cash(stop*personal_volume/prop_volume)), 'exit_policy':'independent'})
