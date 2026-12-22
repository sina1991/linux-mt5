"""Account daily policy, trading-day boundaries and durable observed-breach latch."""
from datetime import datetime, timedelta, timezone
import hashlib
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from ..contracts import require, positive, TradeError
from ..units.data import encode
from .daily_math import daily_decision, daily_number


def daily_policy(value):
    require(isinstance(value, dict) and set(value) <= {'max_loss_percent', 'max_losses', 'timezone', 'reset_hour'},
            'DAILY_POLICY', 'Invalid daily policy.')
    result = {'timezone': value.get('timezone', 'UTC'), 'reset_hour': value.get('reset_hour', 0)}
    require(type(result['reset_hour']) is int and 0 <= result['reset_hour'] <= 23,
            'DAILY_POLICY', 'reset_hour must be 0..23.')
    require(isinstance(result['timezone'], str), 'DAILY_POLICY', 'Provide an IANA timezone.')
    try:
        ZoneInfo(result['timezone'])
    except (ZoneInfoNotFoundError, ValueError):
        raise TradeError('DAILY_POLICY', 'Unknown IANA timezone.') from None
    if value.get('max_loss_percent') is not None:
        number = positive(value['max_loss_percent'], 'max_loss_percent')
        require(number <= 100, 'DAILY_POLICY', 'Daily loss percent must be <=100.')
        result['max_loss_percent'] = str(number)
    if value.get('max_losses') is not None:
        require(type(value['max_losses']) is int and value['max_losses'] > 0, 'DAILY_POLICY', 'max_losses must be a positive integer.')
        result['max_losses'] = value['max_losses']
    require('max_losses' in result or 'max_loss_percent' in result, 'DAILY_POLICY', 'Provide at least one daily limit.')
    return result


def day_window(policy, now=None):
    now = time.time() if now is None else now
    zone = ZoneInfo(policy['timezone'])
    local = datetime.fromtimestamp(now, zone)
    date = local.date()
    def boundary(day):
        wall = datetime(day.year, day.month, day.day, policy['reset_hour'], tzinfo=zone, fold=0)
        # DST gaps resolve forward; ambiguous reset times use the first occurrence.
        return wall.astimezone(timezone.utc).timestamp()
    if now < boundary(date):
        date -= timedelta(days=1)
    start, end = boundary(date), boundary(date + timedelta(days=1))
    require(start <= now < end, 'DAILY_WINDOW', 'Trading-day boundary is unavailable.')
    return {'start': start, 'end': end, 'day': date.isoformat()}


class DailyGate:
    def __init__(self, bridge):
        self.bridge, self.store = bridge, bridge.store

    def keys(self, account, policy, window):
        entry = self.bridge.config['accounts'][account]
        key = 'daily:' + hashlib.sha256(encode([int(entry['login']), entry['server'], window['start'], window['end']]).encode()).hexdigest()
        return key, key + ':' + hashlib.sha256(encode(policy).encode()).hexdigest()

    def evaluate(self, account, policy, observation, *, persist):
        key, latch = self.keys(account, policy, observation['window'])
        report = daily_decision(policy, observation)
        previous = self.store.state(key)
        require(previous is None or abs(daily_number(previous) - daily_number(report['reference_balance'])) <= daily_number('.01'),
                'DAILY_REFERENCE_CHANGED', 'Broker history no longer matches the recorded daily reference.')
        if previous is not None:
            observation = dict(observation, reference_balance=previous)
            report = daily_decision(policy, observation)
        blocked = self.store.state(latch, False)
        if blocked:
            report.update(approved=False, latched=True, reasons=report['reasons'] or ['observed_breach'])
        else:
            report['latched'] = not report['approved']
        if persist:
            with self.store.transaction():
                if previous is None:
                    self.store.set_state(key, report['reference_balance'])
                if not report['approved']:
                    self.store.set_state(latch, True)
        return report

    def check(self, account, *, persist=True):
        value = self.bridge.config['accounts'][account].get('daily_rules')
        if value is None:
            return {'enabled': False, 'approved': True}
        policy = daily_policy(value)
        window = day_window(policy)
        observation = self.bridge.request(account, 'risk_day', {'window': window})
        require(observation.get('state') == 'daily' and observation.get('window') == window,
                'DAILY_HISTORY', 'A current daily observation was not confirmed.')
        report = self.evaluate(account, policy, observation, persist=persist)
        return dict(report, enabled=True, policy=policy)
