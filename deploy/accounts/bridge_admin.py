#!/usr/bin/env python3
"""Unprivileged local Bridge metadata adapter; never loads passwords or connects."""
import json,os,sys
from profiles import HOME,BRIDGE,STATE,ROLES,profile,match_bridge,bridge_entry,require
sys.path.insert(0,str(HOME/'.local/opt/linux-mt5/current/src'))
from linux_mt5.bridge.settings import Settings
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.accounts import BrokerAccounts

def main():
    os.umask(0o077);require(os.geteuid()!=0,'NON_ROOT_RUNTIME_REQUIRED')
    action=sys.argv[1]
    if action=='create':
        roles=sys.argv[2:];require(roles and all(r in ROLES for r in roles),'UNKNOWN_ROLE')
        settings=Settings(BRIDGE)
        try:
            with settings.edit() as data:
                for role in roles:
                    p=profile(role)
                    if p['alias'] in data['accounts']:match_bridge(p,data)
                    else:data['accounts'][p['alias']]=bridge_entry(p)
        finally:settings.close()
        print(json.dumps({'created_or_matched':roles,'dry_run':True,'connected':False}))
    elif action=='enable':
        role=sys.argv[2];p=profile(role);require(p['enabled'] is False,'ALREADY_ENABLED');b=Bridge(STATE,BRIDGE)
        try:
            match_bridge(p,b.config)
            result=BrokerAccounts(b).assign(p['alias'],p['terminal_id'])
        finally:b.close()
        print(json.dumps(result))
    elif action=='dry-run':
        role=sys.argv[2];p=profile(role);b=Bridge(STATE,BRIDGE)
        try:
            match_bridge(p,b.config)
            result=BrokerAccounts(b).dry_run(p['alias'],'on')
        finally:b.close()
        print(json.dumps(result))
    elif action=='check-one':
        p=profile(sys.argv[2]);data=json.loads(BRIDGE.read_text());match_bridge(p,data);print(json.dumps({'matched':True,'dry_run':True}))
    elif action=='check':
        data=json.loads(BRIDGE.read_text());print(json.dumps({r:bool(match_bridge(profile(r),data)) for r in ROLES}))
    else:require(False,'UNSUPPORTED_LOCAL_ACTION')
if __name__=='__main__':
    try:main()
    except Exception as e:
        # Never stringify exceptions or request payloads.
        code=str(e) if type(e).__name__=='AdminError' else 'LOCAL_CONFIGURATION_FAILED'
        print(json.dumps({'ok':False,'error':code}));sys.exit(2)
