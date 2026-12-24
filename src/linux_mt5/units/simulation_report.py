"""Read-only financial views of synthetic closed-pair replay."""
import csv
import io
from decimal import Decimal
from . import phase_policy as policy
from .simulation_policy import snapshot


def report(state):
    if state.get('model') == 'price-driven-v2':
        from .market_simulation import report as price_report
        return price_report(state)
    result = []
    for phase in state['phases']:
        config = phase['config']
        rows = [leg for pair in state['history'] if pair['phase_id']==config['phase'] for leg in pair['legs']]
        accounts = {}
        for role, base_key in (('prop','base_balance'),('personal','personal_base')):
            legs = [leg for leg in rows if leg['account_role']==role]
            totals = {k:str(policy.cash(sum((Decimal(leg[k]) for leg in legs),Decimal(0))))
                      for k in ('gross_pnl','commission','swap','net_pnl')}
            accounts[role] = dict(account_id=phase['accounts'][role], initial_balance=config[base_key],
                                  final_balance=phase[role+'_balance'], max_closed_drawdown=phase['drawdowns'][role],
                                  trades=len(legs), wins=sum(Decimal(leg['net_pnl'])>0 for leg in legs),
                                  losses=sum(Decimal(leg['net_pnl'])<0 for leg in legs), **totals)
        quote = policy.quote(config,snapshot(phase))
        result.append(dict(phase_id=config['phase'], chain_id=config['run_id'], status=phase['status'],
                           stop_reason=phase['reason'], pairs=phase['count'], accounts=accounts,
                           target_balance=config['target_balance'], previous_cost=config['previous_cost'],
                           hypothetical_payout=quote['hypothetical_payout'],
                           project_cash_net=quote['project_cash_net']))
    currencies = {phase['config']['currency'] for phase in state['phases']}
    personal = str(policy.cash(sum((Decimal(p['accounts']['personal']['net_pnl']) for p in result),Decimal(0)))) if len(currencies)==1 else None
    return dict(simulation_id=state['simulation_id'], status=state['status'], stop_reason=state['stop_reason'],
                scope='closed-pair-fixture-replay', broker_verified=False, execution=False,
                phases=result, cumulative_personal_net_pnl=personal,
                currency=next(iter(currencies)) if len(currencies)==1 else None,
                cumulative_previous_cost=None, history=state['history'])


def export_csv(state):
    if state.get('model') == 'price-driven-v2':
        from .market_simulation import export_csv as price_export
        return price_export(state)
    stream = io.StringIO(newline='')
    fields = ('simulation_id','phase_id','chain_id','pair_id','day','trade_number','daily_trade_number',
              'account_role','account_id','volume','sl','tp','gross_pnl','commission','swap','net_pnl',
              'balance','equity','drawdown','remaining_target','phase_status','stop_reason')
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    for pair in state['history']:
        for leg in pair['legs']:
            writer.writerow(dict(simulation_id=state['simulation_id'],
                                 **{k:v for k,v in pair.items() if k!='legs'}, **leg))
    return stream.getvalue()
