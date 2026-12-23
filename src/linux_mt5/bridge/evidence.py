"""Read-only validation of transport and delayed MT5 acknowledgements."""
import json
from ..contracts import require
from ..units.data import encode


def transport_receipt(store, row, original, execution):
    opening = original['action'] == 'entry'
    key = ('entry:' if opening else 'close:') + row['id']
    lower = store.db.execute('SELECT payload,result FROM broker_requests WHERE id=?', (key,)).fetchone()
    if not lower:
        return None
    expected = dict(original['identity'], account_id=row['account'], operation='open' if opening else 'close',
                    payload=execution)
    expected['login'] = str(expected['login'])
    require(lower['payload'] == encode(expected), 'RECEIPT_CONFLICT','Transport identity or payload differs.')
    return json.loads(lower['result'])


def time_rejected(result):
    return result.get('state') == 'time_blocked' and result.get('submitted') is False


def rejected(result):
    return (result.get('state') == 'rejected' and result.get('code') == 10006
            and all(result.get(field) == 0 for field in ('order_id','deal','volume')))


def recover_entry(bridge, account, execution, lower):
    """Only an acknowledged order with matching deal, volume and protection can be managed."""
    ack = lower.get('broker_result') or {}
    if ack.get('state') not in ('partial','unconfirmed'):
        return None
    if not all(type(ack.get(k)) is int and ack[k]>0 for k in ('deal','order_id')):
        return None
    volume = ack.get('volume')
    if not (type(volume) in (float,int) and 0 < volume <= execution['volume']
            and all(type(ack.get(k)) in (int,float) and ack[k]>0 for k in ('stop_price','target_price'))):
        return None
    probe = dict(execution, volume=volume, order_id=ack['order_id'], deal=ack['deal'],
                 sent_ms=ack.get('sent_ms',0), stop_price=ack['stop_price'],target_price=ack['target_price'])
    seen = bridge.request(account, 'recover_acknowledged', probe)
    if not (seen.get('evidence')=='exact_entry_deal' and seen.get('state') in ('open','closed')
            and type(seen.get('position')) is int and seen['position']>0
            and all(seen.get(k)==ack[k] for k in ('deal','order_id'))):
        return None
    if seen['state']=='open' and not (type(seen.get('ticket')) is int and seen['ticket']>0
            and all(seen.get(k)==ack[k] for k in ('volume','stop_price','target_price'))):
        return None
    tickets = seen.get('entry_deals', [ack['deal']])
    if not (isinstance(tickets, list) and all(type(t) is int and t > 0 for t in tickets)
            and ack['deal'] in tickets and len(set(tickets)) == len(tickets)):
        return None
    partial = volume < execution['volume'] or ack['state']=='partial'
    return dict(ack, state='filled', partial_fill=partial, position=seen['position'],
                ticket=seen.get('ticket'), entry_deals=tickets, evidence='exact_entry_deal'), dict(execution,volume=volume)
