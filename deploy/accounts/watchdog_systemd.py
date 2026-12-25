"""Route bounded watchdog recovery through the fixed credential-backed START unit."""
import json
from pathlib import Path
import subprocess
import sys
from profiles import HOME, ROLES, require, safe_error


# The CLI reports a healthy/manual-stop check with 0 and a non-healthy
# but valid observation (including missing) with 3. Other codes are errors.
CHECK_OK = frozenset({'healthy','manual_stop'})
CHECK_REVIEW = frozenset({'missing','review','unmanaged','policy_blocked','rate_limited'})


def query(role, action, run=subprocess.run):
    base=[str(HOME/'.local/bin/trade'),'--backend','mt5','mt5','terminal']
    result=run(base+[action,role.upper()],capture_output=True,text=True,timeout=90,check=False)
    try:
        document=json.loads(result.stdout)
    except (ValueError,TypeError):
        require(False,'TERMINAL_CONTROL_UNCONFIRMED')
    require(isinstance(document,dict),'TERMINAL_CONTROL_UNCONFIRMED')
    if document.get('ok') is not True:
        error=document.get('error')
        code=error.get('code') if isinstance(error,dict) else error
        require(False,code if code in ('TERMINAL_BUSY','TERMINAL_CONTROL','TERMINAL_CONTROL_UNCONFIRMED',
                                         'TERMINAL_IDENTITY_UNVERIFIED') else 'TERMINAL_CONTROL_UNCONFIRMED')
    data=document.get('data')
    require(isinstance(data,dict),'TERMINAL_CONTROL_UNCONFIRMED')
    if action=='watchdog':
        status=data.get('status')
        require((result.returncode==0 and status in CHECK_OK) or
                (result.returncode==3 and status in CHECK_REVIEW),'TERMINAL_CONTROL_UNCONFIRMED')
    else:
        require(result.returncode==0,'TERMINAL_CONTROL_UNCONFIRMED')
    return data


def unit_state(unit, scope, run=subprocess.run):
    response=run(['systemctl',scope,'show','-p','LoadState','-p','ActiveState',unit],
                 capture_output=True,text=True,timeout=10,check=False)
    fields={}
    for line in response.stdout.splitlines():
        key,sep,value=line.partition('=')
        require(sep and key not in fields,'TERMINAL_CGROUP_STATE_UNVERIFIED')
        fields[key]=value
    require(response.returncode==0 and fields.get('LoadState')=='loaded'
            and fields.get('ActiveState') in ('active','inactive','failed','activating','deactivating','reloading'),
            'TERMINAL_CGROUP_STATE_UNVERIFIED')
    return fields['ActiveState']


def command(role, run=subprocess.run):
    require(role in ROLES,'UNKNOWN_ROLE')
    alias=role.upper()
    try:
        observed=query(role,'watchdog',run)
        if observed['status']!='missing':
            return observed
        # The check-only watchdog authenticated the prior creation receipt and
        # observed no process. No retries of uncertain lifecycle mutations.
        state=query(role,'status',run)
    except Exception as error:
        if safe_error(error)=='TERMINAL_BUSY':
            return {'terminal_id':alias,'status':'deferred','reason':'TERMINAL_BUSY','broker_connection_checked':False}
        raise
    if state.get('lifecycle_status')=='running_managed':
        return dict(observed,status='healthy',managed=True)
    require(state.get('lifecycle_status')=='missing' and state.get('processes')==[],
            'TERMINAL_IDENTITY_UNVERIFIED')
    intent=state.get('desired') or {}
    if not (intent.get('desired_running') and intent.get('enabled') and
            intent.get('watchdog_recovery') and not intent.get('hold_active')):
        return dict(observed,status='policy_blocked')
    unit='linux-mt5-terminal-start-'+alias+'.service'
    wrapper='linux-mt5-terminal@'+alias+'.service'
    helper_state=unit_state(unit,'--system',run)
    wrapper_state=unit_state(wrapper,'--user',run)
    if helper_state in ('activating','deactivating','reloading') or wrapper_state in ('activating','deactivating','reloading'):
        return dict(observed,status='deferred',reason='LIFECYCLE_IN_PROGRESS')
    require(helper_state in ('inactive','failed'),'TERMINAL_CGROUP_STATE_UNVERIFIED')
    # Re-establish a failed wrapper, or activate just the dead system cgroup.
    target=['systemctl','--system','start',unit] if wrapper_state=='active' else ['systemctl','--user','start',wrapper]
    started=run(target,capture_output=True,text=True,timeout=530,check=False)
    require(started.returncode==0,'TERMINAL_RECOVERY_NOT_CONFIRMED')
    try:
        state=query(role,'status',run)
    except Exception as error:
        if safe_error(error)=='TERMINAL_BUSY':
            return dict(observed,status='deferred',reason='TERMINAL_BUSY')
        raise
    require(state.get('lifecycle_status')=='running_managed','TERMINAL_RECOVERY_NOT_CONFIRMED')
    return dict(observed,status='recovered',managed=True)


if __name__=='__main__':
    try: print(json.dumps(command(sys.argv[1].lower())))
    except Exception as error:
        print(json.dumps({'ok':False,'error':safe_error(error),'trading_authorized':False}))
        sys.exit(2)
