"""Read-only deployment adapter using Bridge's existing worker_factory contract."""
from linux_mt5.bridge.transport import TerminalWorker

AUDIT_SOURCE=r'''
_rc91_base_execute = execute
_rc91_authenticated_identity = None
def execute(mt, c, op, p):
    if op not in ('probe','configuration','exposure','positions','observer_orders','observer_history','bars_m1','time_tick'):
        raise ValidationError('RC91_READ_ONLY')
    global _rc91_authenticated_identity
    if op == 'probe':
        identity=(c['login'],c['server'],c['password'],c.get('connection_generation'))
        if _rc91_authenticated_identity != identity:
            if not mt.login(int(c['login']),password=c['password'],server=c['server'],timeout=8000):
                raise ValidationError('RC91_AUTHENTICATION_FAILED')
            _rc91_authenticated_identity=identity
    if op in ('observer_orders','observer_history','bars_m1','time_tick'):
        account(mt,c,probe=True)
        if op == 'observer_orders':
            rows=mt.orders_get()
            if rows is None or len(rows)>200:
                raise ValidationError('ORDERS_UNAVAILABLE_OR_LIMIT')
            result=dict(state=op,orders=[dict(ticket=int(x.ticket),symbol=x.symbol,type=int(x.type),
                volume=x.volume_current,price=x.price_open,sl=x.sl,tp=x.tp) for x in rows])
        else:
            end=int(time.time())
            rows=mt.history_deals_get(end-86400,end)
            if rows is None or len(rows)>200:
                raise ValidationError('HISTORY_UNAVAILABLE_OR_LIMIT')
            result=dict(state=op,window_seconds=86400,history=[dict(ticket=int(x.ticket),
                position_id=int(x.position_id),symbol=x.symbol,type=int(x.type),entry=int(x.entry),
                volume=x.volume,price=x.price,profit=x.profit,commission=x.commission,
                swap=x.swap,fee=x.fee,raw_broker_time=int(x.time)) for x in rows])
        account(mt,c,probe=True)
        return result
    if op == 'configuration' and p.get('rc91_fast_snapshot') is True:
        account(mt,c,probe=True)
        if p.get('symbol') != 'XAUUSD' or not mt.symbol_select('XAUUSD',True):
            raise ValidationError('SYMBOL_SELECT_FAILED')
        meta=mt.symbol_info('XAUUSD'); info=mt.terminal_info(); a=mt.account_info()
        if meta is None:
            raise ValidationError('SYMBOL_SPEC_UNAVAILABLE')
        result=dict(state='configuration',symbols=['XAUUSD'],currency=a.currency,
                    contract_size=meta.trade_contract_size,base_asset=meta.currency_base,
                    quote_asset=meta.currency_profit,minimum=meta.volume_min,
                    maximum=meta.volume_max,step=meta.volume_step,
                    terminal_trading=bool(info and info.trade_allowed),
                    python_api=bool(info and not info.tradeapi_disabled),
                    account_trading=bool(a.trade_allowed and a.trade_expert))
        tick=mt.symbol_info_tick('XAUUSD')
        if tick is not None:
            raw=time.time()-tick.time
            result.update(bid=tick.bid,ask=tick.ask,raw_age=round(raw,2),
                          adjusted_age=round(raw+p.get('tick_offset_minutes',0)*60,2))
    else:
        result = _rc91_base_execute(mt,c,op,p)
    if op == 'probe':
        a=mt.account_info()
        if not a.trade_allowed:
            raise ValidationError('MASTER_ACCESS_REQUIRED')
        result.update(margin=a.margin, free_margin=a.margin_free,
                      margin_level=a.margin_level, leverage=int(a.leverage),
                      margin_mode=int(a.margin_mode),
                      hedging_mode=a.margin_mode==mt.ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
    elif op == 'configuration':
        meta=mt.symbol_info(p['symbol'])
        if meta is not None:
            result.update(tick_size=meta.trade_tick_size,tick_value=meta.trade_tick_value,
                          tick_value_profit=meta.trade_tick_value_profit,
                          tick_value_loss=meta.trade_tick_value_loss,
                          spread_points=meta.spread,spread_floating=bool(meta.spread_float),
                          point=meta.point,digits=int(meta.digits))
        tick=mt.symbol_info_tick(p['symbol'])
        if tick is not None:
            result.update(tick_time=int(tick.time),tick_time_msc=int(tick.time_msc),
                          bid=tick.bid,ask=tick.ask,spread_price=tick.ask-tick.bid)
        result.update(tick_offset_minutes_configured=p.get('tick_offset_minutes',0),
                      offset_independently_verified=False)
    return result
'''

class ReadOnlyAuditWorker(TerminalWorker):
    def __init__(self,command):
        super().__init__(command)
        self.source += '\n'+AUDIT_SOURCE

    def call(self,request,timeout=25):
        if len(request)!=4 or request[2] not in ('terminal_status','probe','configuration','exposure','positions','observer_orders','observer_history','bars_m1','time_tick'):
            raise ValueError('RC91_READ_ONLY')
        return super().call(request,timeout)
