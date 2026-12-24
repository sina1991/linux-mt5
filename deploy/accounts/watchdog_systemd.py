"""Route bounded watchdog recovery through the fixed credential-backed START unit."""
import json
from pathlib import Path
import subprocess
import sys
from profiles import HOME, ROLES, require, safe_error


def command(role, run=subprocess.run):
    require(role in ROLES,'UNKNOWN_ROLE')
    alias=role.upper()
    base=[str(HOME/'.local/bin/trade'),'--backend','mt5','mt5','terminal']
    def query(action):
        result=run(base+[action,alias],capture_output=True,text=True,timeout=60,check=False)
        require(result.returncode==0,'TERMINAL_CONTROL_UNCONFIRMED')
        document=json.loads(result.stdout)
        require(document.get('ok') is True,'TERMINAL_CONTROL_UNCONFIRMED')
        return document['data']
    observed=query('watchdog')
    if observed['status']!='missing':
        return observed
    # The check-only watchdog has positively authenticated the prior creation
    # receipt and observed no process. Recheck persisted intent before requesting
    # the START helper; the helper consumes the durable recovery budget.
    state=query('status')
    intent=state.get('desired') or {}
    if not (intent.get('desired_running') and intent.get('enabled') and
            intent.get('watchdog_recovery') and not intent.get('hold_active')):
        return dict(observed,status='policy_blocked')
    unit='linux-mt5-terminal-start-'+alias+'.service'
    inactive=run(['systemctl','--system','is-active','--quiet',unit],
                 capture_output=True,text=True,timeout=10,check=False)
    require(inactive.returncode==3,'TERMINAL_CGROUP_STATE_UNVERIFIED')
    wrapper='linux-mt5-terminal@'+alias+'.service'
    wrapper_state=run(['systemctl','--user','is-active','--quiet',wrapper],
                      capture_output=True,text=True,timeout=10,check=False)
    require(wrapper_state.returncode in (0,3),'TERMINAL_CGROUP_STATE_UNVERIFIED')
    # Re-establish the wrapper if it failed; otherwise activate only its
    # dead system cgroup without invoking the normal STOP path.
    target=['systemctl','--system','start',unit] if wrapper_state.returncode==0 else ['systemctl','--user','start',wrapper]
    started=run(target,capture_output=True,text=True,timeout=365,check=False)
    require(started.returncode==0,'TERMINAL_RECOVERY_NOT_CONFIRMED')
    state=query('status')
    require(state.get('lifecycle_status')=='running_managed','TERMINAL_RECOVERY_NOT_CONFIRMED')
    return dict(observed,status='recovered',managed=True)


if __name__=='__main__':
    try: print(json.dumps(command(sys.argv[1].lower())))
    except Exception as error:
        print(json.dumps({'ok':False,'error':safe_error(error),'trading_authorized':False}))
        sys.exit(2)
