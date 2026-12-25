"""Independent read-only socket service; retains one warm worker per account."""
import json,os,signal,socket,struct,time
from pathlib import Path
from profiles import profile,permitted,match_bridge,require,safe_error,identity
from credential_run import bridge,verify

class AccountService:
    def __init__(self,role):
        self.role=role;self.workers={};self.snapshot=None;self.bound_identity=identity(profile(role));self.started=False
    def query(self,action):
        require(action in ('status','audit','exposure','snapshot','health','positions','orders','history'),'READ_ONLY_OPERATION_REQUIRED')
        p=profile(self.role);permitted(p);require(p['enabled'],'ACCOUNT_DISABLED')
        require(identity(p)==self.bound_identity and p.get('credential_binding')==self.bound_identity,'PASSWORD_ENTRY_REQUIRED')
        if action=='health':
            return {'ok':True,'role':self.role,'worker_pids':[w.process.pid for w in self.workers.values() if w.process and w.process.poll() is None],'trading_authorized':False}
        if action=='snapshot':
            require(self.snapshot is not None,'SNAPSHOT_UNAVAILABLE')
            value=dict(self.snapshot);age=time.time()-value['observed_unix']
            value.update(source='cached_snapshot',age_seconds=round(age,3),stale=age<0 or age>5)
            if value['stale']:value.update(ok=False,error='SNAPSHOT_STALE')
            return value
        self.snapshot=None
        started=time.perf_counter();b=bridge();b.workers=self.workers
        # Cold startup may wait for readiness; periodic/RPC queries must not wait on lifecycle locks.
        if self.started:b.readiness_timeout=0
        try:
            match_bridge(p,b.config);observed=verify(b,p)
            result={'ok':True,'profile':{k:p[k] for k in ('alias','login','server','dry_run','enabled','authentication')},
                    'observed':observed,'master_permission_observed':True,'trading_authorized':False,
                    'source':'persistent_worker_live','observed_unix':time.time(),'stale':False,
                    'terminal_ownership_verified':getattr(b,'ownership_observed',False) is True}
            if action=='exposure':
                exposure=b.request(p['alias'],'exposure')
                require(exposure.get('state')=='exposure' and type(exposure.get('positions')) is int
                        and type(exposure.get('orders')) is int,'EXPOSURE_UNVERIFIED')
                result.update(identity=observed,exposure=exposure)
            if action in ('positions','orders','history'):
                if action=='history':
                    from linux_mt5.bridge.time_policy import tm_profile
                    require(tm_profile(b.config['accounts'][p['alias']])['history_source']=='utc_epoch',
                            'HISTORY_TIME_UNVERIFIED')
                operation={'positions':'positions','orders':'observer_orders','history':'observer_history'}[action]
                rows=b.request(p['alias'],operation)
                require(rows.get('state')==operation and isinstance(rows.get(action),list)
                        and len(rows[action])<=200,'ACCOUNT_DATA_UNAVAILABLE')
                result[action]=rows[action]
                if action=='history':
                    result['window_seconds']=rows['window_seconds']
            if action=='audit':
                spec=b.request(p['alias'],'configuration',{'symbol':'XAUUSD','volume':.01,'rc91_fast_snapshot':True,'tick_offset_minutes':b.config['accounts'][p['alias']].get('tick_offset_minutes',0)})
                result.update(identity=observed,symbol=spec,exposure=b.request(p['alias'],'exposure'),dry_run=True)
                require(spec.get("state")=="configuration" and result["exposure"].get("state")=="exposure","AUDIT_UNAVAILABLE")
                age=spec.get("adjusted_age")
                require(type(age) in (float,int) and -2<=age<=15,"QUOTE_STALE")
            result['service_elapsed_ms']=round((time.perf_counter()-started)*1000,3)
            self.started=True
            self.snapshot={k:v for k,v in result.items() if k not in ('positions','orders','history','window_seconds')}
            return result
        finally:
            self.workers=b.workers;b.workers={};b.close()
    def close(self):
        for w in self.workers.values():w.close()
        self.workers.clear()

def serve(role):
    service=AccountService(role);path=Path('/run/linux-mt5-account-'+role)/'control.sock'
    require(path.parent.is_dir(),'ACCOUNT_RUNTIME_DIRECTORY_REQUIRED')
    if path.exists():path.unlink()
    server=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);server.bind(str(path));os.chmod(path,0o600);server.listen(8);server.settimeout(1)
    running=True
    def stop(*_):
        nonlocal running
        running=False
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    try:
        service.query('status')
        notify=os.environ.get('NOTIFY_SOCKET')
        if notify and running:
            with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as ready:
                ready.connect('\0'+notify[1:] if notify.startswith('@') else notify)
                ready.sendall(b'READY=1')
        while running:
            try:conn,_=server.accept()
            except socket.timeout:
                try:service.query('status')
                except Exception:service.snapshot=None
                continue
            with conn:
                conn.settimeout(3)
                try:
                    _,uid,_=struct.unpack('3i',conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                    require(uid in (0,os.geteuid()),'ACCOUNT_RPC_ACCESS_DENIED')
                    with conn.makefile('rb') as stream:line=stream.readline(257)
                    require(len(line)<=256 and line.endswith(b'\n'),'ACCOUNT_RPC_PROTOCOL')
                    request=json.loads(line);require(isinstance(request,dict) and set(request)=={'action'},'ACCOUNT_RPC_PROTOCOL')
                    value=service.query(request['action'])
                except Exception as error:value={'ok':False,'error':safe_error(error),'trading_authorized':False}
                try:conn.sendall((json.dumps(value,allow_nan=False)+'\n').encode())
                except OSError:pass
    finally:
        server.close();service.close();path.unlink(missing_ok=True)
    return 0
