"""Pure manual-trade matching and accounting. No access to trading or phase state."""
from decimal import Decimal
from ..contracts import require, positive


def number(value):
    require(type(value) in (float,int,str), 'MANUAL_DATA','Missing numeric evidence.')
    n = Decimal(str(value))
    require(n.is_finite(),'MANUAL_DATA','Non-finite evidence.')
    return n


def manual(row):
    # MT5 desktop, mobile and web origins. Exclude Expert Advisors even with zero magic.
    return row.get('magic')==0 and row.get('reason') in (0,1,2)


def candidates(plan, positions, volume=None):
    target = positive(volume,'volume') if volume is not None else None
    return [p for p in positions if manual(p) and p.get('symbol')==plan['symbol']
            and p.get('type')==plan['type'] and p.get('ticket',0)>0 and p.get('position_id',0)>0
            and plan['captured_ms'] <= p['time_ms'] <= plan['expires_ms']
            and number(p['volume'])>0 and (target is None or number(p['volume'])==target)]


def compare(plan, actual):
    delta = {k:str(number(actual[k])-number(plan[k])) for k in ('price','volume','sl','tp')}
    delta['delay_ms'] = actual['time_ms']-plan['captured_ms']
    return delta


def outcome(plan, original, positions, deals):
    """Rebuild from the complete history every time. Never sum previous polls."""
    position = original['position_id']
    matches = [p for p in positions if p['position_id']==position]
    require(len(matches)<=1 and not any(p['ticket']==original['ticket'] and p['position_id']!=position
                                      for p in positions),'MANUAL_CONFLICT','Position or ticket conflict.')
    require(deals and len({d['ticket'] for d in deals})==len(deals),
            'MANUAL_HISTORY','Missing history or duplicate deal.')
    incoming = [d for d in deals if d['entry']==0]
    outgoing = [d for d in deals if d['entry']==1]
    require(incoming and len(incoming)+len(outgoing)==len(deals)
            and all(d['position_id']==position and d['symbol']==plan['symbol'] and d['ticket']>0
                    and d['order']>0 and number(d['volume'])>0 for d in deals)
            and len({d['order'] for d in incoming})==1
            and all(manual(d) and d['type']==plan['type'] for d in incoming)
            and min(d['time_ms'] for d in incoming)==original['time_ms']
            and all(d['type']==1-plan['type'] and d['time_ms']>=max(i['time_ms'] for i in incoming)
                    for d in outgoing),'MANUAL_HISTORY','Inconsistent or unsupported deal history.')
    initial = sum(number(d['volume']) for d in incoming)
    remaining = initial-sum(number(d['volume']) for d in outgoing)
    require(initial==number(original['volume']) and remaining>=0,
            'MANUAL_HISTORY','Entry or exit volume mismatch.')
    result = dict(remaining=str(remaining),net=None,deal_ids=sorted(d['ticket'] for d in deals),
                  entry_order=incoming[0]['order'],ticket=original['ticket'])
    if matches:
        live = matches[0]
        require(manual(live) and live['type']==plan['type'] and live['symbol']==plan['symbol']
                and live['ticket']>0 and number(live['volume'])==remaining>0,
                'MANUAL_CONFLICT','History and current position disagree.')
        return dict(result,status='partial' if outgoing else 'open',ticket=live['ticket'],
                    current=live)
    require(outgoing and remaining==0,'MANUAL_HISTORY','Absence alone does not confirm closure.')
    net = sum(number(d[k]) for d in deals for k in ('profit','commission','fee','swap'))
    return dict(result,status='closed',net=str(net),closed_ms=max(d['time_ms'] for d in outgoing))
