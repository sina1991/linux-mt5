"""Private broker-only run contract. No launcher, credentials or permission changes.

The trusted runtime must supply an independent entry gate and authenticated
exposure reader. The currently installed root launcher cannot create this route.
"""
from copy import deepcopy
import hashlib
import json
import math
import time
from decimal import Decimal

from ..contracts import identifier, positive, require
from ..units.chain import Chain
from ..units.data import encode
from ..units.reservations import check_reservation
from .phase_progress import verified_receipt


class BrokerProfileRun:
    def __init__(self, bridge, ticket, *, entry_authorized, exposures):
        self.bridge, self.store = bridge, bridge.store
        self.entry_authorized, self.exposures = entry_authorized, exposures
        require(ticket['backend']=='broker' and ticket['mode']=='full_automatic'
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
        aliases = [identifier(record['alias']) for record in self.records]
        require(len(set(aliases))==2,'PROFILE_BINDING_CHANGED','Distinct terminal accounts required.')
        self.chain = Chain(bridge, dict(spec, **dict(zip(roles,aliases))),
                           owner_run=self.run_id, entry_authorized=lambda:entry_authorized() is True)
        self.pin = 'profile-broker-run:' + self.run_id
        self.value = dict(digest=hashlib.sha256(encode(ticket).encode()).hexdigest(),
                          fingerprint=self.chain.ledger.fingerprint, context=context)
        self.holds = {a:dict(run_id=self.run_id, fingerprint=self.value['fingerprint'], identity=b)
                      for a,b in zip(aliases,self.chain.binding)}
        self._identity()
        with self.chain.unit.lock('profile-run-'+self.run_id):
            old = self.store.state(self.pin)
            if old is not None:
                self._held()
            else:
                require(entry_authorized() is True,'ENTRY_NOT_AUTHORIZED','Broker run not authorized.')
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

    def _identity(self):
        require(positive(self.ticket['risk_percent'],'risk_percent')==positive(self.bridge.config.get('risk_percent'),'risk_percent'),
                'RISK_POLICY','Configured broker risk policy changed.')
        for alias, record, binding in zip(self.chain.accounts,self.records,self.chain.binding):
            config = self.bridge.config['accounts'].get(alias,{})
            require(config.get('dry_run') is False
                    and all(config.get(k)==record.get(k)==binding[k] for k in ('login','server','terminal')),
                    'PROFILE_BINDING_CHANGED','Broker account identity or authorization changed.')

    def _held(self):
        self._identity()
        require(self.store.state(self.pin)==self.value and self.store.state(self.chain.ledger.key) is not None
                and all(self.store.state('profile-broker-owner:'+a)==hold for a,hold in self.holds.items()),
                'PROFILE_RUN_CHANGED','Durable broker ownership missing or changed.')

    def _idle_jobs(self, alias):
        require(not self.store.db.execute(
            "SELECT 1 FROM broker_jobs WHERE account=? AND state NOT IN ('closed','rejected','cancelled')",
            (alias,)).fetchone(),'ACCOUNT_BUSY','Unresolved broker job.')
        # Legacy/raw transport requests can exist without a corresponding executor job.
        for row in self.store.db.execute("SELECT payload,result FROM broker_requests WHERE json_extract(payload,'$.account_id')=?",(alias,)):
            result = json.loads(row['result'])
            require(result.get('state') in ('filled','closed','rejected','time_blocked','daily_blocked','guard_skipped'),
                    'ACCOUNT_BUSY','Unresolved transport receipt.')

    def _empty(self, observations, state):
        require(isinstance(observations,(tuple,list)) and len(observations)==2,
                'PHASE_EXPOSURE_UNVERIFIED','Both authenticated observations required.')
        now = time.time()
        for role, expected, observation in zip(('prop','personal'),self.chain.binding,observations):
            identity, exposure = observation.get('identity',{}), observation.get('exposure',{})
            stamp = observation.get('observed_unix')
            require(observation.get('ok') is True and observation.get('stale') is False
                    and observation.get('source')=='persistent_worker_live'
                    and observation.get('terminal_ownership_verified') is True
                    and type(stamp) in (float,int) and math.isfinite(stamp) and 0<=now-stamp<=5
                    and identity.get('connected') is True and identity.get('verified') is True
                    and identity.get('dry_run') is False and identity.get('currency')==self.chain.config['currency']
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
                                 self.chain.ledger.fingerprint,self.chain.binding,observations)
        # Verify actual executor and transport receipts as well as chain accounting.
        pair = self.store.state('pair:'+state['last_pair'])
        from ..bridge.evidence import transport_receipt
        for order, observed in zip(pair['payload']['orders'],pair['observed']):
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

        A crash or mismatched acknowledgment retains both holds. The existing
        root launcher does not expose this port. Never call with browser data.
        """
        require(callable(durable_publisher),'PROFILE_PUBLISHER_REQUIRED','Trusted publication required.')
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
