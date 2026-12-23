"""Manual observations only. Never write pair, chain or execution records."""
import hashlib
import time
from ..contracts import require
from .data import encode


def key(pair_id,role):
    return 'manual:'+pair_id+':'+role


def save(store, previous, record):
    name = key(record['pair_id'],record['role'])
    with store.transaction():
        require(store.state(name)==previous,'MANUAL_CHANGED','Concurrent change or duplicate link.')
        if previous is None:
            pair = store.state('pair:'+record['pair_id'])
            require(pair and not pair.get('closing') and pair['status'] in
                    ('paper_open','prop_open','personal_open'),'MANUAL_CHANGED','Pair no longer active.')
        tickets = list(record.get('tickets',[]))
        if record.get('ticket') and record['ticket'] not in tickets:
            tickets.append(record['ticket'])
        record = dict(record,tickets=tickets)
        if 'original' in record and 'original' not in (previous or {}):
            identity = record['binding']
            owner = 'manual-owner:'+hashlib.sha256(encode([identity['server'],int(identity['login']),
                record['original']['position_id']]).encode()).hexdigest()
            require(store.state(owner) is None,'MANUAL_DUPLICATE','Position already linked.')
            store.set_state(owner,name)
        event = dict(status=record['status'],ticket=record.get('ticket'),remaining=record.get('remaining'),
                     net=record.get('net'),reason=record.get('reason'))
        timeline = list(record.get('timeline',[]))
        if not timeline or timeline[-1]['event']!=event:
            timeline.append(dict(at=time.time(),event=event))
        record = dict(record,timeline=timeline,observed_at=time.time())
        store.set_state(name,record)
    return record
