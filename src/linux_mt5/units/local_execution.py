"""Durable cash accounts on mt5-linux, distinct from broker jobs and paper P&L.

A paired chain supplies the existing risk policy and signal. One authenticated
market observation is shared by both legs. This is a local sampled-quote
ledger: it never submits to a broker, and has no broker leverage/margin,
commission or swap contract. No fills are synthesized without a fresh quote.
"""
from concurrent.futures import Future
from contextlib import contextmanager
from decimal import Decimal
import math
import time

from ..contracts import OrderIntent, require, positive
from . import emergency, latency
from .phase_policy import cash
from .reservations import check_reservation

SERVER = 'mt5-linux'


class LocalExecution:
    def __init__(self, store, accounts, source, risk_percent, *, reservation_store=None, owner=None):
        self.store, self.source = store, source
        self.risk_percent = positive(risk_percent, 'risk_percent')
        require(self.risk_percent <= 100, 'RISK_POLICY', 'Invalid local risk budget.')
        self.entry_permitted = lambda: True
        self.market = None
        self.market_received = None
        self.reservations = reservation_store or store
        self.owner = owner
        require((reservation_store is None and owner is None and len(accounts)==2)
                or (reservation_store is not None and owner and len(accounts)==1),
                'LOCAL_ACCOUNTS','Invalid cash route.')
        self.accounts = accounts
        with store.transaction():
            for account, metadata in accounts.items():
                require(account == 'local:'+metadata['login'] and metadata['currency']=='USD',
                        'LOCAL_ACCOUNT', 'Local execution currently requires USD accounts.')
                initial = dict(identity=self.identity(account), currency=metadata['currency'],
                               opening_balance=str(cash(positive(metadata['opening_balance'],'opening_balance'))))
                key = 'local-account:'+account
                previous = store.state(key)
                if previous:
                    require(all(previous[k]==v for k,v in initial.items()),
                            'LOCAL_ACCOUNT_CHANGED','Opening balance or identity changed.')
                else:
                    store.set_state(key, dict(initial,balance=initial['opening_balance'],open_request=None))
                    store.event('local.account_opened',dict(account=account,**initial))

    def identity(self, account):
        meta = self.accounts[account]
        return dict(login=meta['login'], server=SERVER, terminal=account)

    def update_market(self, value):
        """Only the runtime's authenticated feed adapter calls this port."""
        now = time.time()
        stamp = value.get('observed_unix')
        quote = value.get('quote',{})
        require(value.get('source')=='persistent_worker_live' and value.get('ok') is True
                and value.get('stale') is False and value.get('terminal_ownership_verified') is True
                and self.source==value.get('market_identity')
                and type(stamp) in (int,float) and math.isfinite(stamp) and 0<=now-stamp<=5
                and quote.get('symbol')=='XAUUSD' and quote.get('currency')=='USD'
                and quote.get('quote_asset')=='USD' and quote.get('timestamp_verified') is True,
                'LOCAL_MARKET_UNVERIFIED','Fresh authenticated USD XAUUSD quote required.')
        for name in ('bid','ask','contract_size','tick_size','minimum','maximum','step'):
            positive(quote.get(name),name)
        bid,ask,tick = (Decimal(str(quote[k])) for k in ('bid','ask','tick_size'))
        require(bid<=ask and bid%tick==ask%tick==0,'LOCAL_QUOTE','Invalid executable price grid.')
        timestamp = quote.get('tick_utc')
        require(type(timestamp) in (float,int) and math.isfinite(timestamp) and -2<=now-timestamp<=15,
                'LOCAL_QUOTE_STALE','Executable tick is stale.')
        require(Decimal(str(value.get('risk_percent')))==self.risk_percent,
                'LOCAL_RISK_POLICY_CHANGED','Risk policy changed; preserve the pinned run.')
        require(self.market is None or timestamp>=self.market['quote']['tick_utc'],
                'LOCAL_TICK_REGRESSION','Market timestamp regressed.')
        self.market, self.market_received = value, time.monotonic()

    def quote(self):
        require(self.market is not None and 0<=time.monotonic()-self.market_received<=3
                and -2<=time.time()-self.market['quote']['tick_utc']<=15,
                'LOCAL_QUOTE_STALE','No fresh quote; pending positions remain unresolved.')
        return self.market['quote']

    def entry_guard(self):
        self.quote()
        require(self.entry_permitted(),'ENTRY_PAUSED','Owner requested no new entries.')
        expiry = self.market.get('entry_expires')
        require(type(expiry) in (float,int) and math.isfinite(expiry)
                and time.time()<expiry and self.market.get('entry_allowed') is True,
                'LOCAL_TIME_UNVERIFIED','Current Time Manager entry evidence required.')
        emergency.allow_entry(self.store)

    def account(self, account):
        value = self.store.state('local-account:'+account)
        hold = self.store.state('mixed-owner:'+account)
        require(hold==self.owner,'ACCOUNT_RESERVED','Internal account held by another run.')
        require(value and value['identity']==self.identity(account),'LOCAL_ACCOUNT_CHANGED','Local identity mismatch.')
        return value

    def idle(self, account):
        require(self.account(account)['open_request'] is None,'ACCOUNT_BUSY','Local exposure is unresolved.')

    def order_record(self, request_id):
        return self.store.state('local-order:'+request_id)

    def mark(self, record):
        q = self.quote()
        require(str(Decimal(str(q['contract_size'])))==record['contract_size'],
                'LOCAL_CONTRACT_CHANGED','Instrument specification changed.')
        require(q['tick_utc']>=record['opened_tick'],'LOCAL_TICK_REGRESSION','Tick precedes opening receipt.')
        buy = record['intent']['side']=='buy'
        price = Decimal(str(q['bid' if buy else 'ask']))
        net = (price-Decimal(record['entry']))*Decimal(record['contract_size'])*Decimal(record['intent']['volume'])
        return price, cash(net if buy else -net)

    def probe(self, account):
        state = self.account(account)
        balance = Decimal(state['balance'])
        floating = Decimal(0)
        if state['open_request']:
            record = self.order_record(state['open_request'])
            require(record and record['status']=='filled' and not record['closed'],
                    'LOCAL_LEDGER_REVIEW','Open local receipt is missing.')
            floating = self.mark(record)[1]
        return dict(self.identity(account),currency=state['currency'],connected=True,
                    balance=str(balance),equity=str(cash(balance+floating)),kind='internal')

    def validate_order(self, order):
        self.entry_guard()
        order.validate()
        require(order.symbol=='XAUUSD' and order.unit=='cash','LOCAL_ORDER','Cash brackets for XAUUSD required.')
        q = self.quote()
        volume = positive(order.volume,'volume')
        step = Decimal(str(q['step']))
        require(Decimal(str(q['minimum']))<=volume<=Decimal(str(q['maximum'])) and volume%step==0,
                'LOCAL_VOLUME','Volume not on current instrument grid.')
        self.idle(order.account_id)
        balance = Decimal(self.account(order.account_id)['balance'])
        sl,tp = (positive(v,'cash bracket') for v in (order.sl,order.tp))
        require(cash(sl)==sl and cash(tp)==tp and sl<=balance*self.risk_percent/100,
                'LOCAL_RISK','Cash bracket exceeds local account risk policy.')
        contract = Decimal(str(q['contract_size']))
        spread = cash((Decimal(str(q['ask']))-Decimal(str(q['bid'])))*contract*volume)
        require(spread<sl,'LOCAL_SPREAD','Spread exhausts cash stop.')
        return q

    def entry(self, order, pair_id, preview, fault):
        require(fault=='none' and order.request_id.rsplit(':',1)[0]==pair_id,
                'LOCAL_ORDER','Invalid pair request.')
        canonical=order.payload()
        if not preview:
            previous=self.order_record(order.request_id)
            if previous:
                require(previous['intent']==canonical,'REQUEST_CONFLICT','Local request ID reused.')
                return dict(previous,replayed=True)
        q=self.validate_order(order)
        if preview:
            return dict(status='validated',submitted=False,kind='internal')
        with self.store.transaction():
            # Cash entry and receipt are one commit. No automatic resend.
            previous=self.order_record(order.request_id)
            if previous:
                require(previous['intent']==canonical,'REQUEST_CONFLICT','Local request ID reused.')
                return dict(previous,replayed=True)
            self.validate_order(order)
            check_reservation(self.reservations,order.account_id,pair_id)
            pair=self.reservations.state('pair:'+pair_id)
            require(pair and canonical in pair['payload']['orders'] and pair['status']=='opening',
                    'LOCAL_RESERVATION','Require exact durable pair reservation.')
            account=self.account(order.account_id)
            value=dict(intent=canonical, status='filled',kind='internal',submitted=False,
                       ticket='LOCAL:'+order.request_id,closed=False,
                       entry=str(q['ask' if order.side=='buy' else 'bid']),
                       contract_size=str(Decimal(str(q['contract_size']))),
                       opened_tick=q['tick_utc'],opened_at=time.time())
            account['open_request']=order.request_id
            self.store.set_state('local-order:'+order.request_id,value)
            self.store.set_state('local-account:'+order.account_id,account)
            self.store.event('local.opened',value)
            return value

    def observe(self, order, force=False):
        with self.store.transaction():
            value=self.order_record(order.request_id)
            if value is None:
                # An absent local atomic receipt is evidence of no local fill;
                # unlike a broker timeout there is no external side effect.
                return dict(status='rejected',submitted=False,kind='internal')
            require(value['intent']==order.payload(),'REQUEST_CONFLICT','Local receipt identity mismatch.')
            if value['closed']:
                return value
            price,net=self.mark(value)
            reason = 'sl' if net<=-Decimal(order.sl) else 'tp' if net>=Decimal(order.tp) else 'exit' if force else None
            if reason:
                account=self.account(order.account_id)
                require(account['open_request']==order.request_id,'LOCAL_LEDGER_REVIEW','Local position ownership changed.')
                account.update(balance=str(cash(Decimal(account['balance'])+net)),open_request=None)
                value.update(closed=True,net=float(net),exit_price=str(price),closed_at_ms=int(time.time()*1000),
                             closed_tick=self.quote()['tick_utc'],reason=reason)
                self.store.set_state('local-account:'+order.account_id, account)
                self.store.set_state('local-order:'+order.request_id,value)
                self.store.event('local.closed',value)
            return value if reason else dict(value,floating=float(net))

    def exit(self, order, ticket, request_id):
        require(ticket=='LOCAL:'+order.request_id and request_id==order.request_id+':exit',
                'LOCAL_ORDER','Unexpected local exit identity.')
        require(self.order_record(order.request_id) is not None,'LOCAL_LEDGER_REVIEW','Missing entry receipt.')
        return self.observe(order,force=True)

    def read(self, account, operation, payload=None):
        if operation=='exposure':
            return dict(self.exposure(account),state='exposure')
        if operation=='probe':
            return self.probe(account)
        if operation=='bars_m1':
            self.quote()
            bars=self.market.get('bars')
            require(isinstance(bars,list) and bars,'BARS_UNAVAILABLE','No verified candles.')
            return dict(state='bars_m1',bars=bars)
        raise ValueError('unsupported local read')

    def exposure(self, account):
        state=self.account(account)
        require(state['open_request'] is None,'LOCAL_EXPOSURE','Local position still open.')
        # Proof is derived from the durable account state, not market UI.
        return dict(identity=self.identity(account), balance=state['balance'],currency=state['currency'],
                    positions=0,orders=0,source='local_ledger',kind='internal')

    @contextmanager
    def lanes(self):
        # Local ledger operations are short SQLite transactions; no remote I/O
        # and no need for two competing writers or a process per order.
        yield [LocalLane(self),LocalLane(self)]


class LocalLane:
    def __init__(self, execution):
        self.execution=execution
        self.timing={}

    def call(self, operation,*args):
        future=Future()
        try:
            self.timing={}
            fn=getattr(self.execution,operation)
            value=latency.measure(self.timing,fn,*args) if operation in ('entry','exit') else fn(*args)
            future.set_result(value)
        except Exception as error:
            future.set_exception(error)
        return future
