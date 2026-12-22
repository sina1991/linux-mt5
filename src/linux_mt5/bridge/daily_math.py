"""Standalone daily-risk calculation, also injected into Windows Python."""
from decimal import Decimal


def daily_number(value):
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError('DAILY_NUMBER')
    return number


def daily_decision(policy, observation):
    reference = daily_number(observation['reference_balance'])
    equity = daily_number(observation['equity'])
    flows = daily_number(observation['cash_flow'])
    losses = observation['losses']
    if type(losses) is not int or losses < 0:
        raise ValueError('DAILY_HISTORY')
    drawdown = max(Decimal(0), reference - equity + flows)
    reasons = []
    if 'max_loss_percent' in policy:
        percent = daily_number(policy['max_loss_percent'])
        if not 0 < percent <= 100 or reference <= 0:
            raise ValueError('DAILY_REFERENCE')
        if drawdown >= reference * percent / 100:
            reasons.append('max_loss_percent')
    if 'max_losses' in policy:
        limit = policy['max_losses']
        if type(limit) is not int or limit <= 0:
            raise ValueError('DAILY_POLICY')
        if losses >= limit:
            reasons.append('max_losses')
    return dict(observation, approved=not reasons, reasons=reasons, drawdown=str(drawdown))


def daily_observe(mt, window):
    import time
    from datetime import datetime, timezone
    start, end = window['start'], window['end']
    now = time.time()
    if not start <= now < end:
        raise ValueError('DAILY_WINDOW')
    before = mt.account_info()
    deals = mt.history_deals_get(datetime.fromtimestamp(start, timezone.utc), datetime.fromtimestamp(now, timezone.utc))
    positions = mt.positions_get()
    if before is None or deals is None or positions is None or daily_number(before.credit) != 0:
        raise ValueError('DAILY_HISTORY')
    deals = [d for d in deals if start * 1000 <= d.time_msc <= now * 1000]
    if len({d.ticket for d in deals}) != len(deals):
        raise ValueError('DAILY_HISTORY')
    trade_types = (mt.DEAL_TYPE_BUY, mt.DEAL_TYPE_SELL)
    exits = (mt.DEAL_ENTRY_OUT, mt.DEAL_ENTRY_OUT_BY)
    total, flows = Decimal(0), Decimal(0)
    closed_ids = set()
    def net(d):
        return sum((daily_number(getattr(d, key)) for key in ('profit', 'commission', 'swap', 'fee')), Decimal(0))
    for d in deals:
        amount = net(d)
        total += amount
        if d.type == mt.DEAL_TYPE_BALANCE:
            if any(daily_number(getattr(d, key)) != 0 for key in ('commission', 'swap', 'fee')):
                raise ValueError('DAILY_HISTORY')
            flows += amount
        elif d.type in trade_types:
            if d.entry not in (mt.DEAL_ENTRY_IN, *exits) or d.position_id <= 0:
                raise ValueError('DAILY_HISTORY')
            if d.entry in exits:
                closed_ids.add(d.position_id)
        else:
            raise ValueError('DAILY_DEAL_UNSUPPORTED')
    live = {p.identifier for p in positions}
    losses = 0
    for pid in sorted(closed_ids - live):
        history = mt.history_deals_get(position=pid)
        if not history or len({d.ticket for d in history}) != len(history):
            raise ValueError('DAILY_HISTORY')
        incoming, outgoing, result = Decimal(0), Decimal(0), Decimal(0)
        for d in history:
            if d.position_id != pid or d.type not in trade_types or d.entry not in (mt.DEAL_ENTRY_IN, *exits):
                raise ValueError('DAILY_HISTORY')
            volume = daily_number(d.volume)
            if volume <= 0:
                raise ValueError('DAILY_HISTORY')
            if d.entry == mt.DEAL_ENTRY_IN:
                incoming += volume
            else:
                outgoing += volume
            result += net(d)
        if incoming <= 0 or abs(incoming - outgoing) > Decimal('0.00000001'):
            raise ValueError('DAILY_HISTORY')
        if max(d.time_msc for d in history) < start * 1000 or max(d.time_msc for d in history) > now * 1000:
            raise ValueError('DAILY_HISTORY')
        losses += result < 0
    fresh_now = time.time()
    fresh = mt.history_deals_get(datetime.fromtimestamp(start, timezone.utc), datetime.fromtimestamp(fresh_now, timezone.utc))
    if fresh is None:
        raise ValueError('DAILY_HISTORY')
    fresh = [d for d in fresh if start * 1000 <= d.time_msc <= fresh_now * 1000]
    signature_deal = lambda d: (d.ticket, d.position_id, d.type, d.entry, d.time_msc, str(d.volume), str(net(d)))
    if sorted(map(signature_deal, deals)) != sorted(map(signature_deal, fresh)):
        raise ValueError('DAILY_SNAPSHOT_CHANGED')
    after, current_positions = mt.account_info(), mt.positions_get()
    if after is None or current_positions is None or daily_number(after.credit) != 0 or daily_number(after.balance) != daily_number(before.balance):
        raise ValueError('DAILY_SNAPSHOT_CHANGED')
    signature = lambda rows: sorted((p.identifier, p.volume) for p in rows)
    if signature(positions) != signature(current_positions) or not start <= time.time() < end:
        raise ValueError('DAILY_SNAPSHOT_CHANGED')
    return dict(state='daily', reference_balance=str(daily_number(after.balance) - total),
                equity=str(daily_number(after.equity)), cash_flow=str(flows), losses=int(losses),
                window=window, observed_at=now)
