"""Administrative command router. Does not instantiate a trading client."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sqlite3
import sys
from . import runtime, services, snapshot
from ..contracts import TradeError


def main():
    os.umask(0o077)
    home=Path.home()
    config=home/'.config/linux-mt5'
    prefix=home/'.local/share/linux-mt5/wine'
    state=Path(os.environ.get('LINUX_MT5_HOME',home/'.local/state/linux-mt5'))
    parser=argparse.ArgumentParser(prog='mt5-admin')
    commands=parser.add_subparsers(dest='operation',required=True)
    for name in ('doctor','units','display','env'):
        commands.add_parser(name)
    service=commands.add_parser('service')
    service.add_argument('module',choices=services.UNITS)
    service.add_argument('action',choices=services.ACTIONS)
    provision=commands.add_parser('provision')
    provision.add_argument('--python-installer',required=True)
    provision.add_argument('--python-sha256',required=True)
    source=provision.add_mutually_exclusive_group(required=True)
    source.add_argument('--terminal-source')
    source.add_argument('--mt5-installer')
    provision.add_argument('--mt5-sha256')
    provision.add_argument('--interactive',action='store_true')
    commands.add_parser('backup').add_argument('destination')
    restore=commands.add_parser('restore')
    restore.add_argument('source')
    restore.add_argument('destination')
    args=parser.parse_args()
    action=args.operation
    try:
        if action=='env':
            from shlex import quote
            for key,value in dict(WINEPREFIX=prefix,DISPLAY=':97',XAUTHORITY=config/'Xauthority',
                                  LINUX_MT5_BRIDGE_CONFIG=config/'bridge.json',LINUX_MT5_HOME=state).items():
                print('export '+key+'='+quote(str(value)))
            return 0
        if action=='service':
            return services.control(args.action,args.module)
        if action=='display':
            services.display()
        if action=='units':
            result=services.install_units(Path(__file__).resolve().parents[3],home)
        elif action=='doctor':
            result=runtime.health(prefix,config/'bridge.json')
        elif action=='provision':
            result=runtime.provision(args,prefix,config/'bridge.json')
        else:
            result=snapshot.bundle(state,config,args.destination,getattr(args,'source',None))
        print(json.dumps(result,indent=2))
        return 3 if action=='doctor' and not result['runtime_ready'] else 0
    except (OSError,ValueError,TradeError,sqlite3.Error,subprocess.SubprocessError,KeyError) as error:
        print('Deployment error:',error,file=sys.stderr)
        return 2
