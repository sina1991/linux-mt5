"""Bounded management queries; no Bridge, Store or order execution client."""
import json
import os
from pathlib import Path
import sqlite3
import stat
import pwd
import time
from ..contracts import TradeError
import subprocess

from .accounts import RUNTIME_USER, ROLES, observe, admin
from .errors import ManagementError, require
from ..ops import runtime, snapshot
from ..bridge.time_policy import tm_clock, tm_thresholds
from ..bridge.clock_observation import ClockObservation
from ..units.data import report_snapshot

HOME = Path.home()
CONFIG = HOME/'.config/linux-mt5'
STATE = Path(os.environ.get('LINUX_MT5_HOME', HOME/'.local/state/linux-mt5'))


def user_bus_environment():
    """Use only the current non-root user's canonical, private runtime bus."""
    env = os.environ.copy()
    uid = os.geteuid()
    if uid == 0:
        return env
    directory = Path('/run/user') / str(uid)
    try:
        info = directory.lstat()
        bus = (directory/'bus').lstat()
        if (stat.S_ISDIR(info.st_mode) and info.st_uid == uid
                and stat.S_IMODE(info.st_mode) == 0o700
                and stat.S_ISSOCK(bus.st_mode) and bus.st_uid == uid):
            env.update(XDG_RUNTIME_DIR=str(directory),
                       DBUS_SESSION_BUS_ADDRESS='unix:path='+str(directory/'bus'))
    except OSError:
        pass
    return env


def systemctl(user, *args, timeout=10):
    try:
        return subprocess.run(['/usr/bin/systemctl', '--user' if user else '--system', *args],
                              capture_output=True,text=True,timeout=timeout,
                              env=user_bus_environment() if user else None)
    except (OSError, subprocess.TimeoutExpired):
        raise ManagementError('SYSTEMD_UNAVAILABLE') from None


def service_state(unit, user=True):
    try:
        result = systemctl(user,'show',unit,'--property=LoadState,ActiveState,SubState,UnitFileState')
        fields = {}
        for line in result.stdout.splitlines():
            key,sep,value=line.partition('=')
            require(sep and key not in fields,'SERVICE_UNAVAILABLE')
            fields[key]=value
        require(result.returncode == 0 and fields.get('LoadState') == 'loaded'
                and fields.get('ActiveState') in ('active','inactive','failed','activating','deactivating',
                                                  'reloading','maintenance','refreshing'),
                'SERVICE_UNAVAILABLE')
        return {'unit':unit, 'state':fields.get('ActiveState'), 'substate':fields.get('SubState'),
                'enablement':fields.get('UnitFileState')}
    except ManagementError as error:
        return {'unit':unit, 'state':'unknown','error':error.code}


def terminal_status(snapshots=None):
    roles = {}
    for role in ROLES:
        service = service_state('linux-mt5-terminal@'+role.upper()+'.service')
        try:
            account = (observe(role, 'snapshot') if snapshots is None else snapshots.get(role, {}))
        except ManagementError:
            account = {}
        stamp = account.get('observed_unix')
        verified = (service.get('state') == 'active'
                    and account.get('terminal_ownership_verified') is True
                    and account.get('stale') is False
                    and type(stamp) in (float, int) and 0 <= time.time()-stamp <= 5)
        service.update(ownership_verified=verified,
                       ownership_source='authenticated_observer_snapshot' if verified else None,
                       ownership_observed_unix=stamp if verified else None)
        roles[role] = service
    return {'roles':roles,'ownership_verified':all(v['ownership_verified'] for v in roles.values())}


def runtime_user():
    try:
        return os.geteuid()!=0 and os.geteuid()==pwd.getpwnam(RUNTIME_USER).pw_uid
    except KeyError:
        return False


def terminal_lifecycle(action, role):
    """Use existing credential-backed wrapper; operator quiesces writers first."""
    require(action in ('start','stop') and role in ROLES,'INVALID_LIFECYCLE')
    require(runtime_user(),'RUNTIME_USER_REQUIRED')
    suffix=role.upper()
    for unit,user in [('linux-mt5-account-'+role+'.service',False),
                      ('linux-mt5-watchdog@'+suffix+'.timer',True),
                      ('linux-mt5-watchdog@'+suffix+'.service',True),
                      *((unit,True) for unit in ('linux-mt5-monitor.service','linux-mt5-paper.service',
                                                 'linux-mt5-pair-watch.service'))]:
        require(service_state(unit,user).get('state') == 'inactive','QUIESCE_SERVICES_FIRST')
    unit='linux-mt5-terminal@'+suffix+'.service'
    expected='inactive' if action=='start' else 'active'
    require(service_state(unit).get('state')==expected,'TERMINAL_REVIEW_REQUIRED')
    # The existing helper owns exposure checking, shutdown holds and receipt writes.
    try:
        result=systemctl(True,action,unit,timeout=540)
    except ManagementError:
        raise ManagementError('TERMINAL_LIFECYCLE_UNCONFIRMED') from None
    require(result.returncode==0,'TERMINAL_LIFECYCLE_UNCONFIRMED')
    state=service_state(unit)
    require(state.get('state')==('active' if action=='start' else 'inactive'),
            'TERMINAL_LIFECYCLE_UNCONFIRMED')
    start=service_state('linux-mt5-terminal-start-'+suffix+'.service',False)
    require(start.get('state')==('active' if action=='start' else 'inactive'),
            'TERMINAL_LIFECYCLE_UNCONFIRMED')
    # 'active' is the wrapper and system START cgroup, not a fresh Windows
    # inventory. The credential helper verifies exposure/identity internally.
    return {'role':role,'action':action,'service':state,'start_helper':start,
            'trading_authorized':False,'ownership_verified':False}


def watchdog_status():
    return {'roles':{role:service_state('linux-mt5-watchdog@'+role.upper()+'.timer') for role in ROLES}}


def time_status():
    try:
        config = json.loads((CONFIG/'bridge.json').read_text())
        with report_snapshot(STATE/'broker') as db:
            row = db.execute('SELECT value FROM states WHERE key=?',('time:clock:v1',)).fetchone()
        result = tm_clock(json.loads(row[0]) if row else None, ClockObservation().observe(),
                          tm_thresholds(config.get('clock_policy')))
        return result
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, TradeError):
        raise ManagementError('CLOCK_EVIDENCE_UNAVAILABLE') from None


def time_diagnose():
    """Report host synchronization claims separately from independent evidence."""
    try:
        clock=time_status()
    except ManagementError as error:
        clock={'clock_health':'unknown','blocking_reason':error.code}
    keys=('NTPSynchronized','NTP')
    host=dict.fromkeys(keys)
    error=None
    try:
        # timedatectl accepts repeated property selectors; a comma-joined
        # selector can silently produce no matching properties.
        result=subprocess.run(['/usr/bin/timedatectl','show','--no-pager',
                               '--property=NTPSynchronized','--property=NTP'],
                              capture_output=True,text=True,timeout=5)
        if result.returncode:
            error='HOST_SYNC_QUERY_FAILED'
        else:
            fields={}
            for line in result.stdout.splitlines():
                key,sep,value=line.partition('=')
                if key in keys:
                    # Reject duplicate or malformed data rather than guessing.
                    fields[key]=value if sep and key not in fields and value in ('yes','no') else None
            host={key:fields.get(key) for key in keys}
            if any(value is None for value in host.values()):
                error='HOST_SYNC_QUERY_INCOMPLETE'
    except subprocess.TimeoutExpired:
        error='HOST_SYNC_QUERY_TIMEOUT'
    except OSError:
        error='HOST_SYNC_QUERY_UNAVAILABLE'
    return {'clock':clock,'host_sync_claim':host,'host_sync_error':error,
            'independent_attestation_created':False,'trading_authorized':False}


def status():
    accounts = {}
    for role in ROLES:
        try:
            accounts[role] = observe(role, 'snapshot')
        except ManagementError as error:
            accounts[role] = {'role':role,'state':'unknown','error':error.code,'stale':None}
    try:
        clock = time_status()
    except Exception:
        clock = {'state':'unknown','error':'CLOCK_EVIDENCE_UNAVAILABLE'}
    return dict(accounts=accounts, terminals=terminal_status(accounts), watchdog=watchdog_status(), clock=clock,
                observers={r:service_state('linux-mt5-account-'+r+'.service',False) for r in ROLES},
                trading_authorized=False)


def lifecycle(action, role):
    # Scope is observer only. Do not start paper, recovery, or trade services;
    # stop/restart must not implicitly stop or kill a terminal.
    require(action in ('start','stop','restart') and role in ROLES,'INVALID_LIFECYCLE')
    if action == 'restart':
        admin('monitor',role,'off',interactive=True)
    return admin('monitor',role,'off' if action == 'stop' else 'on',interactive=True)


def doctor():
    return runtime.health(HOME/'.local/share/linux-mt5/wine',CONFIG/'bridge.json')


def backup(destination):
    return snapshot.bundle(STATE,CONFIG,destination)


def restore(source,destination):
    return snapshot.bundle(STATE,CONFIG,destination,restore=source)


def risk_status():
    # Report actual configured policy only, not a per-trade risk decision.
    try:
        config=json.loads((CONFIG/'bridge.json').read_text())
        from ..bridge.settings import validate
        validate(config)
        return {'risk_percent':config.get('risk_percent'),
                'configured_accounts':list(config['accounts']),
                'evaluation_performed':False,'trading_authorized':False}
    except (OSError,ValueError,TradeError,KeyError):
        raise ManagementError('RISK_CONFIGURATION_UNAVAILABLE') from None


def reports():
    from ..units.simulation import dispatch
    folder = STATE/'simulations-v1'
    require(not folder.is_symlink(),'UNSAFE_REPORT_DIRECTORY')
    rows = []
    for path in sorted(folder.glob('*.sqlite3')):
        try:
            report = dispatch(STATE,path.stem,'status')
            rows.append({'id':path.stem,'status':report.get('status'),'backend':'simulator'})
        except Exception:
            rows.append({'id':path.stem,'status':'unavailable','backend':'simulator'})
    return {'reports':rows,'broker_verified':False}


def simulation(action, ref=None, source=None):
    if action=='status':
        return reports() | {'execution':False}
    from ..units.simulation import dispatch
    from ..units.strategy_engine import read_request
    scenario=read_request(source) if action=='create' else None
    if scenario is not None:
        require(isinstance(scenario,dict) and 0<len(scenario.get('events',[]))<=100,
                'SIMULATION_INPUT')
    data=dispatch(STATE,ref,action,scenario)
    return data | {'execution':False,'broker_verified':False}


def logs():
    # Journal messages may contain external identifiers. Return metadata ONLY.
    try:
        result = subprocess.run(['/usr/bin/journalctl','--no-pager','-n','50','-o','json',
                                 '--output-fields=__REALTIME_TIMESTAMP,PRIORITY,_SYSTEMD_UNIT,_SYSTEMD_USER_UNIT',
                                 '-u','linux-mt5-account-prop.service','-u','linux-mt5-account-personal.service'],
                                capture_output=True,text=True,timeout=10)
        require(result.returncode == 0,'LOGS_UNAVAILABLE')
        allowed = ('__REALTIME_TIMESTAMP','PRIORITY','_SYSTEMD_UNIT','_SYSTEMD_USER_UNIT')
        return {'entries':[{k:v for k,v in json.loads(line).items() if k in allowed}
                           for line in result.stdout.splitlines()], 'messages_redacted':True}
    except (OSError,ValueError,subprocess.TimeoutExpired):
        raise ManagementError('LOGS_UNAVAILABLE') from None
