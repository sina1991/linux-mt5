"""Bounded management queries; no Bridge, Store or order execution client."""
import json
import os
from pathlib import Path
import sqlite3
from ..contracts import TradeError
import subprocess

from .accounts import ROLES, observe, admin
from .errors import ManagementError, require
from ..ops import runtime, snapshot
from ..bridge.time_policy import tm_clock, tm_thresholds
from ..bridge.clock_observation import ClockObservation
from ..units.data import report_snapshot

HOME = Path.home()
CONFIG = HOME/'.config/linux-mt5'
STATE = Path(os.environ.get('LINUX_MT5_HOME', HOME/'.local/state/linux-mt5'))


def systemctl(user, *args):
    try:
        return subprocess.run(['/usr/bin/systemctl', '--user' if user else '--system', *args],
                              capture_output=True,text=True,timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        raise ManagementError('SYSTEMD_UNAVAILABLE') from None


def service_state(unit, user=True):
    try:
        result = systemctl(user,'show',unit,'--property=LoadState,ActiveState,SubState,UnitFileState')
        fields = dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
        require(result.returncode == 0 and fields.get('LoadState') == 'loaded', 'SERVICE_UNAVAILABLE')
        return {'unit':unit, 'state':fields.get('ActiveState'), 'substate':fields.get('SubState'),
                'enablement':fields.get('UnitFileState')}
    except ManagementError as error:
        return {'unit':unit, 'state':'unknown','error':error.code}


def terminal_status():
    # Systemd readiness is not proof of Windows process ownership.
    return {'roles':{role:service_state('linux-mt5-terminal@'+role.upper()+'.service') for role in ROLES},
            'ownership_verified':False}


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
    except (OSError, ValueError, sqlite3.Error, TradeError):
        raise ManagementError('CLOCK_EVIDENCE_UNAVAILABLE') from None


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
    return dict(accounts=accounts, terminals=terminal_status(), watchdog=watchdog_status(), clock=clock,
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
