"""Owner-only execution fence and trusted runtime publication.

The fixed catalogue helper can only read this journal. No public request can
publish a pass or launch an execution session. Root never imports trading
runtime code; the fixed child runs as linux-mt5 with no credentials.
"""
from contextlib import contextmanager
import fcntl
import json
import os
import re
import subprocess
import uuid
from decimal import Decimal
from pathlib import Path

import account_book as book
import profile_plan
from profiles import require


def path():
    return book.BOOK/'profile-execution-v1.json'


def initial():
    return dict(schema_version=1,active=None,history=[],balances={})


def load():
    p=path()
    if not p.exists() and not p.is_symlink():
        return initial()
    data=json.loads(book.private_read(p))
    require(isinstance(data,dict) and set(data)==set(initial()) and data['schema_version']==1
            and isinstance(data['history'],list) and len(data['history'])<=10000
            and isinstance(data['balances'],dict),'PROFILE_EXECUTION_REVIEW')
    active=data['active']
    if active is not None:
        require(isinstance(active,dict) and set(active)=={'ticket','state','result'}
                and active['state'] in ('held','finalizing')
                and isinstance(active['ticket'],dict)
                and isinstance(active['ticket'].get('run_id'),str)
                and re.fullmatch('[a-f0-9]{32}',active['ticket']['run_id'])
                and profile_plan.valid_context(active['ticket']['context']['profile'],active['ticket']['context']['phase']),
                'PROFILE_EXECUTION_REVIEW')
    return data


def persist(admin,data):
    admin.atomic(path(),(json.dumps(data,sort_keys=True,allow_nan=False)+'\n').encode(),0o600,0)


def protected(profile):
    active=load()['active']
    return bool(active and active['ticket']['context']['profile']==profile)


def public():
    data=load()
    active=data['active']
    return dict(active=None if active is None else dict(
        run_id=active['ticket']['run_id'],context=active['ticket']['context'],
        state=active['state'],backend=active['ticket']['backend'],
        reason=(active['result'] or {}).get('error') or (active['result'] or {}).get('reason')),
        completed_runs=len(data['history']), balances=data['balances'],
        broker_execution_authorized=False)


def prepare(admin,catalogue,profile,source,request):
    """Pin owner-supplied existing Chain config and exact current slot identities."""
    fields={'config','strategy','armed_at','daily_pairs','news_utc','news_valid_until','risk_percent'}
    require(isinstance(request,dict) and fields<=set(request)<=fields|{'personal_brackets'},'PROFILE_ENGINE_INPUT')
    data=load()
    require(data['active'] is None,'PROFILE_EXECUTION_HELD')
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
    accounts={}
    for number in c['binding'].values():
        # All external and mixed routes stay closed under the currently
        # installed RC9.1 order_execution_authorized=False contract.
        require(number.startswith('local:'),'BROKER_EXECUTION_NOT_AUTHORIZED')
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
    ticket=dict(run_id=run_id,context=context,accounts=accounts,backend='local',mode='full_automatic',
                spec=spec,market_role=source,market_identity={k:market[k] for k in ('login','server','terminal')},
                risk_percent=request['risk_percent'])
    data['active']=dict(ticket=ticket,state='held',result=None)
    persist(admin,data)
    return data


def finish(admin,catalogue,data):
    """Commit a previously persisted, trusted result, idempotently after a crash."""
    active=data['active']
    require(active and active['state']=='finalizing','PROFILE_EXECUTION_REVIEW')
    ticket=active['ticket'];result=active['result']
    require(result['run_id']==ticket['run_id'] and result['context']==ticket['context']
            and result['exposure_empty'] is True,'PROFILE_EXECUTION_REVIEW')
    if result['settlement'] is not None:
        # Only the fixed child can produce this canonical proof. Root never
        # accepts it as stdin/CLI/HTTP data supplied by a caller.
        proof=result['settlement']
        require(all(proof.get(k)==v for k,v in ticket['context'].items()),'PROFILE_RUNTIME_RESPONSE')
        profile_plan.advance_verified(admin,catalogue['slots'],proof,lambda _:proof)
    data['balances'].update(result['balances'])
    data['history'].append(dict(ticket=ticket,run_id=ticket['run_id'],context=ticket['context'],
                                status=result['status'],count=result['count'],
                                fingerprint=result['fingerprint'],settlement=result['settlement']))
    data['active']=None
    persist(admin,data)
    return dict(result,execution_fence_released=True)


def record_result(admin,catalogue,data,result,action):
    active=data['active'];ticket=active['ticket']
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
        return finish(admin,catalogue,data)
    active['result']=dict(reason='OWNER_RESUME_REQUIRED')
    persist(admin,data)
    return dict(result,execution_fence_released=False)


@contextmanager
def supervisor_lock():
    # The same directory is initialized by manager.config_lock.
    directory=Path('/run/linux-mt5-account-admin')
    fd=os.open(directory/'profile-supervisor.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'a') as lock:
        require(os.fstat(lock.fileno()).st_uid==0,'UNSAFE_ADMIN_LOCK')
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:require(False,'PROFILE_SUPERVISOR_BUSY')
        yield


def launch(admin,ticket,action,cycles):
    command=['/usr/sbin/runuser','-u','linux-mt5','--','/usr/bin/python3','-I',
             str(admin.LIB/'profile_runtime.py')]
    payload=json.dumps(dict(ticket=ticket,action=action,cycles=cycles),allow_nan=False)
    return admin.decoded(subprocess.run(command,input=payload,capture_output=True,text=True,env=admin.SAFE_ENV))


def deployment_idle():
    workspace=Path('/var/lib/linux-mt5-deployment')
    require(not workspace.is_symlink(),'DEPLOYMENT_REVIEW_REQUIRED')
    journals=[workspace/'journal.json',*workspace.glob('runs/*/journal.json')]
    expected=['staged','quiesced','backed_up','cli_installed','adapter_installed',
              'units_installed','migrated','verified','complete']
    for path in journals:
        require(not path.is_symlink(),'DEPLOYMENT_REVIEW_REQUIRED')
        if path.exists():
            journal=json.loads(path.read_text())
            require(journal.get('schema')==1 and journal.get('steps')==expected
                    and journal.get('inflight') is None,'DEPLOYMENT_REVIEW_REQUIRED')


def run(args,admin):
    """Root-only CLI operations; no sudo rule or web route exposes this port."""
    from catalogue_v2 import load as catalogue_load
    if args.engine_action=='status':
        with admin.config_lock():
            return public()
    with admin.config_lock():
        pass
    with supervisor_lock():
        with admin.config_lock():
            catalogue=catalogue_load()
            action=args.engine_action
            data=load()
            if action=='start':
                deployment_idle()
                import sys
                body=sys.stdin.buffer.read(16385)
                require(len(body)<=16384,'PROFILE_ENGINE_INPUT')
                data=prepare(admin,catalogue,args.profile,args.market_role,json.loads(body))
            else:
                require(data['active'] is not None,'PROFILE_NO_EXECUTION')
                if data['active']['state']=='finalizing':
                    require(action=='finish','PROFILE_FINISH_REQUIRED')
                    return finish(admin,catalogue,data)
            ticket=data['active']['ticket']
        # A long run holds only the supervisor lock, not the catalogue lock.
        # Errors/interruption deliberately retain the durable execution fence.
        try:
            result=launch(admin,ticket,action,args.cycles)
        except Exception as error:
            with admin.config_lock():
                data=load()
                data['active']['result']=dict(error=admin.safe_error(error))
                persist(admin,data)
            raise
        with admin.config_lock():
            data=load()
            return record_result(admin,catalogue_load(),data,result,action)
