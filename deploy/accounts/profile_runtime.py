"""Unprivileged foreground profile runtime launched once per owner session."""
import fcntl
import json
import os
import resource
import select
import signal
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from profiles import HOME, STATE

sys.path.insert(0,str(HOME/'.local/opt/linux-mt5/current/src'))
from linux_mt5.contracts import require
from linux_mt5.management.profile_run import ProfileRun
from linux_mt5.management.accounts import rpc
from linux_mt5.units.data import Store


CONTROL_DIRECTORY=Path('/run/linux-mt5-profile-control')
CONTROL_OWNER=0


def control_allows_entry(profile,marker):
    # Missing, replaced, corrupt or unreadable control is a stop, never
    # permission. Only root can update the directory and marker.
    try:
        p=CONTROL_DIRECTORY/(profile+'.json')
        if (p.is_symlink() or p.stat().st_uid!=CONTROL_OWNER or p.stat().st_mode & 0o777!=0o644
                or CONTROL_DIRECTORY.is_symlink() or CONTROL_DIRECTORY.stat().st_uid!=CONTROL_OWNER
                or CONTROL_DIRECTORY.stat().st_mode & 0o777!=0o755):
            return False
        return json.loads(p.read_text())==marker and marker['intent']=='run'
    except (OSError,ValueError,TypeError,KeyError):
        return False


class SupervisorWatch:
    """Fail closed if the original supervisor exits or cannot be watched."""
    def __init__(self,pid):
        self.fd=None
        self.poller=select.poll()
        try:
            if type(pid) is not int or pid<=1:
                return
            self.fd=os.pidfd_open(pid)
            self.poller.register(self.fd,select.POLLIN)
        except (OSError,AttributeError,TypeError):
            self.close()

    def stopped(self):
        return self.fd is None or bool(self.poller.poll(0))

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd=None


def broker_session(request,stopping):
    from contextlib import closing, nullcontext
    cash=closing(Store(STATE/'profile-local')) if request['ticket']['backend']=='mixed' else nullcontext()
    with cash as local_store:
        return _broker_session(request,stopping,local_store)


def _broker_session(request,stopping,local_store):
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import closing
    from profiles import BRIDGE, profile, broker_authorized
    from linux_mt5.management.broker_profile_run import BrokerProfileRun, publication
    from linux_mt5.bridge.client import Bridge
    from linux_mt5.bridge.startup import managed_attachment
    ticket=request['ticket']
    action=request['action']
    with closing(Store(STATE/'broker')) as store:
        pin='profile-broker-run:'+ticket['run_id']
        if action=='ack':
            path=CONTROL_DIRECTORY/(ticket['context']['profile']+'.ack')
            require(not CONTROL_DIRECTORY.is_symlink() and CONTROL_DIRECTORY.stat().st_uid==CONTROL_OWNER
                    and CONTROL_DIRECTORY.stat().st_mode & 0o777==0o755 and not path.is_symlink()
                    and path.stat().st_uid==CONTROL_OWNER and path.stat().st_mode & 0o777==0o644
                    and path.read_text()==request['control'],'PROFILE_PUBLICATION_UNVERIFIED','Root receipt missing.')
            return publication(store,ticket,request['control'],local_store=local_store)
        if action=='read-result' or store.state(pin+':outbox') is not None:
            return publication(store,ticket,local_store=local_store)
        existing=store.state(pin) is not None
    require(existing or action in ('start','resume'),'PROFILE_EXECUTION_REVIEW','Missing broker pin.')
    from credential_run import environment, load
    environment()
    roles={}
    hosts={}
    for role,number in ticket['context']['accounts'].items():
        if number.startswith('local:'):
            continue
        host=profile(role)
        record=ticket['accounts'][number]
        require(record['role']==role and all(record[k]==host[k] for k in ('alias','login','server','terminal')),
                'PROFILE_BINDING_CHANGED','Host identity changed.')
        require(host.get('book_id')==number,'PROFILE_BINDING_CHANGED','Selected account changed.')
        roles[host['alias']]=role
        hosts[host['alias']]=host
        load(host)

    class ManagedBridge(Bridge):
        def __init__(self,*args,**kwargs):
            from copy import deepcopy
            super().__init__(*args,**kwargs)
            try:
                # The global bridge and read-only observers never change mode.
                self.config=deepcopy(self.config)
                for alias,host in hosts.items():
                    entry=self.config['accounts'][alias]
                    require(entry.get('dry_run') is True and all(entry.get(k)==host[k]
                            for k in ('login','server','terminal','password_env')),
                            'PROFILE_BINDING_CHANGED','Protected host binding required.')
                    require(existing or authorized(),'ENTRY_NOT_AUTHORIZED','No profile permission.')
                    entry['dry_run']=False
            except Exception:
                self.close()
                raise

        def request(self,account_id,operation,payload=None,**options):
            require(account_id in roles,'PROFILE_BINDING_CHANGED','Unpinned account.')
            if operation=='open':
                require(authorized(),'ENTRY_HALTED','Profile permission was withdrawn.')
            with managed_attachment(self,self.config['accounts'][account_id],0) as expected:
                require(options.pop('expected_process',expected)==expected,
                        'TERMINAL_ATTACHMENT_CHANGED','Terminal changed.')
                return super().request(account_id,operation,payload,expected_process=expected,**options)

    def exposure(alias):
        value=rpc(roles[alias],'exposure')
        require(value.get('master_permission_observed') is True
                and value.get('profile',{}).get('alias')==alias
                and type(value.get('identity',{}).get('trade_mode')) is int,
                'PROFILE_BINDING_CHANGED','Authenticated account observer required.')
        return value

    def authorized():
        return action in ('start','resume') and not stopping() and all(broker_authorized(h) for h in hosts.values())

    with closing(ManagedBridge(STATE,BRIDGE)) as bridge, ThreadPoolExecutor(max_workers=2) as pool:
        bridge.lane_factory=ManagedBridge
        for alias,role in roles.items():
            entry=bridge.config['accounts'][alias]
            require(entry['password_env']==profile(role)['password_env'],
                    'PROFILE_BINDING_CHANGED','Credential reference changed.')
        run=BrokerProfileRun(bridge,ticket,entry_authorized=authorized,local_store=local_store,observer_only=True,
                             feed=lambda:rpc(ticket['market_role'],'engine_market'),
                             exposures=lambda aliases:list(pool.map(exposure,aliases)))
        if action=='resolve':
            return run.resolve_failed()
        return run.session(action=action,cycles=request['cycles'],stopping=stopping)


def main():
    require(os.geteuid()!=0,'NON_ROOT_RUNTIME_REQUIRED','Do not execute the runtime as root.')
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    request=json.loads(sys.stdin.buffer.read(65537))
    require(isinstance(request,dict) and set(request)=={'ticket','action','cycles','control','supervisor_pid'},'PROFILE_REQUEST','Invalid runtime request.')
    ticket=request['ticket']
    stopping=False
    def stop(*_):
        nonlocal stopping
        stopping=True
    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)
    home=STATE/'profile-local'
    home.mkdir(mode=0o700,parents=True,exist_ok=True)
    require(not home.is_symlink(),'PROFILE_LEDGER_UNSAFE','Invalid profile ledger.')
    profile=ticket['context']['profile']
    require(profile in ('blue','yellow'),'INVALID_PROFILE','Invalid profile.')
    watch=SupervisorWatch(request['supervisor_pid']) if request['action'] in ('start','resume') else None
    def pause_requested():
        nonlocal stopping
        if watch is not None:
            stopping=stopping or watch.stopped() or not control_allows_entry(profile,request['control'])
        return stopping
    with os.fdopen(os.open(home/('runtime-'+profile+'.lock'),os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if ticket['backend'] in ('broker','mixed'):
            try:
                return broker_session(request,pause_requested)
            finally:
                if watch is not None:watch.close()
        store=Store(home)
        try:
            if request['action']=='finish' and store.state('profile-run:'+ticket['run_id']) is None:
                require(not any(set(ticket['accounts']) & {p.get('prop'),p.get('personal')}
                                for p in store.active_pairs()),'PROFILE_EXECUTION_REVIEW','Conflicting local pair.')
                require(all(not (store.state('local-account:'+a) or {}).get('open_request')
                            for a in ticket['accounts']),'PROFILE_EXECUTION_REVIEW','Unresolved local positions.')
                return dict(run_id=ticket['run_id'],context=ticket['context'],fingerprint=None,
                            status='not_started',count=0,balances={},exposure_empty=True,
                            settlement=None,trading_authorized=False)
            run=ProfileRun(store,ticket)
            if request['action']=='finish':
                return run.finish()
            if request['action']=='resolve':
                return run.resolve_failed()
            return run.run(lambda:rpc(ticket['market_role'],'engine_market'),
                           cycles=request['cycles'],stopping=pause_requested,close=request['action']=='close')
        finally:
            store.close()
            if watch is not None:watch.close()


if __name__=='__main__':
    try:
        print(json.dumps(main(),allow_nan=False),flush=True)
    except Exception as error:
        # Fixed codes only, no credential data, market inputs or tracebacks.
        code=getattr(error,'code','PROFILE_RUNTIME_REVIEW')
        import re
        print(json.dumps(dict(ok=False,error=code if isinstance(code,str) and re.fullmatch('[A-Z0-9_]{1,80}',code) else 'PROFILE_RUNTIME_REVIEW',
                              trading_authorized=False)),flush=True)
        sys.exit(2)
