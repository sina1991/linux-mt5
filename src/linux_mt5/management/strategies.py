"""Discovery and signal-only tests; no execution or account dependencies."""
from .errors import require
from ..units.legacy_signals import ALGORITHMS, REFERENCE, generate
from ..units.strategy_engine import read_request

NAMES = (*ALGORITHMS, 'range-breakout','failed-breakout','ma-pullback','manual')


def info(ref):
    require(ref in NAMES, 'STRATEGY_NOT_FOUND')
    supported = ref in ALGORITHMS
    return dict(id=ref,name=ref,version='1.0' if supported else None,
                provenance=REFERENCE if supported else None,
                symbol='XAUUSD' if supported else None,timeframe='M1' if supported else None,
                capability='signal-only' if supported else 'display-only' if ref=='manual' else 'unimplemented',
                execution=False)


def catalogue():
    return [info(ref) for ref in NAMES]


def test(ref, path, now=None):
    require(ref in ALGORITHMS, 'STRATEGY_UNSUPPORTED')
    value = read_request(path)
    require(isinstance(value,dict) and value.get('strategy')==ref,'STRATEGY_INPUT')
    data = generate(value,now=now)
    # No order templates printed by the management test.
    return {k:v for k,v in data.items() if k not in ('request','plan')} | {'execution':False}
