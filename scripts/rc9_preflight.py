"""One-shot observation for two authorized demo terminals. No order operations."""
import argparse
from contextlib import closing, ExitStack
from datetime import datetime, timezone
import json
import math
import time

from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.lifecycle import terminal_control
from linux_mt5.bridge.settings import terminal_key


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def observe(bridge, alias, entry, volume):
    probe = bridge.request(alias, 'probe')
    if (probe.get('login') != str(entry['login']) or probe.get('server') != entry['server']
            or probe.get('connected') is not True):
        return dict(issue='identity')
    if type(probe.get('trade_mode')) is not int or probe['trade_mode'] != 0:
        return dict(issue='demo_unconfirmed')
    if probe.get('currency') != 'USD':
        return dict(issue='currency')
    if not all(probe.get(k) is True for k in
               ('account_trading', 'expert_allowed', 'terminal_trading', 'python_api')):
        return dict(issue='permissions')
    offset = entry.get('tick_offset_minutes', 0)
    if type(offset) is not int or not -840 <= offset <= 840:
        return dict(issue='offset')
    spec = bridge.request(alias, 'configuration', dict(symbol='XAUUSD', volume=volume,
                                                       tick_offset_minutes=offset))
    fields = ('minimum', 'maximum', 'step', 'contract_size')
    if (spec.get('state') != 'configuration' or spec.get('currency') != 'USD'
            or spec.get('base_asset') != 'XAU' or spec.get('quote_asset') != 'USD'
            or 'XAUUSD' not in spec.get('symbols', [])
            or not all(number(spec.get(k)) and spec[k] > 0 for k in fields)):
        return dict(issue='contract')
    report = {k: spec[k] for k in fields}
    report.update(dry_run=entry.get('dry_run', False), volume=volume, offset_minutes=offset)
    if (spec.get('volume_valid') is not True or not spec['minimum'] <= volume <= spec['maximum']
            or abs(volume / spec['step'] - round(volume / spec['step'])) >= 1e-7):
        return dict(report, issue='volume')
    age = spec.get('adjusted_age')
    if (not number(age) or not -2 <= age <= 15 or not number(spec.get('raw_age'))
            or abs(spec['raw_age'] + offset * 60 - age) > .02
            or not all(number(spec.get(k)) for k in ('bid', 'ask'))
            or not 0 < spec['bid'] <= spec['ask']):
        return dict(report, issue='quote')
    report.update(adjusted_age_s=age, raw_age_s=spec['raw_age'])
    if not all(spec.get(k) is True for k in ('account_trading', 'terminal_trading', 'python_api')):
        return dict(report, issue='permissions')
    exposure = bridge.request(alias, 'exposure')
    if exposure.get('state') != 'exposure' or not all(
            type(exposure.get(k)) is int and exposure[k] == 0 for k in ('positions', 'orders')):
        return dict(report, issue='exposure')
    return dict(report, issue=None, positions=0, orders=0)


def inspect_pair(bridge, aliases, volumes):
    entries = [bridge.config['accounts'][a] for a in aliases]
    paths = [terminal_key(e['terminal']) for e in entries]
    if len(set(paths)) != 2 or len({(int(e['login']), e['server'].strip().casefold()) for e in entries}) != 2:
        return dict(issue='duplicate_assignment')
    if not all(number(v) and v > 0 for v in volumes):
        return dict(issue='volume')
    with ExitStack() as locks:
        for path in sorted(paths):
            locks.enter_context(bridge.terminal_lock('executor:' + path))
        for entry in entries:
            phase = terminal_control(bridge.store, bridge.settings, entry).get('phase')
            if phase in ('stopped', 'stopping', 'starting', 'stop_pending', 'unknown'):
                return dict(issue='lifecycle')
        result = {}
        for role, alias, entry, volume in zip(('prop', 'personal'), aliases, entries, volumes, strict=True):
            started = time.monotonic()
            result[role] = observe(bridge, alias, entry, volume)
            result[role]['elapsed_ms'] = round((time.monotonic() - started) * 1000, 3)
            if result[role]['issue']:
                return dict(result, issue=role)
        return dict(result, issue=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('home', 'bridge-config', 'prop', 'personal'):
        parser.add_argument('--' + key, required=True)
    for role in ('prop', 'personal'):
        parser.add_argument('--' + role + '-volume', required=True, type=float)
    args = parser.parse_args()
    try:
        with closing(Bridge(args.home, args.bridge_config)) as bridge:
            result = inspect_pair(bridge, (args.prop, args.personal),
                                  (args.prop_volume, args.personal_volume))
    except Exception:
        result = dict(issue='configuration_or_bridge_unavailable')
    result.update(schema_version=1, observed_utc=datetime.now(timezone.utc).isoformat(),
                  status='blocked' if result['issue'] else 'observed', trading_authorized=False)
    print(json.dumps(result, allow_nan=False))
    return 2 if result['issue'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
