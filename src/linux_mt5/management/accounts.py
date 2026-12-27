"""Read-only warm observer transport and fixed privileged account helper."""
import json
import os
from pathlib import Path
import pwd
import socket
import stat
import struct
import subprocess
import time

from .errors import ManagementError, require

RUNTIME_USER = 'mt5-linux' if Path('/etc/30na-mt5-linux').is_file() else 'linux-mt5'
ROLES = ('prop', 'personal')
HELPER = '/usr/local/sbin/mt5-account'
READS = ('status', 'snapshot', 'health', 'positions', 'orders', 'history', 'engine_market', 'exposure', 'chart')
FIELDS = ('login', 'server', 'balance', 'equity', 'currency', 'margin', 'free_margin',
          'margin_level', 'connected', 'verified', 'checked_at', 'trade_mode', 'dry_run')


def rpc(role, action):
    require(role in ROLES and action in READS, 'READ_ONLY_OPERATION_REQUIRED')
    try:
        uid = pwd.getpwnam(RUNTIME_USER).pw_uid
        path = Path('/run/linux-mt5-account-'+role)/'control.sock'
        info = path.lstat()
        require(stat.S_ISSOCK(info.st_mode) and info.st_uid == uid
                and stat.S_IMODE(info.st_mode) == 0o600, 'UNSAFE_ACCOUNT_SOCKET')
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(12)
            conn.connect(str(path))
            _, peer, _ = struct.unpack('3i', conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            require(peer == uid, 'UNSAFE_ACCOUNT_SERVICE')
            conn.sendall((json.dumps({'action':action})+'\n').encode())
            with conn.makefile('rb') as stream:
                line = stream.readline(65537)
        require(len(line) <= 65536 and line.endswith(b'\n'), 'ACCOUNT_RPC_PROTOCOL')
        result = json.loads(line)
        require(isinstance(result, dict), 'ACCOUNT_RPC_PROTOCOL')
        return result
    except (OSError, KeyError, ValueError):
        raise ManagementError('OBSERVER_UNAVAILABLE') from None


def admin(*args, interactive=False):
    """Only call the installed root-owned adapter, never a user-controlled script."""
    command = [HELPER, '--machine', *args]
    if os.geteuid() != 0:
        command = ['/usr/bin/sudo', *([] if interactive else ['-n']), *command]
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE,
                                stderr=None if interactive else subprocess.DEVNULL,
                                stdin=None if interactive else subprocess.DEVNULL,
                                text=True, timeout=600 if interactive else 25)
        value = json.loads(result.stdout)
        require(isinstance(value, dict), 'INVALID_ADMIN_RESPONSE')
        require(result.returncode == 0 and value.get('ok') is not False,
                value.get('error', 'ACCOUNT_OPERATION_FAILED'))
        return value
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise ManagementError('ADMIN_HELPER_UNAVAILABLE_OR_PERMISSION_REQUIRED') from None


def observe(role, action='status', *, expected=None, transport=None):
    response = (transport or rpc)(role, action)
    require(response.get('ok') is True, response.get('error', 'ACCOUNT_UNVERIFIED'))
    require(response.get('trading_authorized') is False and response.get('stale') is False,
            'ACCOUNT_UNVERIFIED')
    observed = response.get('observed', {})
    now = time.time()
    stamp = response.get('observed_unix')
    require(type(stamp) in (float, int) and 0 <= now-stamp <= 30, 'ACCOUNT_STALE')
    require(observed.get('connected') is True and observed.get('verified') is True
            and type(observed.get('trade_mode')) is int and observed['trade_mode'] in (0,1,2) and observed.get('dry_run') is True,
            'ACCOUNT_UNVERIFIED')
    if expected is not None:
        require(str(observed.get('login')) == expected['Login']
                and observed.get('server') == expected['Server'], 'IDENTITY_MISMATCH')
    data = {k: observed[k] for k in FIELDS if k in observed}
    data.update(role=role, source=response.get('source'), observed_unix=stamp, stale=False,
                trading_authorized=False,
                terminal_ownership_verified=response.get('terminal_ownership_verified') is True)
    if action == 'chart':
        chart = response.get('chart')
        require(isinstance(chart,dict) and chart.get('state')=='bars_m1'
                and chart.get('symbol')=='XAUUSD' and isinstance(chart.get('bars'),list),
                'BARS_UNAVAILABLE')
        data['bars'] = chart['bars']
    if action in ('positions','orders','history'):
        rows = response.get(action)
        require(isinstance(rows,list), 'ACCOUNT_DATA_UNAVAILABLE')
        data[action] = rows
        if action == 'history':
            data['window_seconds'] = response.get('window_seconds')
    return data


def resolve(ref):
    # Explicit role aliases are not guessed as names; ambiguous plain tokens
    # (including login/id collisions) are resolved under the root book lock.
    if ref.startswith('role:'):
        role = ref[5:].lower()
        require(role in ROLES, 'UNKNOWN_ROLE')
        return role, None
    record = admin('book','resolve',ref)['account']
    role = record.get('active_role')
    require(role in ROLES, 'ACCOUNT_NOT_SELECTED')
    return role, record


def account_read(ref, action):
    role, record = resolve(ref)
    response = observe(role, action if action in ('positions','orders','history') else 'status', expected=record)
    if action in ('balance','equity','margin'):
        fields = (action,'currency','observed_unix','source','stale','role','trading_authorized')
        require(action in response, 'ACCOUNT_DATA_UNAVAILABLE')
        return {k:response[k] for k in fields}
    return response

def list_accounts():
    value=admin('book','list-v2')
    for record in value['accounts']:
        role=record.get('active_role')
        if role in ROLES:
            try:
                observed=observe(role,'snapshot',expected=record)
                record.update(currency=observed['currency'],verified=True,
                              observed_unix=observed['observed_unix'])
            except (ManagementError, KeyError):
                record.update(currency=None,verified=False)
    return value


def catalogue_request(request):
    """Fixed root adapter, JSON on stdin only; never prompt or log secrets."""
    command = [HELPER, '--machine', 'catalogue-v2']
    if os.geteuid() != 0:
        command = ['/usr/bin/sudo', '-n', *command]
    try:
        payload = json.dumps(request, allow_nan=False).encode()
        require(len(payload)<=16384, 'INVALID_CATALOGUE_REQUEST')
        if os.getenv('MT5_PRIVATE_CATALOGUE') == '1':
            # Only mounted in the dashboard namespace. Never retry a mutation
            # through sudo if the socket fails or its reply is ambiguous.
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
                peer.settimeout(15)
                peer.connect('/run/mt5-catalogue-2711.sock')
                peer.sendall(payload)
                peer.shutdown(socket.SHUT_WR)
                with peer.makefile('rb') as reply:
                    raw = reply.read(4194305)
                require(len(raw)<=4194304, 'INVALID_ADMIN_RESPONSE')
                value = json.loads(raw)
                require(isinstance(value,dict), 'INVALID_ADMIN_RESPONSE')
                require(value.get('ok') is not False,
                        value.get('error','ADMIN_HELPER_UNAVAILABLE_OR_PERMISSION_REQUIRED'))
                return value
        result = subprocess.run(command, input=payload, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=15)
        value = json.loads(result.stdout)
        require(isinstance(value,dict), 'INVALID_ADMIN_RESPONSE')
        require(result.returncode==0 and value.get('ok') is not False,
                value.get('error','ADMIN_HELPER_UNAVAILABLE_OR_PERMISSION_REQUIRED'))
        return value
    except (OSError,ValueError,subprocess.TimeoutExpired):
        raise ManagementError('ADMIN_HELPER_UNAVAILABLE_OR_PERMISSION_REQUIRED') from None

def catalogue_observed(value):
    """Project authenticated host snapshots into role-free route readiness.

    Only the existing fixed observers are read; one snapshot per mapped role.
    No exposure, authorization, account switch or live execution is inferred.
    """
    observations={}
    for record in value['accounts']:
        role=record.get('host_binding')
        if role in ROLES and record.get('kind')=='broker':
            record.update(verified=False,balance=None,currency=None)
            record.pop('observed_unix',None)
            record.pop('balance_source',None)
            try:
                observed=observe(role,'snapshot',expected=record)
                record.update(verified=True,balance=observed['balance'],currency=observed['currency'],
                              observed_unix=observed['observed_unix'],balance_source='authenticated_snapshot')
                observations[record['number']]=(role,observed)
            except (ManagementError,KeyError):
                pass
    for route in value.get('execution',{}).get('readiness',{}).values():
        route['blockers']=[code for code in route['blockers'] if code not in
                           ('BROKER_OBSERVER_UNVERIFIED','BROKER_TERMINAL_OWNERSHIP_UNVERIFIED')]
        for binding in route['bindings'].values():
            if binding['kind']!='broker':
                continue
            mapped=observations.get(binding['number'])
            verified=mapped is not None and mapped[0]==binding['host_role']
            evidence=mapped[1] if verified else {}
            ownership=verified and evidence.get('terminal_ownership_verified') is True
            binding.update(observer_verified=verified,terminal_ownership_verified=ownership,
                           observed_unix=evidence.get('observed_unix'),observation_source=evidence.get('source'))
            if not verified:
                route['blockers'].append('BROKER_OBSERVER_UNVERIFIED')
            elif not ownership:
                route['blockers'].append('BROKER_TERMINAL_OWNERSHIP_UNVERIFIED')
        route['blockers']=list(dict.fromkeys(route['blockers']))
        route['broker_execution_authorized']=False
    return value

def broker_binding_preflight(value,profile,*,transport=None):
    """Fixed, on-demand current exposure evidence for a prepared profile.

    No pin/lease, permission, trade request or account switch is created.
    A fresh response must agree with the credential-backed host mapping.
    """
    from concurrent.futures import ThreadPoolExecutor
    import math
    route=value.get('execution',{}).get('readiness',{}).get(profile)
    require(isinstance(route,dict),'PROFILE_HELPER_UNAVAILABLE')
    records={r['number']:r for r in value['accounts']}
    def verify(side,binding):
        result=dict(side=side,number=binding['number'],kind=binding['kind'],
                    verified=False,exposure_empty=None,trading_authorized=False)
        if binding['kind']!='broker':
            return dict(result,reason='LOCAL_LEDGER_NOT_PROBED')
        role=binding.get('host_role');record=records.get(binding['number'])
        try:
            require(role in ROLES and record and record.get('host_binding')==role
                    and binding.get('credential_present') is True and binding.get('identity_bound') is True
                    and binding.get('host_credential_bound') is True
                    and isinstance(binding.get('host_terminal'),str),'BROKER_HOST_BINDING_REQUIRED')
            response=(transport or rpc)(role,'exposure')
            require(isinstance(response,dict),'BROKER_EXPOSURE_UNVERIFIED')
            observed=response.get('identity',{})
            require(isinstance(observed,dict),'BROKER_EXPOSURE_UNVERIFIED')
            stamp=response.get('observed_unix')
            require(response.get('ok') is True and response.get('stale') is False
                    and response.get('source')=='persistent_worker_live'
                    and response.get('terminal_ownership_verified') is True
                    and response.get('trading_authorized') is False
                    and type(stamp) in (float,int) and math.isfinite(stamp) and 0<=time.time()-stamp<=5,
                    'BROKER_EXPOSURE_UNVERIFIED')
            require(observed==response.get('observed') and observed.get('connected') is True
                    and observed.get('verified') is True and observed.get('dry_run') is True
                    and type(observed.get('trade_mode')) is int and observed['trade_mode'] in (0,1,2) and str(observed.get('login'))==record['Login']
                    and observed.get('server')==record['Server'] and observed.get('terminal')==binding['host_terminal'],
                    'BROKER_IDENTITY_MISMATCH')
            exposure=response.get('exposure',{})
            require(isinstance(exposure,dict) and all(type(exposure.get(k)) is int and exposure[k]>=0 for k in ('positions','orders')),
                    'BROKER_EXPOSURE_UNVERIFIED')
            result.update(verified=True,observed_unix=stamp,host_role=role,currency=observed.get('currency'),
                          positions=exposure['positions'],orders=exposure['orders'],
                          exposure_empty=exposure['positions']==exposure['orders']==0)
        except (ManagementError,KeyError,TypeError,ValueError) as error:
            result['reason']=error.code if isinstance(error,ManagementError) else 'BROKER_EXPOSURE_UNVERIFIED'
        return result
    bindings=route['bindings']
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(verify,side,binding) for side,binding in bindings.items()]
        results=[f.result() for f in futures]
    # Both observations must still be fresh at publication; never turn
    # a stale first response into a simultaneous empty-exposure assertion.
    now=time.time()
    for result in results:
        if result['verified'] and not 0<=now-result['observed_unix']<=5:
            result.update(verified=False,exposure_empty=None,reason='BROKER_EXPOSURE_UNVERIFIED')
    broker=[result for result in results if result['kind']=='broker']
    roles=[result.get('host_role') for result in broker]
    return dict(profile=profile,route=route['route'],bindings=results,
                external_exposure_empty=len(bindings)==2 and route['route'] in ('broker','mixed') and bool(broker)
                and all(r['verified'] and r['exposure_empty'] for r in broker)
                and len(set(roles))==len(roles),trading_authorized=False,broker_execution_authorized=False)
