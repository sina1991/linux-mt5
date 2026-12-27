"""Reproducible, synthetic M1 practice. Only pure signal evaluation, no dispatch."""
from datetime import datetime, timezone
from random import Random

from ..units.legacy_signals import generate


def replay(seed):
    if type(seed) is not int or not 100000 <= seed <= 999999:
        raise ValueError("Invalid scenario")
    rng = Random(seed)
    start = int(datetime(2024, 1, 9, 12, tzinfo=timezone.utc).timestamp())
    rows, frames = [], []
    price = 205000
    for i in range(60):
        stamp = start + i * 60
        move = rng.randint(-65, 65)
        if i % 12 == 5:
            move = rng.choice((-1, 1)) * rng.randint(155, 225)
        end = price + move
        row = dict(openTime=datetime.fromtimestamp(stamp, timezone.utc).isoformat(), isOpen=False,
                   open=price/100, close=end/100, high=(max(price, end)+rng.randint(2, 35))/100,
                   low=(min(price, end)-rng.randint(2, 35))/100)
        rows.append(row)
        frame = dict(bar=row)
        for strategy in ('spike', 'immediate'):
            # Fixed dummy template only for plan validation. Never export executable requests.
            result = generate(dict(schema_version='1.0', strategy=strategy, scope='practice',
                                   symbol='XAUUSD', armed_at=start, bars=rows[-3:],
                                   personal_account='PRACTICE-PERSONAL',
                                   order=dict(account_id='PRACTICE-PROP', symbol='XAUUSD',
                                              volume='.10', sl='50', tp='100', unit='cash')),
                              now=stamp+60)
            if result['submitted'] is not False:
                raise ValueError("Unexpected practice state")
            frame[strategy] = (dict(sides=[o['side'] for o in result['plan']['orders']])
                               if result['status'] == 'signal' else dict(reason=result['reason']))
        frames.append(frame)
        price = end
    return dict(synthetic=True, seed=seed, frames=frames)
