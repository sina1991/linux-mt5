"""Read-only chain reports, derived from the durable pair journal."""
import json
from .data import report_snapshot
from .manual_ledger import key as manual_key
from decimal import Decimal
from ..contracts import require


def track(home, *, phase=None, run_id=None, number=None, pair_id=None, account=None,
          ticket=None, status=None, timeline=False, limit=100, offset=0):
    require(1 <= limit <= 1000 and offset >= 0 and (number is None or number > 0),
            'TRACK_INPUT', 'Check limit, offset and sequence number.')
    runs, pairs, pending = [], [], set()
    with report_snapshot(home) as db:
        for row in db.execute("SELECT value FROM states WHERE key LIKE 'chain:%'"):
            state = json.loads(row[0])
            if state.get('pending'):
                pending.add((state['run_id'], state['pending']))
            if phase and state['phase'] != phase or run_id and state['run_id'] != run_id:
                continue
            if account and account not in state['accounts']:
                continue
            runs.append(state)
        for row in db.execute("SELECT value FROM states WHERE key LIKE 'pair:%'"):
            pair = json.loads(row[0])
            if pair.get('protocol') != 2:
                continue
            link = pair.get('chain', {})
            if any(wanted is not None and actual != wanted for wanted, actual in (
                (phase,link.get('phase')), (run_id,link.get('run_id')), (number,link.get('number')),
                (pair_id,pair['request_id']), (status,pair['status']))):
                continue
            legs = []
            for i, order in enumerate(pair['payload']['orders']):
                obs = pair.get('observed',[{},{}])[i]
                result = pair.get('results',[{},{}])[i]
                result = result or {}
                receipt = obs.get('receipt') or result
                leg = dict(order, mode=link.get('routing',['broker','broker'] if link else ['unspecified']*2)[i],
                           paper_net=obs.get('paper_net'), manual_action=obs.get('action'), role=('prop','personal')[i], status='closed' if obs.get('closed')
                           else obs.get('status',result.get('status','unknown')),
                           ticket=obs.get('ticket') or receipt.get('ticket'),position=receipt.get('position'),
                           order_id=receipt.get('order_id'),deal=receipt.get('deal'),
                           entry_deals=receipt.get('entry_deals',[]),
                           net=obs.get('net'),closed_at_ms=obs.get('closed_at_ms'),reason=obs.get('reason'))
                if leg['mode']=='local':
                    leg.update(position=leg['ticket'],order_id=order['request_id'],
                               entry=obs.get('entry',result.get('entry')),exit_price=obs.get('exit_price'),
                               submitted=False)
                elif leg['mode']=='broker':
                    leg.update(partial=bool(receipt.get('partial_fill') or obs.get('partial_pending')),
                               filled_volume=receipt.get('volume'),submitted=receipt.get('submitted'))
                leg['floating']=obs.get('floating')
                row = db.execute('SELECT value FROM states WHERE key=?',
                                 (manual_key(pair['request_id'],leg['role']),)).fetchone()
                if row:
                    manual = json.loads(row[0])
                    manual.pop('binding',None)
                    if not timeline:
                        manual.pop('timeline',None)
                    leg['manual'] = manual
                legs.append(leg)
            if (account or ticket is not None) and not any(
                    (not account or leg['account_id']==account) and
                    (ticket is None or str(ticket) in {
                        str(t) for t in (leg['ticket'], *leg.get('manual',{}).get('tickets',[]))
                        if t is not None}) for leg in legs):
                continue
            item = dict(link, decision=pair.get('decision'), close_reason=pair.get('close_reason'), exit_policy=pair['payload'].get('exit_policy','synchronized'), pair_id=pair['request_id'], status=pair['status'], legs=legs,
                        started_at=pair['started_at'], latency_ms=pair.get('latency_ms',{}), observed_at=pair.get('observed_at'),
                        closing=bool(pair.get('closing')), dispatch_ms=pair.get('dispatch_ms'),
                        resolution=pair.get('resolution'), settlement=pair.get('settlement'), signal=pair.get('source'))
            item['settlement_pending'] = (link.get('run_id'),pair['request_id']) in pending
            if timeline:
                item['recovery'] = pair.get('recovery',{}).get('checks',[])
                item['emergency'] = pair.get('emergency')
                item['timeline'] = pair.get('timeline',[])
            pairs.append(item)
    pairs.sort(key=lambda p:(p['started_at'],p['pair_id']), reverse=True)
    for run in runs:
        run.pop('fingerprint',None)
        if run.get('personal_display'):
            run['personal_balance'] = None
        run['remaining_target'] = str(max(Decimal('0.00'),Decimal(run['target_balance'])-Decimal(run['prop_balance'])))
    return dict(source='local-ledger', submitted=False, runs=runs, total=len(pairs),
                offset=offset, pairs=pairs[offset:offset+limit])


def render(report):
    """Compact terminal view. Retain the full machine-readable contract by default."""
    lines = ['LOCAL LEDGER | latest observations | matching pairs: '+str(report['total'])]
    for run in report['runs']:
        if run.get('prop_simulated'):
            lines.append('[SIMULATED PROP] Phase result and balance are hypothetical.')
        lines.append(f"Phase {run['phase']} / {run['run_id']} | {run['status']} | settled {run['count']}/{run['max_pairs']} | remaining {run['remaining_target']} {run['currency']} | pending {run['pending'] or '-'}")
    for item in report['pairs']:
        sequence = f"Phase {item['phase']} / {item['run_id']} / #{item['number']} of {item['max_pairs']} / {item['day']} #{item['day_number']}" if 'phase' in item else 'Standalone V2'
        lines.append(f"{sequence} | {item['pair_id']} | {item['status']} | {item['exit_policy']} | {item['decision'] or '-'} | observed UTC epoch {item['observed_at'] or '-'}")
        if item.get('resolution'):
            lines.append('  ARCHIVED | run ended without phase settlement')
        if item.get('settlement_pending') and item['status'] in ('completed','rejected'):
            lines.append('  SETTLEMENT PENDING | account reservation retained')
        for leg in item['legs']:
            lines.append(f"  {leg['role']:<9} [{leg['mode']}] {leg['account_id']} {leg['symbol']} {leg['side']} {leg['volume']} | SL {leg['sl']} TP {leg['tp']} {leg['unit']} | {leg['status']} | {leg.get('manual_action') or '-'} | ticket {leg['ticket'] or '-'} | net {leg['net'] if leg['net'] is not None else '-'}")
            if leg.get('entry_deals'):
                lines.append('    entry deals '+', '.join(map(str,leg['entry_deals'])))
            if leg.get('paper_net') is not None:
                lines.append(f"    simulated net {leg['paper_net']}")
            if 'manual' in leg:
                manual = leg['manual']
                lines.append(f"    MANUAL {manual['status']} | ticket {manual.get('ticket')} | position {manual.get('original',{}).get('position_id')} | net {manual.get('net')} {manual['currency']}")
                for change in manual.get('timeline',[]):
                    lines.append(f"      {change['at']:.3f} {change['event']['status']} | ticket {change['event']['ticket']}")
        for check in item.get('recovery',[]):
            lines.append(f"  T+{check['due']}s {check['outcome']} {check['started']}..{check['ended']}s " + ' / '.join(check['statuses']))
        for change in item.get('timeline',[]):
            lines.append(f"  {change['at']:.3f} {change['event']['status']} " + ' / '.join(v['status'] for v in change['event']['legs']))
    return '\n'.join(lines)
