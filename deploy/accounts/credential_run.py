#!/usr/bin/env python3
"""Credential-to-environment adapter. All broker work remains unprivileged/read-only."""
import json,os,resource,sys,subprocess,importlib.util,time,socket,fcntl
from contextlib import closing
from pathlib import Path
from profiles import HOME,BRIDGE,STATE,ROLES,AdminError,profile,identity,permitted,match_bridge,require,safe_error
sys.path.insert(0,str(HOME/'.local/opt/linux-mt5/current/src'))
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.accounts import BrokerAccounts
from linux_mt5.bridge.startup import managed_attachment, startup_wait, backoff_bounds
from audit_adapter import ReadOnlyAuditWorker

# Fixed codes only: never print broker strings, credential values or request payloads.
PROBE_FAILURE_CODES = frozenset({
    'MT5_CONNECT', 'MT5_CALL_UNCONFIRMED', 'TERMINAL_OFFLINE', 'NO_ACCOUNT',
    'IDENTITY_MISMATCH', 'MASTER_ACCESS_REQUIRED', 'RC91_AUTHENTICATION_FAILED',
    'TERMINAL_NOT_READY', 'TERMINAL_AMBIGUOUS', 'TERMINAL_IDENTITY_UNVERIFIED',
    'TERMINAL_ATTACHMENT_CHANGED', 'TERMINAL_INVENTORY_UNVERIFIED',
})


class ObserverBridge(Bridge):
    readiness_timeout = None
    last_probe_failure = None
    ownership_observed = False

    def request(self, account_id, operation, payload=None, **options):
        require(operation in ('probe','configuration','exposure','positions','observer_orders','observer_history','bars_m1','time_tick'),'RC91_READ_ONLY')
        entry = self.config['accounts'][account_id]
        wait = startup_wait(45) if self.readiness_timeout is None else self.readiness_timeout
        if operation == 'probe':
            self.last_probe_failure = None
            self.ownership_observed = False
        with managed_attachment(self, entry, wait) as expected:
            supplied=options.pop('expected_process',None)
            require(supplied is None or supplied==expected,'TERMINAL_ATTACHMENT_CHANGED')
            result = super().request(account_id,operation,payload,expected_process=expected,**options)
            if operation == 'probe' and isinstance(result,dict):
                # managed_attachment verified current boot, receipt, PID and creation time.
                # The worker also validates expected_process on the probe.
                self.ownership_observed = bool(expected and result.get('connected') is True
                                               and 'failure' not in result)
                failure = result.get('failure')
                if isinstance(failure,str) and failure in PROBE_FAILURE_CODES:
                    self.last_probe_failure = failure
            return result

    def terminal_request(self, terminal, operation, payload=None):
        require(operation == 'terminal_status','RC91_READ_ONLY')
        return super().terminal_request(terminal,operation,payload)


def bridge():return ObserverBridge(STATE,BRIDGE,worker_factory=ReadOnlyAuditWorker)

def environment(wait=0):
    require(os.geteuid()!=0,'NON_ROOT_RUNTIME_REQUIRED')
    resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.umask(0o077)
    os.environ.update(WINEDLLOVERRIDES='mscoree,mshtml=',HOME=str(HOME),WINEPREFIX=str(HOME/'.local/share/linux-mt5/wine'),DISPLAY=':97',XAUTHORITY=str(HOME/'.config/linux-mt5/Xauthority'),LINUX_MT5_HOME=str(STATE),LINUX_MT5_BRIDGE_CONFIG=str(BRIDGE))
    deadline=time.monotonic()+wait
    delay,maximum=backoff_bounds()
    while True:
        try:
            display=subprocess.run(['xdpyinfo'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                   timeout=min(5,max(.01,deadline-time.monotonic())) if wait else 5)
            if display.returncode==0:break
        except subprocess.TimeoutExpired:
            pass
        remaining=deadline-time.monotonic()
        require(remaining>0,'DISPLAY_UNAVAILABLE')
        time.sleep(min(delay,remaining))
        delay=min(maximum,delay*2)
    for key in ('MT5_PROP_PASSWORD','MT5_PERSONAL_PASSWORD'):os.environ.pop(key,None)

def load(p):
    permitted(p)
    require(p['enabled'],'ACCOUNT_DISABLED')
    require(p.get('credential_binding')==identity(p),'PASSWORD_ENTRY_REQUIRED')
    directory=os.environ.get('CREDENTIALS_DIRECTORY');require(bool(directory),'SYSTEMD_CREDENTIAL_REQUIRED')
    path=Path(directory)/p['credential_id'];require(path.is_file() and not path.is_symlink(),'SYSTEMD_CREDENTIAL_REQUIRED')
    password=path.read_bytes().decode('utf-8')
    require(0<len(password)<=1024 and not any(c in password for c in '\r\n\x00'),'CREDENTIAL_INVALID')
    os.environ[p['password_env']]=password

def verify(b,p):
    match_bridge(p,b.config)
    try:
        report=BrokerAccounts(b).status(p['alias'],record_event=False)
    except Exception as error:
        # BrokerAccounts.status intentionally collapses unsuccessful probes.
        # Preserve only the allowlisted observer diagnostic, not exception text.
        code=getattr(b,'last_probe_failure',None)
        if getattr(error,'code',None)=='CONNECTION_UNVERIFIED' and isinstance(code,str) and code in PROBE_FAILURE_CODES:
            raise AdminError(code) from None
        raise
    require(type(report.get('trade_mode')) is int and report['trade_mode'] in (0,1,2),'ACCOUNT_MODE_UNVERIFIED')
    require(report.get('account_trading') is True,'MASTER_ACCESS_UNVERIFIED')
    require(report.get('currency')=='USD','USD_ACCOUNT_REQUIRED')
    require(report.get('hedging_mode') is True,'HEDGING_ACCOUNT_REQUIRED')
    return report

def run_terminal(role, action):
    command=[str(HOME/'.local/bin/trade'),'--backend','mt5','mt5','terminal',action,role.upper()]
    if action=='start':command.extend(['--require-managed','--systemd-restart'])
    if action=='stop':command.append('--shutdown')
    if action=='watchdog':command.append('--recover')
    failure='TERMINAL_STOP_UNCONFIRMED' if action=='stop' else 'TERMINAL_START_UNCONFIRMED'
    env=os.environ.copy()
    # START and watchdog acquire the existing coordinated lock with bounded wait.
    # Do not repeat a lifecycle mutation, even when its outcome is ambiguous.
    if action in ('start','watchdog'):
        env['LINUX_MT5_STARTUP_WAIT']='45'
    deadline=time.monotonic()+45
    while True:
        try:
            result=subprocess.run(command,env=env,stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                   text=True,timeout=125 if action in ('start','watchdog') else 80,check=False)
        except subprocess.TimeoutExpired:
            require(False,failure)
        if result.returncode:
            try:
                code=json.loads(result.stdout).get('error',{})
                if isinstance(code,dict):code=code.get('code')
            except (ValueError,TypeError):
                code=None
            # A monitor can take the per-terminal lock immediately after the
            # launch receipt is committed. Retry ONLY the read-only status check.
            if action=='status' and code=='TERMINAL_BUSY':
                remaining=deadline-time.monotonic()
                if remaining>0:
                    time.sleep(min(.25,remaining))
                    if time.monotonic()<deadline:
                        continue
            known={'TERMINAL_STOPPED','TERMINAL_CONTROL','TERMINAL_START_UNCONFIRMED',
                   'TERMINAL_BUSY','TERMINAL_UNMANAGED','ACCOUNT_BUSY','EXPOSURE_UNVERIFIED',
                   'TERMINAL_IDENTITY_UNVERIFIED','TERMINAL_STOP_UNCONFIRMED'}
            require(False,code if isinstance(code,str) and code in known else failure)
        try:
            document=json.loads(result.stdout)
            require(isinstance(document,dict) and document.get('ok') is True,failure)
            return document.get('data',document)
        except (ValueError,TypeError):
            require(False,failure)


def notify_ready(role):
    address=os.environ.get('NOTIFY_SOCKET')
    require(bool(address),'SYSTEMD_NOTIFY_UNAVAILABLE')
    if address.startswith('@'):address=chr(0)+address[1:]
    with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as channel:
        channel.connect(address)
        channel.sendall(('READY=1\nSTATUS=Managed '+role.upper()+' terminal verified').encode())


def stop_start_unit(role):
    unit='linux-mt5-terminal-start-'+role.upper()+'.service'
    active=subprocess.run(['systemctl','--system','is-active','--quiet',unit],
                          stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,timeout=10,check=False)
    require(active.returncode in (0,3),'TERMINAL_CGROUP_STATE_UNVERIFIED')
    if active.returncode==0:
        stopped=subprocess.run(['systemctl','--system','stop',unit],
                               stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL,timeout=30,check=False)
        require(stopped.returncode==0,'TERMINAL_CGROUP_STOP_UNCONFIRMED')
    after=subprocess.run(['systemctl','--system','is-active','--quiet',unit],
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,timeout=10,check=False)
    require(after.returncode==3,'TERMINAL_CGROUP_STOP_UNCONFIRMED')


def main():
    role,action=sys.argv[1:3];require(role in ROLES,'UNKNOWN_ROLE')
    environment(startup_wait(45) if action in ('monitor','terminal-start','terminal-stop') else 0)
    if action in ('terminal-start','terminal-stop'):
        STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(STATE/'wine-lifecycle.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        with os.fdopen(fd,'a') as lock:
            deadline=time.monotonic()+120
            while True:
                try:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    require(time.monotonic()<deadline,'WINE_LIFECYCLE_BUSY')
                    time.sleep(.25)
            return dispatch(role,action)
    return dispatch(role,action)


def dispatch(role,action):
    p=profile(role)
    if action=='preflight':
        for r in ROLES:load(profile(r))
        # Existing RC9 script has only observation calls and never authorizes orders.
        script=Path(__file__).with_name('rc9_preflight.py')
        spec=importlib.util.spec_from_file_location('rc91_preflight',script)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        b=bridge()
        try:
            for r in ROLES:verify(b,profile(r))
            result=module.inspect_pair(b,('PROP','PERSONAL'),(float(sys.argv[3]),float(sys.argv[4])))
        finally:b.close()
        result.update(schema_version=1,status='blocked' if result['issue'] else 'observed',trading_authorized=False)
        print(json.dumps(result,allow_nan=False));return 2 if result['issue'] else 0
    load(p)
    if action=='terminal-start':
        # Type=notify + ExitType=cgroup leaves the Wine child owned after this helper exits.
        before=run_terminal(role,'status')
        desired=before.get('desired') or {}
        # A same-boot missing managed process must use the durable watchdog
        # budget, not the explicit restart path. Never retry uncertain receipts.
        if (before.get('status')=='stopped' and before.get('last_operation')=='running'
                and before.get('record_boot_id')==before.get('boot_id')):
            recovered=run_terminal(role,'watchdog')
            require(recovered.get('status')=='recovered','TERMINAL_RECOVERY_NOT_CONFIRMED')
            started=run_terminal(role,'status')
        else:
            if before.get('record_boot_id') and before.get('record_boot_id')!=before.get('boot_id'):
                require(desired.get('autostart') is True and desired.get('desired_running') is True
                        and not desired.get('hold_active'),'TERMINAL_AUTOSTART_DISABLED')
            started=run_terminal(role,'start')
        require(started.get('status')=='running' and started.get('managed') is True
                and len(started.get('processes',[]))==1,'TERMINAL_START_UNCONFIRMED')
        observed=run_terminal(role,'status')
        require(observed.get('status')=='running' and observed.get('managed') is True
                and observed.get('lifecycle_status')=='running_managed'
                and len(observed.get('processes',[]))==1,'TERMINAL_START_UNCONFIRMED')
        print(json.dumps({'role':role,'terminal_action':action,'managed':True,
                          'process_survival_check':True,'trading_authorized':False}))
        notify_ready(role)
        return 0
    if action=='terminal-stop':
        stopped=run_terminal(role,'stop')
        require(stopped.get('status')=='stopped','TERMINAL_STOP_UNCONFIRMED')
        stop_start_unit(role)
        print(json.dumps({'role':role,'terminal_action':action,'shutdown_scope':'current_boot',
                          'managed_stop_confirmed':True,'trading_authorized':False}))
        return 0
    if action=='monitor':
        from persistent_service import serve
        return serve(role)
    b=bridge()
    try:
        if action=='diagnose':
            match_bridge(p,b.config)
            observed=b.request(p['alias'],'probe')
            failures={'MT5_CONNECT','MT5_CALL_UNCONFIRMED','TERMINAL_OFFLINE','NO_ACCOUNT',
                      'IDENTITY_MISMATCH','MASTER_ACCESS_REQUIRED','RC91_AUTHENTICATION_FAILED'}
            failure=observed.get('failure')
            result={'ok':failure is None,'failure':failure if failure in failures else ('PROBE_FAILED' if failure else None),
                    'numeric_code':observed.get('code') if type(observed.get('code')) is int else None,
                    'identity_matches':str(observed.get('login'))==p['login'] and observed.get('server')==p['server'],
                    'connected':observed.get('connected') is True,'trading_authorized':False}
            print(json.dumps(result));return 0 if result['ok'] else 2
        if action=='benchmark':
            from live_validate import benchmark
            print(json.dumps(benchmark(b,p),allow_nan=False));return 0
        report=verify(b,p);accounts=BrokerAccounts(b)
        if action=='status':result={'ok':True,'profile':{k:p[k] for k in ('alias','login','server','enabled','dry_run','authentication')},'observed':report,'master_permission_observed':True,'trading_authorized':False}
        elif action=='audit':
            import math
            require(math.isfinite(float(sys.argv[3])) and float(sys.argv[3])>0,'INVALID_VOLUME')
            spec=b.request(p['alias'],'configuration',{'symbol':'XAUUSD','volume':float(sys.argv[3]),'tick_offset_minutes':b.config['accounts'][p['alias']].get('tick_offset_minutes',0)})
            exposure=b.request(p['alias'],'exposure')
            age=spec.get('adjusted_age')
            require(spec.get('state')=='configuration' and exposure.get('state')=='exposure','AUDIT_UNAVAILABLE')
            require(type(age) in (float,int) and -2<=age<=15,'QUOTE_STALE')
            result={'ok':True,'identity':report,'symbol':spec,'exposure':exposure,'dry_run':True,'trading_authorized':False}
        elif action=='exposure':
            exposure=b.request(p['alias'],'exposure')
            require(exposure.get('state')=='exposure' and type(exposure.get('positions')) is int
                    and type(exposure.get('orders')) is int,'EXPOSURE_UNVERIFIED')
            result={'ok':True,'identity':report,'exposure':exposure,'trading_authorized':False}
        elif action=='select-identity':
            candidate=dict(p,login=sys.argv[3],server=sys.argv[4])
            permitted(candidate)
            # Catalogue selection is a management-only operation. Do not mix
            # old trading receipts with a different login under the same alias.
            for table in ('requests','positions','broker_requests','broker_jobs'):
                if accounts._exists(table):
                    require(b.store.db.execute('SELECT 1 FROM '+table+' LIMIT 1').fetchone() is None,
                            'ACCOUNT_HISTORY_REVIEW_REQUIRED')
            result=accounts.edit(p['alias'],login=candidate['login'],server=candidate['server'])
        elif action=='disable':result=accounts.unassign(p['alias'])
        elif action=='set-login':result=accounts.edit(p['alias'],login=sys.argv[3])
        elif action=='set-server':result=accounts.edit(p['alias'],server=sys.argv[3])
        else:require(False,'UNSUPPORTED_CREDENTIAL_ACTION')
    finally:b.close()
    if action in ('status','audit','exposure'):result.update(source='cold_live',stale=False,observed_unix=__import__('time').time())
    print(json.dumps(result,allow_nan=False));return 0
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:
        code=safe_error(e)
        print(json.dumps({'ok':False,'error':code,'trading_authorized':False}));sys.exit(2)
