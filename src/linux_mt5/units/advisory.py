"""Signal-only domain. No account, ledger, trade request or executor."""
from ..contracts import require
from .legacy_m1 import build, signal, trading_session, FeedPending
from .legacy_signals import prop_side, signal_id


def advise(bars, algorithm, manual, now):
    require(algorithm in ('immediate','spike') and manual in ('prop','personal','both'),
            'SIGNAL_INPUT','Choose a supported strategy and manual side.')
    result = dict(mode='signal-only', submitted=False, execution=False, symbol='XAUUSD',
                  timeframe='M1', strategy=algorithm, manual=manual, status='hold')
    try:
        chart = build(bars, now, algorithm)
    except FeedPending as exc:
        return dict(result, status='waiting', reason=str(exc))
    session = trading_session(now)
    if not session['active']:
        return dict(result,reason='SESSION_CLOSED')
    hit = signal(chart, now, algorithm)
    if not hit:
        return dict(result,reason='NO_SIGNAL')
    stamp = hit[0]
    prop = prop_side(algorithm,chart['events'][0]['direction']).upper()
    directions = {'prop':prop,'personal':'SELL' if prop=='BUY' else 'BUY'}
    return dict(result,status='signal',directions=directions,
                manual_action=directions if manual=='both' else directions[manual],
                signal_id=signal_id(algorithm,'XAUUSD','advisory',stamp),
                confirmed_at=stamp,expires_at=min(stamp+60,session['closes']))
