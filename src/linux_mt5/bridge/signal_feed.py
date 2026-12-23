"""Read closed M1 bars through one explicitly read-only terminal operation."""
from ..contracts import require
from .lifecycle import terminal_control


def read_gold(bridge, alias):
    entry = bridge.config['accounts'].get(alias)
    require(entry and entry.get('terminal'), 'TERMINAL_NOT_ASSIGNED', 'Choose an assigned feed account.')
    with bridge.terminal_lock('executor:'+entry['terminal']):
        require(terminal_control(bridge.store,bridge.settings,entry).get('phase') not in
                ('stopped','stopping','starting','stop_pending','unknown'),
                'TERMINAL_STOPPED','Check terminal status before requesting bars.')
        result = bridge.request(alias,'bars_m1',{'symbol':'XAUUSD','count':31})
        require(result.get('state')=='bars_m1' and result.get('symbol')=='XAUUSD',
                'BARS_UNAVAILABLE','Missing XAUUSD candles.')
        return result['bars']
