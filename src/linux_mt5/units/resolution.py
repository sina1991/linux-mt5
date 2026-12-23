"""Review a failed broker pair and explicitly end its run without fabricating a settlement."""
import json
import time
from decimal import Decimal
from ..contracts import require
from . import emergency
from .data import encode


def proof(condition, code='RESOLUTION_EVIDENCE'):
    require(condition, code, 'Resolution blocked. Keep the reservation and inspect broker history.')


def receipt(store, pair, index):
    """Match the pair observation to both durable entry receipts."""
    key = pair['request_id']
    role = ('prop','personal')[index]
    order = dict(pair['payload']['orders'][index])
    order.pop('expires_at', None)
    alias = pair[role]
    identity = pair['payload']['binding'][index]
    request = key + ':' + role
    proof(order['account_id'] == alias and order['request_id'] == request)
    job = store.db.execute('SELECT * FROM broker_jobs WHERE id=?', (request,)).fetchone()
    lower = store.db.execute('SELECT * FROM broker_requests WHERE id=?', ('entry:'+request,)).fetchone()
    proof(job and lower and job['account'] == alias)
    proof(job['payload'] == encode(dict(action='entry', intent=order, identity=identity, pair_id=key)))
    execution = json.loads(job['execution'])
    expected = dict(identity, account_id=alias, operation='open', payload=execution)
    expected['login'] = str(expected['login'])
    proof(lower['payload'] == encode(expected))
    observed = pair['observed'][index]
    result = json.loads(job['result'])
    proof(encode(result) == encode(observed['receipt']))
    raw = json.loads(lower['result'])
    proof(encode(dict(raw, status=result['status'], request_id=request, retry_allowed=False)) == encode(result))
    if job['state'] == 'rejected':
        proof(result['status'] == observed['status'] == raw.get('state') == 'rejected'
              and raw.get('code') == 10006 and not observed.get('closed')
              and all(type(raw.get(k)) in (int,float) and raw[k] == 0 for k in ('order_id','deal','volume')))
        return None
    proof(job['state'] == 'closed' and observed.get('closed') is True
          and result['status'] == observed['status'] == raw.get('state') == 'filled'
          and not result.get('partial_fill') and not observed.get('partial_pending')
          and all(type(result.get(k)) is int and result[k] > 0 for k in ('ticket','order_id','position')))
    # Natural SL/TP has no close job. An explicit compensation must have
    # matching job and transport records, never just a flat account.
    exit_id = request + ':exit'
    close = store.db.execute('SELECT * FROM broker_jobs WHERE id=?',(exit_id,)).fetchone()
    transport = store.db.execute('SELECT * FROM broker_requests WHERE id=?',('close:'+exit_id,)).fetchone()
    if close or transport:
        proof(close and transport and close['account'] == alias and close['state'] == 'closed')
        proof(close['payload'] == encode(dict(action='close',account=alias,
              ticket=str(result['ticket']),identity=identity)))
        payload = json.loads(close['execution'])
        proof(all(payload.get(k) == result[k] for k in ('position','order_id')))
        proof(transport['payload'] == encode(dict(expected, operation='close',payload=payload)))
        response = json.loads(transport['result'])
        proof(response.get('state') == 'closed' and close['result'] == encode(dict(
            response, status='closed',request_id=exit_id,retry_allowed=False)))
    elif pair.get('close_reason') == 'peer_rejected':
        proof(observed.get('reason') in ('sl','tp'))
    return dict(execution, **{k:result[k] for k in ('order_id','position','stop_price','target_price')})


def review(chain, key, generation=None):
    try:
        return _review(chain,key,generation)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
        from ..contracts import TradeError
        raise TradeError('RESOLUTION_EVIDENCE','Malformed evidence. Reservation retained.') from exc


def _review(chain, key, generation):
    """Only status, probe and exposure reads. Never call execution or compensation."""
    unit = chain.unit
    store = unit.store
    with unit.lock(key):
        pair = unit.status(key)
        state = chain.state()
        proof(pair.get('chain',{}).get('run_id') == state['run_id']
              and pair['chain']['phase'] == state['phase']
              and [pair['prop'],pair['personal']] == chain.accounts
              and pair['payload']['binding'] == chain.binding
              and pair['payload'].get('routing',['broker','broker']) == state['routing'] == ['broker','broker'],
              'RESOLUTION_BINDING')
        if pair.get('resolution') and state.get('archived_pair') == key:
            return dict(pair['resolution'], replayed=True)
        proof(state['pending'] == key and not pair.get('settlement')
              and pair['chain']['number'] == state['count'] + 1, 'RESOLUTION_PENDING')
        stop = emergency.status(store)
        if generation is not None:
            proof(stop['halted'] and stop['generation'] == generation, 'STOP_CHANGED')
        report = dict(pair_id=key, run_id=state['run_id'], phase=state['phase'],
                      generation=stop['generation'], halted=stop['halted'], submitted=False,
                      status='blocked', pair_status=pair['status'],
                      legs=[o.get('status') for o in pair.get('observed',[])])
        if pair['status'] not in ('completed','rejected') or 'rejected' not in report['legs']:
            return report
        proofs = [receipt(store,pair,i) for i in range(2)]
        proof(any(x is None for x in proofs))
        started = time.monotonic()
        with unit.lanes() as lanes:
            nets = {}
            for i, execution in enumerate(proofs):
                if execution is None:
                    continue
                history = lanes[i].call('read',chain.accounts[i],'status',execution).result()
                leg = pair['observed'][i]
                proof(history.get('state') == 'closed' and type(history.get('closed_at')) is int
                      and history['closed_at'] > 0 and history['closed_at'] == leg.get('closed_at_ms')
                      and type(history.get('net')) in (int,float) and history['net'] == leg.get('net'),
                      'RESOLUTION_HISTORY')
                nets[chain.accounts[i]] = history['net']
            probes = chain.probes(lanes)
            exposures = unit.parallel(lanes,'read',[(a,'exposure') for a in chain.accounts])
            balances = {}
            for alias, role, probe, exposure in zip(chain.accounts, ('prop','personal'), probes, exposures):
                proof(exposure.get('state') == 'exposure' and all(
                    type(exposure.get(k)) is int and exposure[k] == 0 for k in ('positions','orders')),
                    'RESOLUTION_EXPOSURE')
                expected = Decimal(state[role+'_balance']) + Decimal(str(nets.get(alias,0)))
                proof(type(probe.get('balance')) in (float,int) and expected.is_finite()
                      and Decimal(str(probe['balance'])) == expected, 'RESOLUTION_BALANCE')
                balances[alias] = str(expected)
        report.update(status='verified', realized=nets, balances=balances)
        with store.transaction():
            proof(chain.state() == state and unit.status(key) == pair and emergency.status(store) == stop,
                  'RESOLUTION_CHANGED')
            proof([receipt(store,pair,i) for i in range(2)] == proofs)
            proof(not store.db.execute("SELECT 1 FROM broker_jobs WHERE account IN (?,?) AND state NOT IN ('closed','rejected')",
                                       chain.accounts).fetchone(), 'RESOLUTION_BUSY')
            proof(time.monotonic()-started <= 15, 'RESOLUTION_STALE')
            if generation is None:
                return report
            report.update(status='archived', at=time.time())
            state.update(status='ended', reason='FAILED_PAIR_ARCHIVED', pending=None, archived_pair=key)
            pair['resolution'] = report
            store.set_state(chain.ledger.key,state)
            store.set_state('pair:'+key,pair)
            store.event('chain.archived',report)
        return report
