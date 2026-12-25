"""Pinned broker session and durable Core publication outbox."""
from copy import deepcopy
import hashlib
import json
import math
import time
from decimal import Decimal

from ..contracts import identifier, positive, require
from ..units.chain import Chain
from ..units.data import encode
from ..units.recovery import delay
from ..units.reservations import check_reservation
from .phase_progress import verified_receipt


class BrokerProfileRun:
    def __init__(self, bridge, ticket, *, entry_authorized, exposures, local_store=None, feed=None, observer_only=False):
        self.observer_only = observer_only
        self.bridge, self.store = bridge, bridge.store
        self.entry_authorized, self.exposures = entry_authorized, exposures
        require(ticket['backend'] in ('broker','mixed') and ticket['mode']=='full_automatic'
                and callable(entry_authorized) and callable(exposures),
                'PROFILE_ROUTE','Trusted broker runtime required.')
        ticket = deepcopy(ticket)
        self.ticket = ticket
        require(positive(ticket['risk_percent'],'risk_percent')==positive(bridge.config.get('risk_percent'),'risk_percent'),
                'RISK_POLICY','Pinned risk policy must match configured broker policy.')
        self.run_id = identifier(ticket['run_id'])
        context, spec = ticket['context'], ticket['spec']
        roles = ('prop','personal')
        require(context['profile'] in ('blue','yellow') and set(context['accounts'])==set(roles)
                and spec['phase']==context['phase'] and spec['config']['run_id']==self.run_id
                and all(spec[r]==context['accounts'][r] for r in roles)
                and len(set(context['accounts'].values()))==2
                and set(ticket['accounts'])==set(context['accounts'].values()),
                'PROFILE_BINDING_CHANGED','Mismatched pinned run.')
        self.records = [ticket['accounts'][context['accounts'][r]] for r in roles]
        numbers = [context['accounts'][r] for r in roles]
        mixed = ticket['backend']=='mixed'
        require(sum(n.startswith('local:') for n in numbers)==int(mixed),
                'PROFILE_ROUTE','Backend and account slots disagree.')
        aliases = [identifier(n if n.startswith('local:') else record['alias'])
                   for n,record in zip(numbers,self.records)]
        require(len(set(aliases))==2,'PROFILE_BINDING_CHANGED','Distinct terminal accounts required.')
        self.mixed = None
        if mixed:
            from ..units.mixed_execution import MixedExecution
            self.mixed = MixedExecution(bridge,local_store,ticket,aliases,feed,
                                        lambda:entry_authorized() is True)
            def combined(accounts):
                live = exposures((self.mixed.broker_id,))
                require(len(live)==1,'PHASE_EXPOSURE_UNVERIFIED','One authenticated broker required.')
                return [self.mixed.local.exposure(a) if a==self.mixed.local_id else live[0] for a in accounts]
            self.exposures = combined
        self.chain = Chain(None if mixed else bridge, dict(spec, **dict(zip(roles,aliases))),
                           execution=self.mixed,owner_run=self.run_id, entry_authorized=lambda:entry_authorized() is True)
        self.pin = 'profile-broker-run:' + self.run_id
        self.value = dict(digest=hashlib.sha256(encode(ticket).encode()).hexdigest(),
                          fingerprint=self.chain.ledger.fingerprint, context=context)
        self.holds = {a:dict(run_id=self.run_id, fingerprint=self.value['fingerprint'], identity=b)
                      for a,b in zip(aliases,self.chain.binding)}
        self._identity()
        with self.chain.unit.lock('profile-run-'+self.run_id):
            old = self.store.state(self.pin)
            require(self.store.state(self.pin+":outbox") is None,"PROFILE_FINISH_REQUIRED","Publication pending.")
            if old is not None:
                require(old==self.value,'PROFILE_RUN_CHANGED','Durable broker ownership missing or changed.')
                if self.mixed:
                    self.mixed.claim()
                self._held()
            else:
                require(entry_authorized() is True,'ENTRY_NOT_AUTHORIZED','Broker run not authorized.')
                if self.mixed:
                    self.mixed.local.owner = None
                observations = self.exposures(tuple(aliases))
                self._empty(observations, self.chain.state())
                with self.store.transaction():
                    require(self.store.state(self.pin) is None and self.store.state(self.chain.ledger.key) is None
                            and entry_authorized() is True,'PROFILE_RUN_CONFLICT','Run already used or authorization withdrawn.')
                    for alias in aliases:
                        check_reservation(self.store,alias,None)
                        self._idle_jobs(alias)
                    self.store.set_state(self.pin,self.value)
                    self.store.set_state(self.chain.ledger.key,self.chain.state())
                    for alias,hold in self.holds.items():
                        self.store.set_state('profile-broker-owner:'+alias,hold)
                    self.store.event('profile.broker_pinned',self.value)
                if self.mixed:
                    self.mixed.claim()

    def _identity(self):
        require(positive(self.ticket['risk_percent'],'risk_percent')==positive(self.bridge.config.get('risk_percent'),'risk_percent'),
                'RISK_POLICY','Configured broker risk policy changed.')
        for alias, record, binding in zip(self.chain.accounts,self.records,self.chain.binding):
            if self.mixed and alias==self.mixed.local_id:
                continue
            config = self.bridge.config['accounts'].get(alias,{})
            require(config.get('dry_run') is False
                    and all(config.get(k)==record.get(k)==binding[k] for k in ('login','server','terminal')),
                    'PROFILE_BINDING_CHANGED','Broker account identity or authorization changed.')

    def _held(self):
        self._identity()
        if self.mixed:
            self.mixed.local.account(self.mixed.local_id)
        require(self.store.state(self.pin+':outbox') is None
                and self.store.state(self.pin)==self.value and self.store.state(self.chain.ledger.key) is not None
                and all(self.store.state('profile-broker-owner:'+a)==hold for a,hold in self.holds.items()),
                'PROFILE_RUN_CHANGED','Durable broker ownership missing or changed.')

    def _idle_jobs(self, alias):
        require(not self.store.db.execute(
            "SELECT 1 FROM broker_jobs WHERE account=? AND state NOT IN ('closed','rejected','cancelled')",
            (alias,)).fetchone(),'ACCOUNT_BUSY','Unresolved broker job.')
        # Legacy/raw transport requests can exist without a corresponding executor job.
        for row in self.store.db.execute("SELECT id,payload,result FROM broker_requests WHERE json_extract(payload,'$.account_id')=?",(alias,)):
            result = json.loads(row['result'])
            if result.get('status')=='review' and self.store.state('resolved-transport:'+row['id'])=={
                    k:row[k] for k in ('payload','result')}:
                continue
            require(result.get('state') in ('filled','closed','rejected','time_blocked','daily_blocked','guard_skipped'),
                    'ACCOUNT_BUSY','Unresolved transport receipt.')

    def _empty(self, observations, state):
        require(isinstance(observations,(tuple,list)) and len(observations)==2,
                'PHASE_EXPOSURE_UNVERIFIED','Both authenticated observations required.')
        now = time.time()
        for role, expected, observation in zip(('prop','personal'),self.chain.binding,observations):
            if self.mixed and expected['terminal']==self.mixed.local_id:
                require(observation==self.mixed.local.exposure(self.mixed.local_id)
                        and Decimal(observation['balance'])==Decimal(state[role+'_balance']),
                        'PHASE_BALANCE_MISMATCH','Internal cash balance changed.')
                continue
            identity, exposure = observation.get('identity',{}), observation.get('exposure',{})
            stamp = observation.get('observed_unix')
            require(observation.get('ok') is True and observation.get('stale') is False
                    and observation.get('source')=='persistent_worker_live'
                    and observation.get('terminal_ownership_verified') is True
                    and type(stamp) in (float,int) and math.isfinite(stamp) and 0<=now-stamp<=5
                    and identity.get('connected') is True and identity.get('verified') is True
                    and identity.get('dry_run') is self.observer_only and identity.get('currency')==self.chain.config['currency']
                    and all(identity.get(k)==expected[k] for k in ('login','server','terminal'))
                    and all(type(exposure.get(k)) is int and exposure[k]==0 for k in ('positions','orders')),
                    'PHASE_EXPOSURE_UNVERIFIED','Fresh empty owned broker accounts required.')
            require(Decimal(str(identity['balance']))==Decimal(state[role+'_balance'])
                    and Decimal(str(identity['equity']))==Decimal(state[role+'_balance']),
                    'PHASE_BALANCE_MISMATCH','Empty account funds disagree with ledger.')
        return observations

    def step(self, lanes, *, allow_entry=True):
        with self.chain.unit.lock('profile-run-'+self.run_id):
            self._held()
            if self.mixed:
                self.mixed.refresh(self.chain.state()['pending'])
            return self.chain.step(lanes,execute=True,allow_entry=allow_entry)

    def proof(self):
        """Read committed broker settlement, with ownership held until publication."""
        with self.chain.unit.lock('profile-run-'+self.run_id):
            return self._proof()

    def _proof(self):
        self._held()
        state = self.chain.state()
        require(state['pending'] is None,'CHAIN_PENDING','Settlement still pending.')
        for alias in self.chain.accounts:
            self._idle_jobs(alias)
        observations = self._empty(self.exposures(tuple(self.chain.accounts)),state)
        require(not any(set(self.chain.accounts) & {p.get('prop'),p.get('personal')}
                        for p in self.store.active_pairs()),'ACCOUNT_RESERVED','Unresolved pair.')
        proof = verified_receipt(self.store,self.chain.config,self.ticket['context'],
                                 self.chain.ledger.fingerprint,self.chain.binding,observations,observer_only=self.observer_only,local=self.mixed.local if self.mixed else None)
        # Verify actual executor and transport receipts as well as chain accounting.
        pair = self.store.state('pair:'+state['last_pair'])
        from ..bridge.evidence import transport_receipt
        for order, observed in zip(pair['payload']['orders'],pair['observed']):
            if self.mixed and order['account_id']==self.mixed.local_id:
                continue
            job = self.store.db.execute("SELECT * FROM broker_jobs WHERE id=? AND account=? AND state='closed'",
                                        (order['request_id'],order['account_id'])).fetchone()
            require(job is not None and json.loads(job['result'])==observed.get('receipt'),
                    'PHASE_SETTLEMENT_UNVERIFIED','Missing or conflicting broker job.')
            original, execution = json.loads(job['payload']),json.loads(job['execution'])
            receipt = transport_receipt(self.store,job,original,execution)
            require(original['action']=='entry' and original['pair_id']==pair['request_id']
                    and original['intent']=={k:v for k,v in order.items() if k!='expires_at'}
                    and original['identity']==self.holds[order['account_id']]['identity']
                    and receipt and receipt.get('state')=='filled' and receipt.get('submitted') is not False
                    and receipt.get('position')==observed['receipt'].get('position')
                    and receipt.get('order_id')==observed['receipt'].get('order_id'),
                    'PHASE_SETTLEMENT_UNVERIFIED','Missing exact transport acknowledgment.')
        return proof


    def publish(self, durable_publisher):
        """Trusted private publisher must persist the exact proof idempotently.

        A crash or mismatched acknowledgment retains both holds. The legacy
        callback is separate from the root outbox. Never call with browser data.
        """
        require(not self.mixed and callable(durable_publisher),'PROFILE_PUBLISHER_REQUIRED','Trusted publication required.')
        with self.chain.unit.lock('profile-run-'+self.run_id):
            proof = self._proof()
            acknowledgment = durable_publisher(deepcopy(proof))
            require(acknowledgment==proof['settlement_id'],
                    'PROFILE_PUBLICATION_UNVERIFIED','Exact durable acknowledgment required.')
            with self.store.transaction():
                self._held()
                self.store.set_state(self.pin,dict(self.value,published=proof['settlement_id']))
                for alias in self.chain.accounts:
                    self.store.set_state('profile-broker-owner:'+alias,None)
                self.store.event('profile.broker_published',proof)
            return proof

    def session(self, *, cycles=0, stopping=lambda:False, action='resume', interval=1):
        """Keep both lanes warm. Recovery and stop never admit a fresh pair."""
        require(action in ('start','resume','recover','stop','finish','close')
                and type(cycles) is int and cycles>=0 and .1<=interval<=60,
                'PROFILE_REQUEST','Invalid broker session.')
        drain = action not in ('start','resume')
        count = 0
        with self.chain.unit.lanes() as lanes:
            while True:
                started = time.monotonic()
                state = self.chain.state()
                if not state['pending']:
                    if (drain or stopping() or self.entry_authorized() is not True
                            or state['status'] not in ('active','day_limit') or cycles and count>=cycles):
                        return self.snapshot(end=action in ('stop','finish'))
                elif action=='finish' or cycles and count>=cycles:
                    break
                if state['pending'] and action=='close':
                    with self.chain.unit.lock('profile-run-'+self.run_id):
                        self._held()
                        if self.mixed:
                            self.mixed.refresh(True)
                        self.chain.unit.reconcile(state['pending'],close=True,lanes=lanes)
                result = self.step(lanes,allow_entry=not drain and not stopping())
                count += 1
                if result.get('reason') in ('BOTH_REJECTED','PAIR_RESOLUTION_REQUIRED'):
                    break
                state = self.chain.state()
                if cycles and count>=cycles or not state['pending'] and (
                        drain or stopping() or state['status'] not in ('active','day_limit')):
                    continue
                remaining = max(0,interval-(time.monotonic()-started))
                time.sleep(delay(result,remaining) if result.get('protocol')==2 else remaining)
        return dict(run_id=self.run_id,status='review',exposure_empty=False,
                    reason='PENDING_PAIR',trading_authorized=False)

    def resolve_failed(self):
        from ..units.resolution import archive_profile
        with self.chain.unit.lock('profile-run-'+self.run_id):
            self._held()
            if self.chain.state()['pending']:
                archive_profile(self.chain,self.mixed.local if self.mixed else None,
                                lambda state:self._empty(self.exposures(tuple(self.chain.accounts)),state))
            else:
                require(self.chain.state().get('reason')=='FAILED_PAIR_ARCHIVED',
                        'RESOLUTION_PENDING','No failed pair to resolve.')
        return self.snapshot()

    def snapshot(self, *, end=False):
        with self.chain.unit.lock('profile-run-'+self.run_id):
            self._held()
            state = self.chain.state()
            require(not state['pending'],'CHAIN_PENDING','Settlement still pending.')
            proof = None
            if state['status']=='passed':
                proof = self._proof()
            else:
                for alias in self.chain.accounts:
                    self._idle_jobs(alias)
                require(not any(set(self.chain.accounts) & {p.get('prop'),p.get('personal')}
                                for p in self.store.active_pairs()),'ACCOUNT_RESERVED','Unresolved pair.')
                self._empty(self.exposures(tuple(self.chain.accounts)),state)
            if end and state['status'] in ('active','day_limit'):
                state.update(status='ended',reason='OWNER_ENDED')
            result = dict(run_id=self.run_id,context=self.ticket['context'],status=state['status'],
                          count=state['count'],fingerprint=self.value['fingerprint'],
                          balances={number:format(Decimal(state[role+'_balance']),'.2f') for role,number in
                                    self.ticket['context']['accounts'].items()},
                          exposure_empty=True,settlement=proof,trading_authorized=False)
            if state['status'] in ('passed','ended','failed','exhausted'):
                with self.store.transaction():
                    self._held()
                    require(self.store.state(self.pin+':outbox') is None,
                            'PROFILE_FINISH_REQUIRED','Publication pending.')
                    self.store.set_state(self.chain.ledger.key,state)
                    self.store.set_state(self.pin+':outbox',dict(result=result,holds=self.holds))
                    self.store.event('profile.broker_finalizing',result)
            return result


def publication(store,ticket,ack=None,*,local_store=None):
    if ticket['backend']!='mixed':
        return _publication(store,ticket,ack)
    from ..units.mixed_execution import release_cash
    require(local_store is not None,'PROFILE_ROUTE','Internal ledger required.')
    account, = [a for a in ticket['accounts'] if a.startswith('local:')]
    with local_store.transaction():
        release = local_store.state('mixed-release:'+ticket['run_id'])
        result = _publication(store,ticket)
        if release is None:
            cash = local_store.state('local-account:'+account)
            require(local_store.state('mixed-owner:'+account)==ticket['run_id'] and cash
                    and cash['identity']['terminal']==account and cash['open_request'] is None
                    and cash['balance']==result['balances'][account],
                    'PROFILE_PUBLICATION_UNVERIFIED','Internal ledger changed before publication.')
        else:
            require(release==[account,hashlib.sha256(encode(result).encode()).hexdigest()],
                    'PROFILE_PUBLICATION_UNVERIFIED','Conflicting cash receipt.')
        if ack is not None:
            result = _publication(store,ticket,ack)
            release_cash(local_store,account,ticket['run_id'],ack)
        return result


def _publication(store,ticket,ack=None):
    """Recover a committed result or consume the exact root acknowledgment once."""
    run_id = identifier(ticket['run_id'])
    pin = 'profile-broker-run:'+run_id
    with store.transaction():
        value = store.state(pin)
        box = store.state(pin+':outbox')
        require(value and value['digest']==hashlib.sha256(encode(ticket).encode()).hexdigest()
                and box and box['result']['context']==ticket['context']
                and box['result']['run_id']==run_id,'PROFILE_PUBLICATION_UNVERIFIED','No matching result.')
        result = box['result']
        state = store.state('chain:'+run_id)
        require(state and state['fingerprint']==value['fingerprint']==result['fingerprint']
                and state['status']==result['status'] and state['pending'] is None
                and state['count']==result['count'] and state['status'] in ('passed','ended','failed','exhausted')
                and set(box['holds'])==set(state['accounts']) and len(box['holds'])==2,
                'PROFILE_PUBLICATION_UNVERIFIED','Core state changed.')
        if 'published' not in value:
            require(all(hold['run_id']==run_id and store.state('profile-broker-owner:'+alias)==hold
                        for alias,hold in box['holds'].items()),'PROFILE_RUN_CHANGED','Durable broker ownership changed.')
        if ack is None:
            return result
        digest = hashlib.sha256(encode(result).encode()).hexdigest()
        require(ack==digest,'PROFILE_PUBLICATION_UNVERIFIED','Wrong publication acknowledgment.')
        if 'published' in value:
            require(value['published']==digest,'PROFILE_PUBLICATION_UNVERIFIED','Conflicting publication.')
        else:
            for alias in box['holds']:
                store.set_state('profile-broker-owner:'+alias,None)
            store.set_state(pin,dict(value,published=digest))
            store.event('profile.broker_acknowledged',dict(run_id=run_id,digest=digest))
        return dict(ok=True,ack=digest,trading_authorized=False)
