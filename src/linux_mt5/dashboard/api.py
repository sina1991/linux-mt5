"""Explicit display projections: no credential, identity or execution payloads."""
import math
import secrets
import time
from ..management import accounts, strategies, system
from ..management.errors import ManagementError

ROLES = ('prop', 'personal')
SCHEMA = '2.2'


def fields(value, keys):
    result = {}
    for key in keys:
        item = value.get(key)
        if item is None or type(item) in (str, bool, int) or (
                type(item) is float and math.isfinite(item)):
            result[key] = item
    return result


def status():
    from ..units.legacy_m1 import trading_session
    value = system.status()
    now = time.time()
    roles = {}
    for role in ROLES:
        account = fields(value['accounts'].get(role, {}), (
            'balance', 'equity', 'currency', 'connected', 'verified', 'dry_run',
            'stale', 'observed_unix', 'error'))
        stamp = account.get('observed_unix')
        fresh = (type(stamp) in (int, float) and 0 <= now-stamp <= 5
                 and account.get('stale') is False)
        account['stale'] = not fresh
        account['verified'] = fresh and account.get('verified') is True
        terminal = fields(value['terminals']['roles'].get(role, {}), (
            'state', 'ownership_verified'))
        terminal['ownership_verified'] = fresh and terminal.get('ownership_verified') is True
        roles[role] = dict(account=account, terminal=terminal,
                           observer=fields(value['observers'].get(role, {}), ('state',)),
                           watchdog=fields(value['watchdog']['roles'].get(role, {}), ('state',)))
    return dict(roles=roles, session=trading_session(now), clock=fields(value['clock'], (
        'clock_health', 'blocking_reason', 'error')), observed_unix=now,
        trading_authorized=False)


def section(read, key, keys):
    try:
        return {'available': True, 'items': [fields(item, keys) for item in read()[key]]}
    except (ManagementError, KeyError, TypeError, AttributeError):
        return {'available': False, 'items': [], 'error': 'CATALOGUE_UNAVAILABLE'}


def catalogue():
    return dict(
        accounts=section(accounts.list_accounts, 'accounts', (
            'number', 'Name', 'Type', 'Role', 'active_role', 'currency', 'verified')),
        models=section(lambda: accounts.admin('model', 'list'), 'models', (
            'id', 'name', 'type', 'strategy', 'symbol', 'timeframe', 'state')),
        strategies={'available': True, 'items': [fields(item, (
            'id', 'name', 'version', 'symbol', 'timeframe', 'capability', 'execution'))
            for item in strategies.catalogue()]},
        trading_authorized=False)


def risk():
    """Only existing configured policy; never evaluate or authorize an entry."""
    value = system.risk_status()
    return fields(value, ('risk_percent', 'evaluation_performed')) | {'trading_authorized': False}


def account_control(request=None):
    """Fixed private socket; no command string, credential or trading payload."""
    import os
    import socket
    import json
    if os.getenv('MT5_013_ACCOUNT_CONTROL') != '1':
        return dict(available=False,error='ACCOUNT_CONTROL_NOT_INSTALLED')
    try:
        payload=json.dumps(request or {'action':'status'}, allow_nan=False).encode()
        if len(payload)>8192:
            raise ManagementError('INVALID_ACCOUNT_JOB')
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
            peer.settimeout(15)
            peer.connect('/run/mt5-013-control.sock')
            peer.sendall(payload)
            peer.shutdown(socket.SHUT_WR)
            with peer.makefile('rb') as reply:
                raw=reply.read(65537)
        if len(raw)>65536:
            raise ManagementError('INVALID_ACCOUNT_CONTROL_RESPONSE')
        value=json.loads(raw)
        if not isinstance(value,dict):
            raise ManagementError('INVALID_ACCOUNT_CONTROL_RESPONSE')
        return value
    except (OSError,ValueError):
        return dict(available=False,error='ACCOUNT_CONTROL_UNAVAILABLE')


def account_configuration():
    from ..units.phase_policy import defaults
    value = accounts.catalogue_request({'action':'list'})
    value['phase_policy']={str(n):defaults(n) for n in (1,2,3)}
    from ..units.chain_policy import news_blocked
    now = time.time()
    for run in value.get('execution', {}).get('runs', {}).values():
        calendar = run.get('calendar')
        if calendar:
            run['news_times'] = sorted(calendar['news_utc'])[:256]
            run['news_hold'] = news_blocked(calendar, now, 3600)
            run['next_news'] = min((stamp for stamp in calendar['news_utc'] if stamp >= now), default=None)
            run['calendar_until'] = calendar['news_valid_until']
            del run['calendar']
    if value.get('execution', {}).get('active'):
        value['execution']['active'].pop('calendar', None)
    return accounts.catalogue_observed(value)


_confirmations = {}


def account_change(request):
    if request.get('action') in ('terminal-connect','terminal-release-job'):
        if (set(request)!={'action','request_id','role','number','expected_bound','confirm_quiesced'}
                or request['role'] not in ('personal','prop')
                or request['confirm_quiesced'] is not True):
            raise ManagementError('INVALID_ACCOUNT_JOB')
        result=account_control(request)
        if result.get('available') is not True:
            raise ManagementError(result.get('error','ACCOUNT_CONTROL_UNAVAILABLE'))
        return result
    if request.get('action') in ('engine-confirm', 'engine-launch'):
        profile = request.get('profile')
        if profile not in ('blue', 'yellow') or type(request.get('revision')) is not int:
            raise ManagementError('INVALID_CATALOGUE_REQUEST')
        key = (request['revision'], request.get('run_id'), request.get('launch_revision'))
        if request['action'] == 'engine-confirm':
            _confirmations.pop(profile, None)
            result = accounts.catalogue_request(request)
            if result.get('confirmed') is not True:
                raise ManagementError('PROFILE_SETTINGS_UNVERIFIED')
            token = secrets.token_urlsafe(24)
            _confirmations[profile] = (key, token, time.monotonic()+120)
            return dict(confirmed=True, confirmation=token)
        expected = _confirmations.pop(profile, None)
        token = request.get('confirmation')
        if (not expected or expected[0] != key or time.monotonic() >= expected[2]
                or not isinstance(token, str) or not token.isascii()
                or not secrets.compare_digest(expected[1], token)):
            raise ManagementError('PROFILE_CONFIRM_SETTINGS_REQUIRED')
        request = {k:v for k,v in request.items() if k != 'confirmation'}

    if request.get('action') in ('terminal-start', 'terminal-release'):
        if (set(request) != {'action', 'role', 'confirm_quiesced'}
                or request['confirm_quiesced'] is not True):
            raise ManagementError('CONFIRM_QUIESCED_REQUIRED')
        action = 'start' if request['action'] == 'terminal-start' else 'stop'
        return system.terminal_lifecycle(action, request['role'])
    return accounts.catalogue_request(request)


def exposure():
    """On-demand host inventory, independently verified per role and operation."""
    from concurrent.futures import ThreadPoolExecutor

    def role_inventory(role):
        sections={}
        for action in ('positions','orders'):
            try:
                data=accounts.observe(role,action)
                rows=data[action]
                if (data.get('source')!='persistent_worker_live'
                        or data.get('terminal_ownership_verified') is not True
                        or not 0<=time.time()-data['observed_unix']<=5
                        or len(rows)>200 or not all(isinstance(item,dict) for item in rows)):
                    raise ManagementError('ACCOUNT_DATA_UNAVAILABLE')
                sections[action]=dict(available=True,observed_unix=data['observed_unix'],
                    items=[fields(item,('ticket','symbol','type','volume','price','sl','tp','profit')) for item in rows])
            except (ManagementError,TypeError,KeyError,AttributeError):
                sections[action]=dict(available=False,items=[])
        return sections

    with ThreadPoolExecutor(max_workers=2) as pool:
        roles=dict(zip(ROLES,pool.map(role_inventory,ROLES)))
    now=time.time()
    for sections in roles.values():
        for section in sections.values():
            if section['available'] and not 0<=now-section['observed_unix']<=5:
                section.update(available=False,items=[])
    return dict(roles=roles,trading_authorized=False)

def chart():
    """Closed candles via the managed observers, independent of entry freshness."""
    from concurrent.futures import ThreadPoolExecutor

    def role_chart(role):
        try:
            observation = accounts.observe(role, 'chart')
            if (observation['source'] != 'persistent_worker_live'
                    or observation['terminal_ownership_verified'] is not True):
                raise ManagementError('ACCOUNT_DATA_UNAVAILABLE')
            bars = observation['bars']
            if not 0 < len(bars) <= 31:
                raise ManagementError('BARS_UNAVAILABLE')
            return {'available': True, 'items': [fields(bar, (
                'openTime', 'open', 'high', 'low', 'close')) for bar in bars]}
        except (ManagementError, KeyError, TypeError, AttributeError):
            return {'available': False, 'items': []}

    with ThreadPoolExecutor(max_workers=2) as pool:
        return dict(symbol='XAUUSD', timeframe='M1', roles=dict(zip(ROLES, pool.map(role_chart, ROLES))))
