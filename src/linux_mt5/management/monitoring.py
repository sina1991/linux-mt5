"""On-demand management telemetry and bounded ledger projections, never dispatch."""
from decimal import Decimal, InvalidOperation
import json
import math
from pathlib import Path
import time

from . import system
from .errors import ManagementError
from ..units.data import report_snapshot

LIMIT = 100
PROC = Path('/proc')


def scalar(value):
    """Project scalar fields only; reject nested or non-finite content."""
    return value if value is None or type(value) in (str, bool, int) or (
        type(value) is float and math.isfinite(value)) else None


def project(value, keys):
    return {key: scalar(value.get(key)) for key in keys}


def ledger_history(folder, backend):
    """Read recent durable pair records, not broker history or a live query."""
    try:
        # Rowid is insertion order, not a trusted broker timestamp.
        with report_snapshot(folder) as db:
            rows = db.execute(
                "SELECT value FROM states WHERE key LIKE 'pair:%' "
                "ORDER BY rowid DESC LIMIT ?", (LIMIT + 1,)).fetchall()
            pins = {}
            prefix = 'profile-run:' if backend=='mt5-linux' else 'profile-broker-run:'
            for (raw,) in rows[:LIMIT]:
                pair = json.loads(raw)
                run_id = (pair.get('chain') or {}).get('run_id')
                if isinstance(run_id, str) and run_id not in pins:
                    pin = db.execute('SELECT value FROM states WHERE key=?',
                                     (prefix+run_id,)).fetchone()
                    pins[run_id] = (json.loads(pin[0]).get('context') or {}).get('profile') if pin else None
        items = []
        for (raw,) in rows[:LIMIT]:
            pair = json.loads(raw)
            if pair.get('protocol') != 2:
                continue
            row = project(pair, ('status', 'started_at', 'observed_at'))
            row.update(project(pair.get('chain') or {}, ('run_id', 'phase', 'number')))
            row['pair_id'] = scalar(pair.get('request_id'))
            row['backend'] = backend
            profile = pins.get(row['run_id'])
            row['profile'] = profile if profile in ('blue','yellow') else None
            row['legs'] = []
            payload=pair.get('payload') or {}
            orders=payload.get('orders') or []
            routing=payload.get('routing') or ['local' if backend=='mt5-linux' else 'broker']*2
            observations=pair.get('observed') or pair.get('results') or []
            for i in range(min(2,max(len(orders),len(observations)))):
                obs=(observations[i] or {}) if i<len(observations) else {}
                leg = project(obs or {}, ('net', 'status', 'closed', 'reason'))
                leg['role'] = ('prop', 'personal')[i]
                receipt=obs.get('receipt') or obs
                order=orders[i] if i<len(orders) else {}
                leg.update(mode=scalar(routing[i]),request_id=scalar(order.get('request_id')),
                           ticket=scalar(obs.get('ticket')),floating=scalar(obs.get('floating')),
                           order_id=scalar(order.get('request_id') if routing[i]=='local' else receipt.get('order_id')),
                           position=scalar(obs.get('ticket') if routing[i]=='local' else receipt.get('position')))
                row['legs'].append(leg)
            timing = pair.get('latency_ms') or {}
            row['dispatch_ms'] = scalar(pair.get('dispatch_ms'))
            row['latency_ms'] = {k: v for k, v in timing.items()
                                 if k in ('prop_lane', 'personal_lane', 'lane_skew', 'worker_skew')
                                 and type(v) in (int, float) and math.isfinite(v)}
            items.append(row)
        return {'available': True, 'items': items, 'truncated': len(rows) > LIMIT}
    except Exception:
        return {'available': False, 'items': [], 'error': 'LEDGER_UNAVAILABLE'}


def history():
    """Keep local and broker ledger records separate; do not attest broker time."""
    return {'local': ledger_history(system.STATE/'profile-local', 'mt5-linux'),
            'broker': ledger_history(system.STATE/'broker', 'broker-ledger'),
            'broker_history_verified': False, 'trading_authorized': False}


def latency_summary(values):
    samples = sorted(v for v in values if type(v) in (int,float) and math.isfinite(v) and v >= 0)
    if not samples:
        return {'n': 0, 'p50': None, 'p95': None, 'p99': None, 'max': None}
    return {'n': len(samples), **{
        key: samples[math.ceil(q*len(samples))-1]
        for key,q in (('p50',.5),('p95',.95),('p99',.99),('max',1))}}


def section_report(section):
    items = section['items']
    info = {'available': section['available'], 'sampled_pairs': len(items),
            'completed_pairs': sum(item['status'] == 'completed' for item in items),
            'truncated': section.get('truncated'), 'error': section.get('error'),
            'dispatch_ms': latency_summary(item['dispatch_ms'] for item in items)}
    # Local cash ledger currently has a USD-only execution contract. Never
    # aggregate unspecified broker currencies or unresolved/unknown legs.
    closed = {'prop': [], 'personal': []}
    for item in items:
        for leg in item['legs']:
            if leg.get('mode')!='local':
                continue
            if leg['closed'] is not True or leg['net'] is None:
                continue
            try:
                net = Decimal(str(leg['net']))
                if net.is_finite():
                    closed[leg['role']].append(net)
            except InvalidOperation:
                continue
    info['local_closed_net_usd'] = {role: {
        'n': len(values), 'net': str(sum(values, Decimal('0.00'))) if values else None
    } for role, values in closed.items()}
    return info


def reports(profile=None):
    data = history()
    if profile is not None:
        if profile not in ('yellow', 'blue'):
            raise ValueError('INVALID_PROFILE')
        data = {k: dict(v, items=[item for item in v['items'] if item.get('profile') == profile])
                for k, v in data.items()}
    return {'sources': {name: section_report(data[name]) for name in ('local','broker')},
        'scope': 'recent ledger records only', 'broker_history_verified': False,
        'trading_authorized': False}


def cpu_sample():
    fields = [int(x) for x in (PROC/'stat').read_text().splitlines()[0].split()[1:9]]
    if len(fields) != 8 or any(n < 0 for n in fields):
        raise ValueError('CPU counters unavailable')
    return sum(fields), fields[3]+fields[4]


def memory_sample():
    keys = ('MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree')
    fields = {}
    for line in (PROC/'meminfo').read_text().splitlines():
        key, _, value = line.partition(':')
        if key in keys:
            fields[key] = int(value.split()[0])
    total, available = fields['MemTotal'], fields['MemAvailable']
    swap, free = fields['SwapTotal'], fields['SwapFree']
    if not (0 <= available <= total and total > 0 and 0 <= free <= swap):
        raise ValueError('Memory counters unavailable')
    return dict(total_kib=total, available_kib=available, used_kib=total-available,
                used_percent=round(100*(total-available)/total, 2),
                swap_total_kib=swap, swap_used_kib=swap-free)


def performance():
    """A short on-demand host-wide sample; not per-process or trading latency."""
    cpu, memory = None, None
    try:
        a, idle_a = cpu_sample()
        time.sleep(0.1)
        b, idle_b = cpu_sample()
        if b > a and 0 <= idle_b-idle_a <= b-a:
            cpu = round(100*(1-(idle_b-idle_a)/(b-a)), 2)
    except (OSError, ValueError, IndexError):
        pass
    try:
        memory = memory_sample()
    except (OSError, ValueError, KeyError, IndexError):
        pass
    return {'cpu_percent': cpu, 'memory': memory, 'scope': 'host',
            'observed_unix': time.time(), 'sample_seconds': 0.1,
            'trading_authorized': False}


def service_group(units, user):
    """One bounded systemd request per manager; never expose arbitrary fields."""
    scope = 'user' if user else 'system'
    result = {unit: {'unit':unit,'scope':scope,'state':'unknown','error':'SERVICE_UNAVAILABLE'}
              for unit in units}
    properties = ('Id','LoadState','ActiveState','SubState','UnitFileState','MemoryCurrent','CPUUsageNSec')
    try:
        response = system.systemctl(user,'show',*units,
                                    *('--property='+p for p in properties),timeout=2)
        if response.returncode != 0:
            return result
        seen = set()
        for block in response.stdout.strip().split('\n\n'):
            fields = {}
            for line in block.splitlines():
                key,sep,value = line.partition('=')
                if not sep or key in fields:
                    fields = {}
                    break
                fields[key] = value
            unit = fields.get('Id')
            if unit not in result:
                continue
            if unit in seen:
                result[unit] = {'unit':unit,'scope':scope,'state':'unknown','error':'SERVICE_UNAVAILABLE'}
                continue
            seen.add(unit)
            if fields.get('LoadState') != 'loaded' or fields.get('ActiveState') not in (
                    'active','inactive','failed','activating','deactivating','reloading','maintenance','refreshing'):
                continue
            def counter(key):
                value=fields.get(key,'')
                return int(value) if value.isascii() and value.isdigit() and len(value)<=19 else None
            result[unit] = dict(unit=unit,scope=scope,state=fields['ActiveState'],
                substate=fields.get('SubState'),enablement=fields.get('UnitFileState'),
                memory_bytes=counter('MemoryCurrent'),cpu_usage_ns=counter('CPUUsageNSec'))
    except ManagementError:
        pass
    return result


def services():
    """Fixed inventory; no arbitrary unit names or lifecycle mutations."""
    units = [('linux-mt5-xvfb.service', True),
             *((f'linux-mt5-{name}.service', True)
               for name in ('monitor', 'paper', 'pair-watch'))]
    for role in system.ROLES:
        units.extend([(f'linux-mt5-terminal@{role.upper()}.service', True),
                      (f'linux-mt5-account-{role}.service', False),
                      (f'linux-mt5-watchdog@{role.upper()}.timer', True)])
    units.extend((f'linux-mt5-profile-run-{profile}.service',False) for profile in ('blue','yellow'))
    results = {}
    for user in (True,False):
        results.update(service_group([unit for unit,scope in units if scope==user],user))
    return {'items': [results[unit] for unit,_ in units], 'observed_unix': time.time(),
            'trading_authorized': False}


def clock():
    return system.time_diagnose()


def events():
    """Only existing redacted journal metadata; permission failure stays explicit."""
    try:
        return system.logs() | {'available': True}
    except ManagementError as error:
        return {'available': False, 'entries': [], 'error': error.code,
                'messages_redacted': True}
