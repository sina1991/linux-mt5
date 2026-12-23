"""Non-executable snapshots, isolated from trading receipts and phase accounting."""
from decimal import Decimal
import time
from ..contracts import identifier, require
from .lifecycle import terminal_control


class Preview:
    def __init__(self, bridge, executor):
        self.bridge, self.executor = bridge, executor
        self.store = bridge.store

    def check(self, intent, *, save=False):
        result = self.executor.entry(intent, dry_run=True)
        require(result.get('status')=='validated', 'PREVIEW_CONFLICT','Choose a fresh preview ID.')
        snapshot = dict(result, captured_at=time.time(), saved=save)
        if save:
            key = 'preview:'+intent.request_id
            with self.store.transaction():
                require(self.store.state(key) is None,'PREVIEW_CONFLICT','Preview ID already exists.')
                self.store.set_state(key, dict(snapshot,identity=self.executor.identity(intent.account_id)))
        return snapshot

    def compare(self, alias, key, ticket):
        require(ticket > 0,'INVALID_TICKET','Use an open position ticket.')
        saved = self.store.state('preview:'+identifier(key))
        require(saved and saved['intent']['account_id']==alias,'PREVIEW_NOT_FOUND','Check account and preview ID.')
        identity = self.executor.identity(alias)
        require(identity==saved['identity'],'IDENTITY_CHANGED','Preview belongs to another assignment.')
        with self.bridge.terminal_lock('executor:'+identity['terminal']):
            entry = self.bridge.config['accounts'][alias]
            require(terminal_control(self.store,self.bridge.settings,entry).get('phase') not in
                    ('stopped','stopping','starting','stop_pending','unknown'),
                    'TERMINAL_STOPPED','Check terminal status before comparing.')
            data = self.bridge.request(alias,'positions')
        require(data.get('state')=='positions' and isinstance(data.get('positions'),list),
                'POSITIONS_UNAVAILABLE','No verified positions response.')
        matches = [p for p in data['positions'] if p.get('ticket')==ticket]
        require(len(matches)==1,'POSITION_NOT_OBSERVED','No unique open position. Closure is unconfirmed.')
        actual = matches[0]
        intent, report = saved['intent'], saved['broker_check']
        require(actual.get('type') in (0,1) and all(report.get(k) is not None for k in ('entry_price','sl','tp')),
                'PREVIEW_INCOMPLETE','Missing quote or bracket data.')
        expected = dict(symbol=intent['symbol'],side=intent['side'], volume=intent['volume'],
                        price=report['entry_price'], sl=report['sl'], tp=report['tp'])
        actual = dict(actual,side=('buy','sell')[actual['type']])
        diff = {k:str(Decimal(str(actual[k]))-Decimal(str(expected[k]))) for k in ('price','volume','sl','tp')}
        now = time.time()
        return dict(status='observed',submitted=False,managed=False,request_id=key,account_id=alias,
                    captured_at=saved['captured_at'],observed_at=now,expired=now>=intent['expires_at'],
                    planned=expected,position=actual,actual_minus_plan=diff,
                    matches={k:actual[k]==expected[k] for k in ('symbol','side')})
