"""Pure legacy M1 signal-to-request adapter; no data fetching or order I/O."""
import hashlib
import math
import re
import time
from ..contracts import identifier, require
from .data import encode
from .legacy_m1 import build, signal, trading_session, FeedPending

REFERENCE = 'b0eaf0228d95330513a1efb48c1dd5ec208d8881'
ALGORITHMS = ('immediate', 'spike')


def signal_id(algorithm, symbol, scope, stamp):
    return 'm1-' + hashlib.sha256(encode([REFERENCE, algorithm, symbol, scope, stamp]).encode()).hexdigest()[:48]


def prop_side(algorithm, direction):
    if algorithm == 'immediate':
        return 'sell' if direction == 'bull' else 'buy'
    return 'buy' if direction == 'bull' else 'sell'


def validate_source(request, *, now=None):
    if 'source' not in request:
        return
    source = request['source']
    fields = {'provider', 'algorithm', 'revision', 'symbol', 'scope', 'confirmed_at', 'armed_at', 'direction', 'market_hash'}
    require(isinstance(source, dict) and set(source) == fields, 'SIGNAL_SOURCE', 'Invalid market-signal provenance.')
    require(source['provider'] == 'legacy-m1' and source['revision'] == REFERENCE and source['algorithm'] in ALGORITHMS
            and source['symbol'] == 'XAUUSD' and source['direction'] in ('bull', 'bear'),
            'SIGNAL_SOURCE', 'Unsupported legacy signal source.')
    identifier(source['scope'])
    stamp, armed = source['confirmed_at'], source['armed_at']
    require(type(stamp) is int and stamp > 0 and stamp % 60 == 0
            and type(armed) in (int, float) and math.isfinite(armed) and 0 <= armed < stamp,
            'SIGNAL_SOURCE', 'Signal must be confirmed after arming.')
    require(isinstance(source['market_hash'], str) and re.fullmatch('[a-f0-9]{64}', source['market_hash']),
            'SIGNAL_SOURCE', 'Invalid candle fingerprint.')
    require(request['strategy'] in ('manual-entry', 'two-sides') and request['strategy_version'] == '1.0'
            and request['action'] == 'entry' and 'order' in request, 'SIGNAL_SOURCE', 'Source requires an entry request.')
    order = request['order']
    require(isinstance(order, dict) and order.get('side') == prop_side(source['algorithm'], source['direction'])
            and order.get('symbol') == source['symbol'] and order.get('expires_at') == stamp+60
            and request['signal_id'] == signal_id(source['algorithm'], source['symbol'], source['scope'], stamp),
            'SIGNAL_SOURCE', 'Signal identity, side or expiry does not match the source.')
    if now is not None:
        require(stamp <= now < stamp+60, 'SIGNAL_EXPIRED', 'Legacy signal is outside its confirmed M1 window.')
        current = trading_session(now)
        require(current['active'] and current['day'] == trading_session(stamp)['day'],
                'SIGNAL_SESSION', 'Legacy entry session is not active.')


def generate(spec, *, now=None):
    from .strategy_engine import StrategyEngine, order_from
    now = time.time() if now is None else now
    require(type(now) in (int, float) and math.isfinite(now) and now > 0, 'STRATEGY_INPUT', 'Invalid observation time.')
    fields = {'schema_version', 'strategy', 'scope', 'symbol', 'armed_at', 'bars', 'order'}
    require(isinstance(spec, dict) and fields <= set(spec) and set(spec) <= fields | {'personal_account'},
            'STRATEGY_INPUT', 'Unexpected or missing legacy input fields.')
    require(spec['schema_version'] == '1.0' and spec['strategy'] in ALGORITHMS and spec['symbol'] == 'XAUUSD',
            'STRATEGY_INPUT', 'Use legacy immediate/spike on an explicit XAUUSD M1 snapshot.')
    identifier(spec['scope'])
    armed = spec['armed_at']
    require(type(armed) in (int, float) and math.isfinite(armed) and 0 <= armed <= now,
            'STRATEGY_INPUT', 'armed_at must precede observation time.')
    template = spec['order']
    expected = {'account_id', 'symbol', 'volume', 'sl', 'tp', 'unit'}
    require(isinstance(template, dict) and set(template) == expected and template['symbol'] == spec['symbol'],
            'STRATEGY_INPUT', 'Provide an order template without side or expiry, matching the market symbol.')
    order_from(dict(template, side='buy', expires_at=now+60), 'validate').validate(now=now)
    pair = 'personal_account' in spec
    if pair:
        identifier(spec['personal_account'])
        require(spec['personal_account'] != template['account_id'], 'SAME_ACCOUNT', 'Pair accounts must differ.')
        require(template['unit'] != 'price', 'PAIR_PRICE_UNSUPPORTED', 'Pair requires cash or distance.')
    try:
        chart = build(spec['bars'], now, spec['strategy'])
    except FeedPending as exc:
        return {'status': 'waiting', 'reason': str(exc), 'submitted': False, 'request': None}
    session = trading_session(now)
    if not session['active']:
        return {'status': 'hold', 'reason': 'SESSION_CLOSED', 'session': session, 'submitted': False, 'request': None}
    hit = signal(chart, now, spec['strategy'])
    if hit is None:
        return {'status': 'hold', 'reason': 'NO_SIGNAL', 'submitted': False, 'request': None}
    stamp, _ = hit
    if stamp <= armed:
        return {'status': 'hold', 'reason': 'SIGNAL_BEFORE_ARM', 'submitted': False, 'request': None}
    event = chart['events'][0]
    source = dict(provider='legacy-m1', algorithm=spec['strategy'], revision=REFERENCE, symbol=spec['symbol'],
                  scope=spec['scope'], confirmed_at=stamp, armed_at=armed, direction=event['direction'],
                  market_hash=hashlib.sha256(encode(chart['candles']).encode()).hexdigest())
    request = dict(schema_version='1.0', strategy='two-sides' if pair else 'manual-entry', strategy_version='1.0',
                   signal_id=signal_id(spec['strategy'], spec['symbol'], spec['scope'], stamp), action='entry',
                   source=source, order=dict(template, side=prop_side(spec['strategy'], event['direction']), expires_at=stamp+60))
    if pair:
        request['personal_account'] = spec['personal_account']
    plan = StrategyEngine().evaluate(request, now=now)
    return {'status': 'signal', 'submitted': False, 'request': request, 'plan': plan.payload(), 'session': session}
