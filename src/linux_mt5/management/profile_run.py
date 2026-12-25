"""Pinned Full Automatic run, reusing Chain and Coordinator.

Runs in the ordinary runtime user, never in the root catalogue helper. Local
execution is explicitly separated from external broker authorization. No
browser-supplied settlement, price or balance is accepted by the launcher.
"""
import hashlib
import time
from decimal import Decimal
from ..contracts import require
from ..units.chain import Chain
from ..units.data import encode
from ..units.local_execution import LocalExecution
from ..units.phase_policy import assess
from ..units.recovery import delay

TERMINAL = ('passed','failed','ended','exhausted')


class ProfileRun:
    def __init__(self,store,ticket):
        self.store,self.ticket=store,ticket
        require(ticket['backend']=='local' and ticket['mode']=='full_automatic',
                'PROFILE_ROUTE','No authorized external execution adapter.')
        spec=ticket['spec']
        context=ticket['context']
        require(spec['phase']==context['phase'] and spec['config']['run_id']==ticket['run_id']
                and spec['prop']==context['accounts']['prop'] and spec['personal']==context['accounts']['personal']
                and set(ticket['accounts'])==set(context['accounts'].values()),
                'PROFILE_BINDING_CHANGED','Mismatched pinned run.')
        self.execution=LocalExecution(store,ticket['accounts'],ticket['market_identity'],ticket['risk_percent'])
        self.chain=Chain(None,spec,execution=self.execution)
        self.pin='profile-run:'+ticket['run_id']
        value=dict(digest=hashlib.sha256(encode(ticket).encode()).hexdigest(),
                   fingerprint=self.chain.ledger.fingerprint,context=context)
        with store.transaction():
            old=store.state(self.pin)
            require(old is None or old==value,'PROFILE_RUN_CHANGED','Run configuration changed.')
            if old is None:
                # The chain ledger is not initialized from an old run ID.
                require(store.state(self.chain.ledger.key) is None,'PROFILE_RUN_CONFLICT','Run ID already used.')
                for account in self.chain.accounts:
                    self.execution.idle(account)
                for role,account in zip(('prop','personal'),self.chain.accounts):
                    expected=self.chain.config['base_balance' if role=='prop' else 'personal_base']
                    require(Decimal(self.execution.account(account)['balance'])==Decimal(expected),
                            'CHAIN_BALANCE','Pinned base balance must match durable account balance.')
                store.set_state(self.pin,value)
                store.set_state(self.chain.ledger.key,self.chain.state())
                store.event('profile.run_pinned',value)

    def proof(self):
        """Re-read commits and independently validate the final local receipts."""
        state=self.chain.state()
        require(state['pending'] is None,'CHAIN_PENDING','Settlement still pending.')
        require(not any(set(self.chain.accounts) & {p.get('prop'),p.get('personal')}
                        for p in self.store.active_pairs()),'ACCOUNT_RESERVED','Unresolved pair.')
        exposures=[self.execution.exposure(a) for a in self.chain.accounts]
        for role,exposure in zip(('prop','personal'),exposures):
            require(Decimal(exposure['balance'])==Decimal(state[role+'_balance']),
                    'PHASE_BALANCE_MISMATCH','Account and chain balances disagree.')
        result=dict(run_id=self.ticket['run_id'],context=self.ticket['context'],
                    fingerprint=self.chain.ledger.fingerprint,status=state['status'],
                    count=state['count'],balances={a:e['balance'] for a,e in zip(self.chain.accounts,exposures)},
                    exposure_empty=True,settlement=None,trading_authorized=False)
        if state['status']=='passed':
            pair=self.store.state('pair:'+state['last_pair'])
            require(state['reason']=='TARGET_REACHED' and state['count']>0
                    and state['routing']==['local','local']
                    and pair and pair['status']=='completed'
                    and pair['payload']['routing']==['local','local']
                    and pair['payload']['binding']==self.chain.binding
                    and pair['chain']['run_id']==state['run_id'] and pair['chain']['phase']==state['phase']
                    and pair['chain']['number']==state['count']
                    and pair['settlement']['phase_status']=='passed'
                    and pair['settlement']['prop_balance']==state['prop_balance']
                    and pair['settlement']['personal_balance']==state['personal_balance']
                    and pair['settlement']['phase_pnl']==state['phase_pnl'],
                    'PHASE_SETTLEMENT_UNVERIFIED','Local pair settlement mismatch.')
            from ..contracts import OrderIntent
            require(len(pair['payload']['orders'])==len(pair['observed'])==2,
                    'PHASE_SETTLEMENT_UNVERIFIED','Both local receipts required.')
            for order, observed in zip(pair['payload']['orders'],pair['observed']):
                canonical=OrderIntent(**order).payload()
                receipt=self.execution.order_record(order['request_id'])
                require(receipt and receipt==observed and receipt['intent']==canonical
                        and receipt['kind']=='internal' and receipt['submitted'] is False
                        and receipt['status']=='filled' and receipt['closed'] is True,
                        'PHASE_SETTLEMENT_UNVERIFIED','Missing or conflicting local receipt.')
            probes=[dict(balance=e['balance'],equity=e['balance']) for e in exposures]
            require(assess(self.chain.config,self.chain.ledger.snapshot(state,probes))==('passed','TARGET_REACHED'),
                    'PHASE_TARGET_NOT_REACHED','Existing phase policy did not pass.')
            digest=hashlib.sha256(encode([state['run_id'],result['fingerprint'],state['last_pair'],
                                         state['phase'],self.chain.binding]).encode()).hexdigest()
            result['settlement']=dict(self.ticket['context'],settlement_id=digest,
                                      status='passed',reason='TARGET_REACHED',exposure_empty=True)
        return result

    def finish(self):
        """End a paused, exposure-free executed run without a fabricated pass."""
        report=self.proof()
        if report['status'] in ('active','day_limit') and report['count']>0:
            with self.store.transaction():
                state=self.chain.state()
                require(state['pending'] is None,'CHAIN_PENDING','Settlement still pending.')
                state.update(status='ended',reason='OWNER_ENDED')
                self.store.set_state(self.chain.ledger.key,state)
                self.store.event('profile.owner_ended',dict(run_id=state['run_id'],count=state['count']))
            report=self.proof()
        return report

    def resolve_failed(self):
        """Explicitly end a fully resolved rejected local pair, never mark a pass."""
        from ..contracts import OrderIntent
        state=self.chain.state()
        key=state['pending']
        require(key is not None,'RESOLUTION_PENDING','No pending pair.')
        with self.chain.unit.lock(key), self.store.transaction():
            state=self.chain.state()
            pair=self.chain.unit.status(key)
            require(state['pending']==key and pair['status'] in ('completed','rejected')
                    and pair['payload']['routing']==state['routing']==['local','local']
                    and pair['payload']['binding']==self.chain.binding
                    and pair['chain']['run_id']==state['run_id']
                    and pair['chain']['phase']==state['phase']
                    and pair['chain']['number']==state['count']+1
                    and not pair.get('settlement'),'RESOLUTION_BINDING','Pending pair not resolved.')
            orders=pair['payload']['orders']; observations=pair['observed']
            require(len(orders)==len(observations)==2 and any(o['status']=='rejected' for o in observations),
                    'RESOLUTION_EVIDENCE','At least one confirmed local rejection required.')
            nets={}
            for role,account,order,observed in zip(('prop','personal'),self.chain.accounts,orders,observations):
                require(order['account_id']==account and order['request_id']==key+':'+role,
                        'RESOLUTION_BINDING','Wrong local leg.')
                receipt=self.execution.order_record(order['request_id'])
                if observed['status']=='rejected':
                    require(receipt is None,'RESOLUTION_EVIDENCE','Rejected leg has a receipt.')
                    net=Decimal(0)
                else:
                    require(receipt and receipt==observed and receipt['intent']==OrderIntent(**order).payload()
                            and receipt['status']=='filled' and receipt['closed'] is True,
                            'RESOLUTION_EVIDENCE','Local closed receipt missing.')
                    net=Decimal(str(receipt['net']))
                actual=self.execution.exposure(account)['balance']
                require(Decimal(state[role+'_balance'])+net==Decimal(actual),
                        'RESOLUTION_BALANCE','Realized local cash does not match.')
                state[role+'_balance']=actual
                nets[role]=str(net)
            for name in ('phase_pnl','day_pnl'):
                state[name]=str(Decimal(state[name])+Decimal(nets['prop']))
            report=dict(status='archived',reason='FAILED_PAIR_ARCHIVED',realized=nets,at=time.time())
            state.update(status='ended',reason='FAILED_PAIR_ARCHIVED',pending=None,archived_pair=key)
            pair['resolution']=report
            self.store.set_state('pair:'+key,pair)
            self.store.set_state(self.chain.ledger.key,state)
            self.store.event('chain.archived',dict(run_id=state['run_id'],pair_id=key,**report))
        return self.proof()

    def run(self,feed,*,cycles=0,interval=1,stopping=lambda:False,close=False):
        """One persistent session. Pause blocks entries, never reconciliation."""
        require(type(cycles) is int and cycles>=0 and .1<=interval<=60,'PROFILE_INTERVAL','Invalid loop bounds.')
        count=0
        self.execution.entry_permitted=lambda:not stopping() and not close
        with self.chain.unit.lanes() as lanes:
            while True:
                started=time.monotonic()
                state=self.chain.state()
                if not state['pending'] and (state['status'] in TERMINAL or stopping() or close):
                    return self.proof()
                self.execution.update_market(feed())
                if close and state['pending']:
                    self.chain.unit.reconcile(state['pending'], close=True, lanes=lanes)
                if not state['pending'] and self.execution.market.get('entry_allowed') is not True:
                    result=dict(status='hold',reason=self.execution.market.get('entry_blocking_reason') or 'LOCAL_TIME_UNVERIFIED')
                else:
                    result=self.chain.step(lanes,execute=True,allow_entry=not stopping() and not close)
                count+=1
                state=self.chain.state()
                if not state['pending'] and state['status'] in TERMINAL:
                    return self.proof()
                if cycles and count>=cycles:
                    if state['pending']:
                        return dict(run_id=self.ticket['run_id'],status='review',exposure_empty=False,
                                    reason='PENDING_PAIR',trading_authorized=False)
                    return self.proof()
                remaining=max(0,interval-(time.monotonic()-started))
                time.sleep(delay(result,remaining) if result.get('protocol')==2 else remaining)
