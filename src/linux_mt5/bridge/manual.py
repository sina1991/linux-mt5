"""Explicit, read-only broker observation for a protected chain leg."""
import time
from ..contracts import TradeError, identifier, require, positive
from ..units import manual_policy as policy, manual_ledger as ledger
from .lifecycle import terminal_control
from .time_policy import tm_profile


class Manual:
    def __init__(self, bridge, pair_id, role):
        self.bridge, self.store = bridge, bridge.store
        require(role in ('prop','personal'),'MANUAL_ROLE','Unknown role.')
        self.pair_id, self.role = identifier(pair_id), role
        i = ('prop','personal').index(role)
        pair = self.store.state('pair:'+pair_id)
        require(pair and pair.get('protocol')==2 and pair.get('chain')
                and pair['payload'].get('routing',['broker','broker'])[i]==('paper','display')[i],
                'MANUAL_ROLE','Select a protected chain leg.')
        self.order = pair['payload']['orders'][i]
        self.alias = self.order['account_id']
        self.binding = pair['payload']['binding'][i]
        self.account = bridge.config['accounts'].get(self.alias,{})
        require(self.account.get('dry_run') is True and all(self.account.get(k)==self.binding[k]
                for k in ('login','server','terminal')),'MANUAL_IDENTITY','Protected account assignment changed.')
        profile = tm_profile(self.account)
        self.offset = profile['manual_history_offset_minutes']
        self.tick_offset = profile['effective_offset_minutes']
        self.pair = pair
        self.saved = self.store.state(ledger.key(pair_id,role))
        if self.saved:
            require(self.saved['binding']==self.binding and self.saved['offset']==self.offset
                    and self.saved['account_id']==self.alias,'MANUAL_IDENTITY','Observation identity changed.')

    def read(self, op, **extra):
        require(op in ('manual_quote','manual_positions','manual_history'),'MANUAL_READ','Read only.')
        with self.bridge.terminal_lock('executor:'+self.binding['terminal']):
            require(terminal_control(self.store,self.bridge.settings,self.account).get('phase') not in
                    ('stopped','stopping','starting','stop_pending','unknown'),
                    'TERMINAL_STOPPED','Check terminal status.')
            if op=='manual_quote':
                extra['tick_offset_minutes'] = self.tick_offset
            result = self.bridge.request(self.alias,op,dict(symbol=self.order['symbol'],offset=self.offset,**extra))
        require(result.get('state')==op,'MANUAL_UNAVAILABLE','No verified response from terminal.')
        require(result.get('login')==str(self.binding['login'])
                and result.get('server')==self.binding['server']
                and result.get('currency')==self.pair['chain']['currency'],
                'MANUAL_IDENTITY','Unverified broker response.')
        return result

    def save(self, data):
        self.saved = ledger.save(self.store,self.saved,data)
        return self.saved

    def plan(self):
        require(not self.saved and not self.pair.get('closing') and self.pair['status'] in
                ('paper_open','prop_open','personal_open'),'MANUAL_PLAN','Need an active unplanned leg.')
        order = self.order
        side = order['side'].upper()
        quote = self.read('manual_quote',side=side,volume=float(order['volume']),
            bracket=dict(unit=order['unit'],side=side,stop=float(order['sl']),take=float(order['tp'])))
        now = int(time.time()*1000)
        require(now < order['expires_at']*1000,'MANUAL_EXPIRED','Signal already expired.')
        plan = dict(symbol=order['symbol'],side=order['side'],type=int(side=='SELL'),volume=order['volume'],
                    captured_ms=now,expires_ms=int(order['expires_at']*1000),
                    **{k:str(positive(quote[k],k)) for k in ('price','sl','tp')})
        sl, price, tp = (policy.number(plan[name]) for name in ('sl','price','tp'))
        require(sl < price < tp if side=='BUY' else tp < price < sl,
                'MANUAL_PLAN','Invalid quote direction.')
        link = self.pair['chain']
        return self.save(dict(status='planned',submitted=False,managed=False,
            binding=self.binding,account_id=self.alias,role=self.role,pair_id=self.pair_id,offset=self.offset,
            run_id=link['run_id'],phase=link['phase'],number=link['number'],currency=link['currency'],plan=plan))

    def find(self, volume=None):
        require(self.saved and self.saved['status']=='planned','MANUAL_PLAN','Capture a plan before trading.')
        rows = self.read('manual_positions').get('positions')
        require(isinstance(rows,list),'MANUAL_UNAVAILABLE','Missing positions.')
        return dict(status='candidates',submitted=False,managed=False,account_id=self.alias,
                    candidates=policy.candidates(self.saved['plan'],rows,volume))

    def link(self, ticket, position_id, volume=None):
        candidates = self.find(volume)['candidates']
        require(len(candidates)==1 and candidates[0]['ticket']==ticket
                and candidates[0]['position_id']==position_id,
                'MANUAL_MATCH','Need exactly one matching ticket and position ID.')
        original = candidates[0]
        result = self.observe(original)
        require(result['status']=='open' and result['current']==original,
                'MANUAL_CHANGED','Position changed during binding.')
        return self.save(dict(self.saved,original=original,
            actual_minus_plan=policy.compare(self.saved['plan'],original),**result))

    def observe(self, original):
        data = self.read('manual_history',position_id=original['position_id'])
        try:
            return policy.outcome(self.saved['plan'],original,data['positions'],data['deals'])
        except (KeyError,TypeError,ArithmeticError,ValueError):
            raise TradeError('MANUAL_HISTORY','Malformed history or position evidence.') from None

    def refresh(self):
        old = self.saved
        require(old and 'original' in old,'MANUAL_LINK','Link a ticket first.')
        if old['status']=='closed':
            return old
        try:
            result = self.observe(old['original'])
            require(result['entry_order']==old['entry_order'] and set(old['deal_ids'])<=set(result['deal_ids']),
                    'MANUAL_HISTORY','History changed or regressed.')
            if result['status']=='closed':
                result['ticket']=old['ticket']
        except TradeError as exc:
            result = dict(status='review',reason=exc.code,net=None)
        return self.save({**old,'current':None,'reason':None,**result})
