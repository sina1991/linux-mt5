"""Owner-only execution fence and trusted runtime publication.

The fixed catalogue helper can read this journal, request pause or consume a
root-armed launch revision. No public request can publish a pass or
create a run specification. Root never imports trading
runtime code. Only the broker child receives encrypted systemd credentials.
"""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
import re
import subprocess
import uuid
from decimal import Decimal
from pathlib import Path

import account_book as book
import profile_plan
from profiles import AdminError, require, broker_authorized

LOCK_DIRECTORY=Path('/run/linux-mt5-account-admin')
CONTROL_DIRECTORY=Path('/run/linux-mt5-profile-control')
CONTROL_OWNER=0


def path():
    return book.BOOK/'profile-execution-v1.json'


def initial():
    return dict(schema_version=2,active={},history=[],balances={})


def load():
    p=path()
    if not p.exists() and not p.is_symlink():
        return initial()
    data=json.loads(book.private_read(p))
    # Read old journals without discarding held work. The next atomic write migrates.
    if isinstance(data,dict) and data.get('schema_version')==1 and set(data)==set(initial()):
        previous=data['active']
        data.update(schema_version=2,active={} if previous is None else
                    {previous['ticket']['context']['profile']:previous})
    require(isinstance(data,dict) and set(data)==set(initial()) and data['schema_version']==2
            and isinstance(data['history'],list) and len(data['history'])<=10000
            and isinstance(data['balances'],dict),'PROFILE_EXECUTION_REVIEW')
    require(isinstance(data['active'],dict) and set(data['active'])<=set(profile_plan.PROFILES),
            'PROFILE_EXECUTION_REVIEW')
    reserved=set()
    for profile,active in data['active'].items():
        require(isinstance(active,dict) and set(active)=={'ticket','state','result'}
                and active['state'] in ('held','finalizing')
                and isinstance(active['ticket'],dict)
                and isinstance(active['ticket'].get('run_id'),str)
                and re.fullmatch('[a-f0-9]{32}',active['ticket']['run_id'])
                and profile_plan.valid_context(active['ticket']['context']['profile'],active['ticket']['context']['phase']),
                'PROFILE_EXECUTION_REVIEW')
        require(active['ticket']['context']['profile']==profile,'PROFILE_EXECUTION_REVIEW')
        accounts=set(active['ticket']['context']['accounts'].values())
        require(len(accounts)==2 and not reserved & accounts,'PROFILE_EXECUTION_REVIEW')
        reserved.update(accounts)
    return data


def persist(admin,data):
    # Preserve the a4 on-disk contract when idle/one run; an older rollback
    # never has to interpret the concurrent format (maintenance blocks it).
    serial=data if len(data['active'])>1 else dict(data,schema_version=1,
                        active=next(iter(data['active'].values()),None))
    admin.atomic(path(),(json.dumps(serial,sort_keys=True,allow_nan=False)+'\n').encode(),0o600,0)


def protected(profile):
    return profile in load()['active']


def control_path(profile):
    require(profile in profile_plan.PROFILES,'INVALID_PROFILE')
    return CONTROL_DIRECTORY/(profile+'.json')


def read_control(profile,run_id):
    p=control_path(profile)
    if not p.exists() and not p.is_symlink():
        return None
    require(not CONTROL_DIRECTORY.is_symlink() and CONTROL_DIRECTORY.stat().st_uid==CONTROL_OWNER
            and CONTROL_DIRECTORY.stat().st_mode & 0o777==0o755,'PROFILE_CONTROL_UNSAFE')
    require(not p.is_symlink() and p.stat().st_uid==CONTROL_OWNER and p.stat().st_mode & 0o777==0o644,
            'PROFILE_CONTROL_UNSAFE')
    value=json.loads(p.read_text())
    require(isinstance(value,dict) and set(value) in ({'run_id','token','intent'},{'run_id','token','intent','launch'})
            and value.get('launch') in (None,'queued','claimed')
            and re.fullmatch('[a-f0-9]{32}',value['token'])
            and value['intent'] in ('run','pause'),'PROFILE_CONTROL_UNSAFE')
    return value if value['run_id']==run_id else None


def ensure_control_directory():
    CONTROL_DIRECTORY.mkdir(mode=0o755,exist_ok=True)
    # The administrative process uses umask 077; explicitly set read-only
    # access for the unprivileged runtime on a newly created directory.
    require(not CONTROL_DIRECTORY.is_symlink() and CONTROL_DIRECTORY.stat().st_uid==CONTROL_OWNER
            and CONTROL_DIRECTORY.stat().st_mode & 0o777 in (0o700,0o755),'PROFILE_CONTROL_UNSAFE')
    CONTROL_DIRECTORY.chmod(0o755)


def open_control(admin,ticket,background=False):
    profile=ticket['context']['profile']
    ensure_control_directory()
    value=dict(run_id=ticket['run_id'],token=uuid.uuid4().hex,intent='run')
    if background:value['launch']='queued'
    admin.atomic(control_path(profile),(json.dumps(value)+'\n').encode(),0o644,0)
    return value


def marker_revision(marker):
    return hashlib.sha256(marker['token'].encode()).hexdigest()


def request_pause(admin,data,profile=None,expected_run=None,expected_token=None):
    profile=select_run(data,profile)
    active=data['active'][profile]
    require(active['state']=='held','PROFILE_FINISH_REQUIRED')
    require(expected_run is None or expected_run==active['ticket']['run_id'],'PROFILE_SESSION_CHANGED_REFRESH')
    marker=read_control(profile,active['ticket']['run_id'])
    require(marker is not None,'PROFILE_SESSION_NOT_RUNNING')
    require(expected_token is None or expected_token==marker_revision(marker),'PROFILE_SESSION_CHANGED_REFRESH')
    if marker['intent']!='pause':
        marker['intent']='pause'
        admin.atomic(control_path(profile),(json.dumps(marker)+'\n').encode(),0o644,0)
    return dict(profile=profile,run_id=marker['run_id'],pause_requested=True,
                exposure_verified=False,trading_authorized=False)


def close_control(profile,marker):
    if marker is not None:
        current=read_control(profile,marker['run_id'])
        if current and current['token']==marker['token']:
            control_path(profile).unlink()


def public():
    data=load()
    runs={profile:dict(run_id=active['ticket']['run_id'],context=active['ticket']['context'],
        state=active['state'],backend=active['ticket']['backend'],
        reason=(active['result'] or {}).get('error') or (active['result'] or {}).get('reason'))
        for profile,active in data['active'].items()}
    for profile,run in runs.items():
        marker=read_control(profile,run['run_id'])
        run['session_intent']=marker['intent'] if marker else None
        run['session_revision']=marker_revision(marker) if marker else None
        run['background_unit']=service_unit(profile)
        run['background_launch']=marker.get('launch') if marker else None
        active=data['active'][profile]
        run['web_launch_revision']=web_revision(active) if marker is None else None
        spec = active['ticket'].get('spec', {})
        times = spec.get('news_utc')
        until = spec.get('news_valid_until')
        if (isinstance(times, list) and type(until) in (float, int)
                and all(type(stamp) in (float, int) for stamp in times)):
            run['calendar'] = dict(news_utc=times, news_valid_until=until)
        if spec.get('strategy') in ('immediate', 'spike'):
            run['strategy'] = spec['strategy']
    return dict(active=next(iter(runs.values())) if len(runs)==1 else None,
        runs=runs, completed_runs=len(data['history']), balances=data['balances'],
        broker_execution_authorized=False)


def select_run(data,profile=None):
    if profile is None:
        require(len(data['active'])==1,'PROFILE_SELECTION_REQUIRED' if data['active'] else 'PROFILE_NO_EXECUTION')
        profile=next(iter(data['active']))
    require(profile in data['active'],'PROFILE_NO_EXECUTION')
    return profile


def readiness(catalogue,plans,records,roles,admin):
    """Read-only mapping of independent slots to existing host identities.

    This is planning/credential presence only, never broker connectivity or
    permission evidence. No account switch, secret decryption or runtime call.
    """
    running=load()['active']
    result={}
    for profile,p in plans['profiles'].items():
        chain=plans['chains'].get(p['chain_id'])
        bindings={}
        blockers=[]
        if profile in running:
            blockers.append('PROFILE_EXECUTION_HELD')
        if not chain or chain['status']!='prepared':
            blockers.append('PROFILE_CHAIN_REQUIRED')
        for side in ('prop','personal'):
            slot=catalogue['slots'].get(f"{profile}:{p['active_phase']}:{side}")
            if not slot or not slot['locked']:
                blockers.append('LOCK_BOTH_ACCOUNT_SLOTS')
                continue
            number=slot['number']
            entry=records.get(number)
            require(entry is not None,'CATALOGUE_REVIEW_REQUIRED')
            local=number.startswith('local:')
            connection=dict(number=number,kind='internal' if local else 'broker',
                            host_role=None if local else roles.get(number),
                            credential_present=None,identity_bound=None)
            if local:
                value=catalogue['internal'][number.split(':',1)[1]]
                if value['currency']!='USD':
                    blockers.append('PROFILE_LOCAL_ACCOUNT_REQUIRED')
            else:
                role=connection['host_role']
                connection['profile_dry_run']=True
                if role!=side:
                    blockers.append('BROKER_HOST_BINDING_REQUIRED')
                connection.update(host_credential_bound=False,host_terminal=None)
                if role is None:
                    blockers.append('BROKER_HOST_BINDING_REQUIRED')
                else:
                    try:
                        host=admin.profile(role)
                        admin.permitted(host)
                        connection['profile_dry_run']=not broker_authorized(host)
                        credential=book.BASE/'credentials'/f'{role}.cred'
                        connection['host_credential_bound']=(
                            host.get('enabled') is True and host.get('dry_run') is True
                            and host.get('credential_binding')==book.metadata(entry)
                            and {'login':host.get('login'),'server':host.get('server')}==book.metadata(entry)
                            and not credential.is_symlink() and credential.is_file()
                            and credential.stat().st_size>0 and credential.stat().st_uid==0
                            and credential.stat().st_mode & 0o777==0o600)
                        if connection['host_credential_bound']:
                            connection['host_terminal']=host['terminal']
                    except (OSError,ValueError,AdminError,KeyError):
                        pass
                    if not connection['host_credential_bound']:
                        blockers.append('BROKER_HOST_CREDENTIAL_REVIEW_REQUIRED')
                if connection['profile_dry_run']:
                    blockers.append('BROKER_EXECUTION_NOT_AUTHORIZED')
                cipher,binding=book.cipher_path(number),book.binding_path(number)
                try:
                    connection['credential_present']=not cipher.is_symlink() and cipher.is_file() and cipher.stat().st_size>0
                    connection['identity_bound']=json.loads(book.private_read(binding))==book.metadata(entry)
                except (OSError,ValueError,AdminError):
                    connection.update(credential_present=False,identity_bound=False)
                if not connection['credential_present'] or not connection['identity_bound']:
                    blockers.append('BROKER_CREDENTIAL_REVIEW_REQUIRED')
            bindings[side]=connection
        kinds={v['kind'] for v in bindings.values()}
        route=('mixed' if len(kinds)>1 else next(iter(kinds))) if len(bindings)==2 else None
        result[profile]=dict(phase=p['active_phase'],route=route,bindings=bindings,
                            blockers=list(dict.fromkeys(blockers)),
                            configuration_ready=not blockers,broker_execution_authorized=False)
    return result


def broker_accounts(admin,binding,*,entry=True):
    """Resolve both locked slots through the authoritative host selection."""
    if entry:
        require(all(broker_authorized(admin.profile(role)) for role,n in binding.items()
                    if not n.startswith('local:')),'BROKER_EXECUTION_NOT_AUTHORIZED')
    items=book.records()
    roles=book.active_roles(items,admin)
    accounts={}
    for side,number in binding.items():
        if number.startswith('local:'):
            continue
        require(side in ('prop','personal') and roles.get(number)==side,'BROKER_HOST_BINDING_REQUIRED')
        host=admin.profile(side)
        admin.permitted(host)
        identity=book.metadata(items[number])
        credential=book.BASE/'credentials'/f'{side}.cred'
        require(host['enabled'] is True and host['dry_run'] is True
                and host.get('credential_binding')==identity
                and not credential.is_symlink() and credential.is_file()
                and credential.stat().st_uid==0 and credential.stat().st_mode & 0o777==0o600
                and credential.stat().st_size>0,'BROKER_HOST_CREDENTIAL_REVIEW_REQUIRED')
        accounts[number]=dict(identity,alias=host['alias'],terminal=host['terminal'],role=side)
    require(len(accounts)==sum(not n.startswith('local:') for n in binding.values())>0,'BROKER_HOST_BINDING_REQUIRED')
    return accounts


def prepare(admin,catalogue,profile,source,request,*,web_control=False):
    """Pin owner-supplied existing Chain config and exact current slot identities."""
    fields={'config','strategy','armed_at','daily_pairs','news_utc','news_valid_until','risk_percent'}
    require(isinstance(request,dict) and fields<=set(request)<=fields|{'personal_brackets'},'PROFILE_ENGINE_INPUT')
    data=load()
    require(profile not in data['active'],'PROFILE_EXECUTION_HELD')
    require(len(data['history'])<10000,'PROFILE_EXECUTION_HISTORY_LIMIT')
    plans=profile_plan.load(catalogue['slots'])
    p=plans['profiles'][profile]
    cid=p['chain_id']
    require(cid is not None and plans['chains'][cid]['status']=='prepared','PROFILE_CHAIN_REQUIRED')
    c=plans['chains'][cid]
    # Never recalculate an unfinished phase target using its new balance.
    # An explicitly ended/failed executed run remains in the chain history;
    # the owner may continue another phase or prepare a *new* chain.
    require(not any(h['context']['chain_id']==cid and h['context']['phase']==c['phase']
                    and (h['count']>0 or h['status'] in ('ended','failed','exhausted','passed'))
                    for h in data['history']), 'PROFILE_PHASE_ALREADY_EXECUTED')
    reserved={number for active in data['active'].values()
              for number in active['ticket']['context']['accounts'].values()}
    require(not reserved.intersection(c['binding'].values()),'ACCOUNT_RESERVED')
    external=sum(not n.startswith('local:') for n in c['binding'].values())
    backend=('local','mixed','broker')[external]
    accounts=broker_accounts(admin,c['binding']) if external else {}
    for number in c['binding'].values():
        if number in accounts:
            continue
        login=number.split(':',1)[1]
        entry=catalogue['internal'].get(login)
        require(entry and not entry['retired'] and entry['record'] and entry['currency']=='USD',
                'PROFILE_LOCAL_ACCOUNT_REQUIRED')
        accounts[number]=dict(login=login,currency=entry['currency'],opening_balance=entry['opening_balance'])
    require(isinstance(request['risk_percent'],str) and re.fullmatch(r'[0-9]{1,3}(\.[0-9]{1,6})?',request['risk_percent'])
            and 0<Decimal(request['risk_percent'])<=100,'RISK_POLICY')
    market=admin.profile(source)
    admin.permitted(market)
    require(market['enabled'],'ACCOUNT_DISABLED')
    run_id=uuid.uuid4().hex
    require(isinstance(request['config'],dict) and 'run_id' not in request['config'],'PROFILE_RUN_ID_RESERVED')
    spec={k:v for k,v in request.items() if k!='risk_percent'}
    spec.update(phase=c['phase'],prop=c['binding']['prop'],personal=c['binding']['personal'],
                exit_policy='independent',config=dict(request['config'],run_id=run_id))
    context=dict(chain_id=cid,profile=profile,phase=c['phase'],accounts=c['binding'])
    ticket=dict(run_id=run_id,context=context,accounts=accounts,backend=backend,mode='full_automatic',
                spec=spec,market_role=source,market_identity={k:market[k] for k in ('login','server','terminal')},
                risk_percent=request['risk_percent'])
    if web_control:ticket['web_control']=True
    data['active'][profile]=dict(ticket=ticket,state='held',result=
                                 dict(reason='OWNER_WEB_ARMED',web_revision=uuid.uuid4().hex) if web_control else None)
    persist(admin,data)
    return data


def finish(admin,catalogue,data,profile=None):
    """Commit a previously persisted, trusted result, idempotently after a crash."""
    profile=select_run(data,profile)
    active=data['active'][profile]
    require(active and active['state']=='finalizing','PROFILE_EXECUTION_REVIEW')
    ticket=active['ticket'];result=active['result']
    require(result['run_id']==ticket['run_id'] and result['context']==ticket['context']
            and result['exposure_empty'] is True,'PROFILE_EXECUTION_REVIEW')
    if ticket['backend'] in ('broker','mixed'):
        require(launch(admin,ticket,'read-result',0)==result,'PROFILE_PUBLICATION_UNVERIFIED')
    if result['settlement'] is not None:
        # Only the fixed child can produce this canonical proof. Root never
        # accepts it as stdin/CLI/HTTP data supplied by a caller.
        proof=result['settlement']
        require(all(proof.get(k)==v for k,v in ticket['context'].items()),'PROFILE_RUNTIME_RESPONSE')
        profile_plan.advance_verified(admin,catalogue['slots'],proof,lambda _:proof)
    if ticket['backend'] in ('broker','mixed'):
        digest=hashlib.sha256(json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        ensure_control_directory()
        path=CONTROL_DIRECTORY/(profile+'.ack')
        admin.atomic(path,digest.encode(),0o644,0)
        try:
            reply=launch(admin,ticket,'ack',0,digest)
        finally:
            path.unlink(missing_ok=True)
        require(reply.get('ok') is True and reply.get('ack')==digest,'PROFILE_PUBLICATION_UNVERIFIED')
    data['balances'].update({a:v for a,v in result['balances'].items() if a.startswith('local:')})
    data['history'].append(dict(ticket=ticket,run_id=ticket['run_id'],context=ticket['context'],
                                status=result['status'],count=result['count'],
                                fingerprint=result['fingerprint'],settlement=result['settlement']))
    del data['active'][profile]
    persist(admin,data)
    return dict(result,execution_fence_released=True)


def record_result(admin,catalogue,data,result,action,profile=None):
    profile=select_run(data,profile)
    active=data['active'][profile];ticket=active['ticket']
    require(isinstance(result,dict) and result.get('run_id')==ticket['run_id']
            and result.get('trading_authorized') is False,'PROFILE_RUNTIME_RESPONSE')
    if result.get('exposure_empty') is not True:
        active['result']=dict(reason='PENDING_PAIR')
        persist(admin,data)
        return dict(active=True,run_id=ticket['run_id'],status='review',trading_authorized=False)
    require(result.get('context')==ticket['context'] and result.get('status') in
            ('active','day_limit','passed','failed','ended','exhausted','not_started')
            and type(result.get('count')) is int and result['count']>=0
            and isinstance(result.get('balances'),dict)
            and (set(result['balances'])==set(ticket['accounts']) or result['status']=='not_started' and not result['balances'])
            and all(isinstance(v,str) and re.fullmatch(r'-?[0-9]+\.[0-9]{2}',v) for v in result['balances'].values())
            and (result.get('settlement') is not None)==(result['status']=='passed')
            and (result.get('fingerprint') is None if result['status']=='not_started' else
                 isinstance(result.get('fingerprint'),str) and re.fullmatch('[a-f0-9]{64}',result['fingerprint'])),
            'PROFILE_RUNTIME_RESPONSE')
    if result['status'] in ('passed','failed','ended','exhausted') or action=='finish':
        active.update(state='finalizing',result=result)
        persist(admin,data)
        return finish(admin,catalogue,data,profile)
    active['result']=dict(reason='OWNER_RESUME_REQUIRED')
    if ticket.get('web_control') is True:active['result']['web_revision']=uuid.uuid4().hex
    persist(admin,data)
    return dict(result,execution_fence_released=False)


@contextmanager
def supervisor_lock(profile):
    # The same directory is initialized by manager.config_lock.
    directory=LOCK_DIRECTORY
    require(profile in profile_plan.PROFILES,'INVALID_PROFILE')
    # Maintenance takes the existing global lock exclusively. Each profile
    # takes it shared and its own nonblocking exclusive supervisor lock.
    with os.fdopen(os.open(directory/'profile-supervisor.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'a') as gate:
        require(os.fstat(gate.fileno()).st_uid==0,'UNSAFE_ADMIN_LOCK')
        try:fcntl.flock(gate,fcntl.LOCK_SH|fcntl.LOCK_NB)
        except BlockingIOError:require(False,'PROFILE_SUPERVISOR_BUSY')
        with os.fdopen(os.open(directory/('profile-supervisor-'+profile+'.lock'),os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'a') as lock:
            require(os.fstat(lock.fileno()).st_uid==0,'UNSAFE_ADMIN_LOCK')
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:require(False,'PROFILE_SUPERVISOR_BUSY')
            yield


def launch(admin,ticket,action,cycles,control=None):
    command=['/usr/sbin/runuser','-u','linux-mt5','--','/usr/bin/python3','-I',
             str(admin.LIB/'profile_runtime.py')]
    if ticket['backend'] in ('broker','mixed') and action not in ('ack','read-result'):
        external={n:v for n,v in ticket['accounts'].items() if not n.startswith('local:')}
        require(broker_accounts(admin,ticket['context']['accounts'],entry=action in ('start','resume'))==external,
                'PROFILE_BINDING_CHANGED')
        command=['/usr/bin/systemd-run','--quiet','--wait','--pipe','--collect','--service-type=exec',
                 '--property=User=linux-mt5','--property=Group=linux-mt5','--property=UMask=0077',
                 '--property=LimitCORE=0','--property=NoNewPrivileges=yes',
                 '--property=WorkingDirectory='+str(admin.HOME)]
        for role in ('prop','personal'):
            if ticket['context']['accounts'][role] not in external:
                continue
            command.append('--property=LoadCredentialEncrypted=mt5-'+role+'-password:'+
                           str(book.BASE/'credentials'/f'{role}.cred'))
        command.extend(['/usr/bin/python3','-I',str(admin.LIB/'profile_runtime.py')])
    payload=json.dumps(dict(ticket=ticket,action=action,cycles=cycles,control=control,supervisor_pid=os.getpid()),allow_nan=False)
    return admin.decoded(subprocess.run(command,input=payload,capture_output=True,text=True,env=admin.SAFE_ENV))


def service_unit(profile):
    require(profile in profile_plan.PROFILES,'INVALID_PROFILE')
    return 'linux-mt5-profile-run-'+profile+'.service'


def submit_background(admin,profile,marker,cycles):
    """Fixed transient unit, no boot enablement or automatic restart."""
    unit=service_unit(profile)
    command=['/usr/bin/systemd-run','--quiet','--collect','--unit='+unit,
             '--service-type=exec','--property=Restart=no','--property=UMask=0077',
             '--property=LimitCORE=0','--property=NoNewPrivileges=yes',
             '--property=StandardOutput=null','--property=StandardError=null',
             '/usr/local/sbin/mt5-account','--machine','engine','service-run',
             '--profile',profile,'--run-id',marker['run_id'],'--token',marker['token'],
             '--cycles',str(cycles)]
    result=subprocess.run(command,capture_output=True,text=True,env=admin.SAFE_ENV,timeout=20)
    require(result.returncode==0,'PROFILE_BACKGROUND_SUBMIT_FAILED')
    return dict(profile=profile,run_id=marker['run_id'],unit=unit,launch_requested=True,
                exposure_verified=False,trading_authorized=False)


def service_marker(admin,profile,ticket,args):
    marker=read_control(profile,ticket['run_id'])
    require(marker is not None and args.run_id==ticket['run_id']
            and args.token==marker['token'] and marker.get('launch')=='queued','PROFILE_SESSION_CHANGED_REFRESH')
    # Claim once before starting the runtime. An interrupted or restarted
    # systemd unit cannot silently resume the same queued authorization.
    marker['launch']='claimed'
    admin.atomic(control_path(profile),(json.dumps(marker)+'\n').encode(),0o644,0)
    return marker


def deployment_idle(workspace=Path('/var/lib/linux-mt5-deployment')):
    require(not workspace.is_symlink(),'DEPLOYMENT_REVIEW_REQUIRED')
    journals=[workspace/'journal.json',*workspace.glob('runs/*/journal.json')]
    expected=['staged','quiesced','backed_up','cli_installed','adapter_installed',
              'units_installed','migrated','verified','complete']
    records={}
    retired=[]
    for path in journals:
        require(not path.is_symlink() and not path.parent.is_symlink(),'DEPLOYMENT_REVIEW_REQUIRED')
        if path.exists():
            journal=json.loads(path.read_text())
            require(journal.get('schema')==1 and journal.get('inflight') is None,
                    'DEPLOYMENT_REVIEW_REQUIRED')
            if 'abandoned_staged' in journal:
                successor = journal['abandoned_staged']
                require(path.parent.parent == workspace/'runs' and journal.get('steps')==['staged']
                        and not journal.get('rolled_back') and journal.get('source_sha')==path.parent.name
                        and isinstance(successor,str) and re.fullmatch(r'[a-f0-9]{40}',successor)
                        and successor!=path.parent.name,'DEPLOYMENT_REVIEW_REQUIRED')
                retired.append(successor)
            else:
                require(journal.get('steps')==expected,'DEPLOYMENT_REVIEW_REQUIRED')
                if path.parent.parent == workspace/'runs':
                    require(journal.get('source_sha')==path.parent.name,'DEPLOYMENT_REVIEW_REQUIRED')
                    records[path.parent.name]=journal
    # Retiring staging is not execution permission. The reviewed successor
    # must independently have completed and must not have been rolled back.
    for successor in retired:
        require(successor in records and not records[successor].get('rolled_back'),'DEPLOYMENT_REVIEW_REQUIRED')


def ticket_granted(ticket):
    from profiles import profile
    try:
        for role,number in ticket['context']['accounts'].items():
            if not number.startswith('local:'):
                host=profile(role)
                if host.get('book_id')!=number or not broker_authorized(host):
                    return False
        return True
    except (AdminError,OSError,KeyError,ValueError):
        return False


def web_revision(active):
    result=active.get('result') or {}
    ticket=active['ticket']
    if (active['state']=='held' and (ticket.get('backend')=='local' or
            ticket.get('backend') in ('broker','mixed') and ticket_granted(ticket)) and ticket.get('web_control') is True
            and result.get('reason') in ('OWNER_WEB_ARMED','OWNER_RESUME_REQUIRED')):
        return result.get('web_revision')
    return None


def web_launch(request,admin):
    """Only start an explicitly root-armed ticket, once per revision.

    Invoked by the fixed catalogue dispatcher outside its config lock; no
    user-provided spec, credentials, cycle count or executable is accepted.
    """
    from catalogue_v2 import load as catalogue_load, schema, revision
    schema(request,('revision','profile','run_id','launch_revision'))
    profile=request['profile']
    require(profile in profile_plan.PROFILES and isinstance(request['run_id'],str)
            and isinstance(request['launch_revision'],str),'INVALID_CATALOGUE_REQUEST')
    with admin.config_lock():
        revision(request,catalogue_load())
    with supervisor_lock(profile):
        with admin.config_lock():
            deployment_idle()
            revision(request,catalogue_load())
            data=load()
            select_run(data,profile)
            active=data['active'][profile];ticket=active['ticket']
            require(ticket['run_id']==request['run_id'] and web_revision(active)==request['launch_revision'],
                    'PROFILE_WEB_LAUNCH_NOT_ARMED')
            require(read_control(profile,ticket['run_id']) is None,'PROFILE_SESSION_CHANGED_REFRESH')
            # Consume durably before any external submission. Ambiguous
            # launch or crash cannot auto-rearm (even on a later boot).
            active['result']=dict(reason='WEB_LAUNCH_REQUESTED')
            persist(admin,data)
            marker=open_control(admin,ticket,background=True)
    try:
        return submit_background(admin,profile,marker,0)
    except Exception:
        with admin.config_lock():
            close_control(profile,marker)
        raise


def run(args,admin):
    """Root-only launch/arming operations; explicit web grant is separate."""
    from catalogue_v2 import load as catalogue_load
    requested=args.engine_action
    if requested=='status':
        with admin.config_lock():
            return public()
    if requested=='stop':
        with admin.config_lock():
            data=load()
            profile=select_run(data,args.profile)
            active=data['active'][profile]
            ticket=active['ticket']
            if active['state']=='held' and ticket['backend'] in ('broker','mixed'):
                active['result']=dict(reason='OWNER_STOP_REQUESTED')
                persist(admin,data)
                marker=read_control(profile,ticket['run_id'])
                if marker and marker['intent']=='run':
                    request_pause(admin,data,profile)
                    return dict(profile=profile,stop_requested=True,exposure_verified=False,
                                trading_authorized=False)
    if requested=='pause':
        with admin.config_lock():
            return request_pause(admin,load(),args.profile)
    background=requested in ('background-start','background-resume')
    start=requested in ('start','background-start','arm-web')
    require(requested!='arm-web' or args.cycles==0,'PROFILE_INTERVAL')
    with admin.config_lock():
        profile=args.profile if start else select_run(load(),args.profile)
    with supervisor_lock(profile):
        with admin.config_lock():
            catalogue=catalogue_load()
            action='start' if start else 'resume' if requested in ('background-resume','service-run') else requested
            data=load()
            if start:
                deployment_idle()
                import sys
                body=sys.stdin.buffer.read(16385)
                require(len(body)<=16384,'PROFILE_ENGINE_INPUT')
                data=prepare(admin,catalogue,profile,args.market_role,json.loads(body),web_control=requested=='arm-web')
                if requested=='arm-web':
                    return public()
            else:
                select_run(data,profile)
                if data['active'][profile]['state']=='finalizing':
                    require(action in ('finish','recover','stop'),'PROFILE_FINISH_REQUIRED')
                    return finish(admin,catalogue,data,profile)
                if background or requested=='service-run':
                    deployment_idle()
            ticket=data['active'][profile]['ticket']
            if (data['active'][profile]['result'] or {}).get('reason')=='OWNER_STOP_REQUESTED':
                require(action in ('stop','recover','finish','resolve'),'PROFILE_STOP_REQUIRED')
                if action!='resolve':action='stop'
            if ticket['backend']=='local' and action in ('stop','recover'):
                action='finish'
                require(requested!='recover','BROKER_PROFILE_REQUIRED')
            if web_revision(data['active'][profile]) is not None:
                data['active'][profile]['result']=dict(reason='OWNER_LAUNCH_REQUESTED')
                persist(admin,data)
            marker=(service_marker(admin,profile,ticket,args) if requested=='service-run' else
                    open_control(admin,ticket,background=background) if action in ('start','resume') else None)
        if not background:
            # Long session holds only the supervisor lock. Errors deliberately
            # retain the durable execution fence.
            try:
                result=launch(admin,ticket,action,args.cycles,marker)
            except Exception as error:
                with admin.config_lock():
                    close_control(profile,marker)
                    data=load()
                    active=data['active'][profile]
                    if (active['result'] or {}).get('reason')!='OWNER_STOP_REQUESTED':
                        active['result']=dict(error=admin.safe_error(error))
                    persist(admin,data)
                raise
            with admin.config_lock():
                close_control(profile,marker)
                data=load()
                active=data['active'][profile]
                if (active['result'] or {}).get('reason')=='OWNER_STOP_REQUESTED':
                    if result.get('exposure_empty') is not True:
                        return dict(status='review',active=True,trading_authorized=False)
                    if result.get('status') in ('active','day_limit'):
                        result=launch(admin,ticket,'stop',0)
                return record_result(admin,catalogue_load(),data,result,action,profile)
    # Release the supervisor lock before systemd starts its fixed child.
    # A queued child must match the exact ticket and token, even after races.
    try:
        return submit_background(admin,profile,marker,args.cycles)
    except Exception:
        with admin.config_lock():
            # A timeout may mean the unit actually started. Removing only
            # this token blocks entries without killing a pending pair.
            close_control(profile,marker)
        raise


def dry_run(admin,role,mode):
    """Root-only switch for the selected registered account in profile sessions."""
    from profiles import grant_digest
    from rpc_client import call
    import time
    require(role in ('prop','personal') and mode in ('show','on','off'),'INVALID_ACCOUNT_MODE')
    host=admin.profile(role)
    path=CONTROL_DIRECTORY/(role+'.grant')
    if mode=='on':
        ensure_control_directory()
        path.unlink(missing_ok=True)
    if mode=='off':
        admin.permitted(host)
        items=book.records()
        number=host.get('book_id')
        require(number in items and book.active_roles(items,admin).get(number)==role
                and book.metadata(items[number])==host.get('credential_binding')
                and host['enabled'] and host['dry_run'] is True,'BROKER_HOST_BINDING_REQUIRED')
        for active in load()['active'].values():
            if number in active['ticket']['accounts']:
                require(read_control(active['ticket']['context']['profile'],active['ticket']['run_id']) is None,
                        'PROFILE_SESSION_RUNNING')
        response=call(role,'exposure')
        observed=response.get('identity',{})
        stamp=response.get('observed_unix')
        require(response.get('ok') is True and response.get('source')=='persistent_worker_live'
                and response.get('stale') is False and response.get('terminal_ownership_verified') is True
                and response.get('master_permission_observed') is True
                and type(stamp) in (float,int) and 0<=time.time()-stamp<=5
                and all(observed.get(k)==host[k] for k in ('login','server','terminal'))
                and all(observed.get(k) is True for k in ('connected','verified','dry_run','hedging_mode'))
                and observed.get('currency')=='USD' and type(observed.get('trade_mode')) is int
                and observed['trade_mode'] in (0,1,2),'BROKER_EXPOSURE_UNVERIFIED')
        require(all(type(response['exposure'].get(k)) is int and response['exposure'][k]==0
                    for k in ('positions','orders')),'ACCOUNT_BUSY')
        ensure_control_directory()
        admin.atomic(path,grant_digest(host).encode(),0o644,0)
        require(broker_authorized(host),'BROKER_EXECUTION_NOT_AUTHORIZED')
    granted=broker_authorized(host)
    return dict(role=role,number=host.get('book_id'),dry_run=not granted,scope='profile_session',
                observer_dry_run=True,entry_permission=granted,trading_authorized=False)
