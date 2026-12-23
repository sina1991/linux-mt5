"""Pure chain decisions. No transport, persistence or clock access."""
from decimal import Decimal
from ..contracts import OrderIntent
from .personal import chain_order


def equity_breach(config, state, equity):
    base = Decimal(config['base_balance'])
    floor = base * (1 - Decimal(config['total_loss_percent']) / 100)
    opening = Decimal(state['prop_balance']) - Decimal(state['day_pnl'])
    day_floor = opening - base * Decimal(config['daily_loss_percent']) / 100
    return Decimal(str(equity)) <= max(floor, day_floor)


def news_blocked(spec, now, lead):
    return now + lead >= spec['news_valid_until'] or any(
        t - lead <= now <= t + 600 for t in spec['news_utc'])


def pair_orders(request, personal, account, bracket=None):
    key = request['signal_id']
    first = OrderIntent(request_id=key+':prop', **request['order'])
    second = chain_order(key, account, personal, symbol=first.symbol,
                         side='sell' if first.side=='buy' else 'buy',
                         bracket=bracket,
                         expires_at=first.expires_at)
    return first, second
