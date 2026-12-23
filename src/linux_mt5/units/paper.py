"""Read-only Prop model using sampled executable quotes, never a broker receipt."""
from math import isfinite
from ..contracts import require


def mark(lane, order, entry=None):
    data = dict(symbol=order.symbol, side=order.side, volume=float(order.volume), entry=entry)
    quote = lane.call('read',order.account_id,'paper_mark',data).result()
    require(quote.get('state')=='paper_mark' and all(type(quote.get(k)) in (int,float)
            and isfinite(quote[k]) for k in ('entry','price','pnl')) and quote['entry']>0 and quote['price']>0
            and (entry is None or quote['entry']==entry),'PAPER_QUOTE','Fresh, consistent quote required.')
    return quote


def observe(lane, order, state, force=False):
    old = state.get('observed',[{}])[0]
    if old.get('closed') and old.get('status')=='paper':
        return old
    try:
        quote = mark(lane,order,state['payload']['paper_entry'])
    except Exception:
        return dict(status='unknown',submitted=False,reason='paper_quote_unavailable')
    pnl = quote['pnl']
    reason = 'sl' if pnl <= -float(order.sl) else 'tp' if pnl >= float(order.tp) else 'exit' if force else None
    return dict(status='paper',submitted=False,closed=bool(reason),reason=reason,
                entry=quote['entry'],price=quote['price'],floating=pnl,
                paper_net=round(pnl,2) if reason else None,net=None)
