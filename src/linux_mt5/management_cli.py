"""Unified CLI v2.1: presentation only; management services remain independent."""
import argparse
import json
import math
import os
import sys
import time

from . import __version__
from .management import accounts, system, strategies
from .management.errors import ManagementError, require


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # Do not echo untrusted input or accidental secrets in diagnostics.
        raise ManagementError('INVALID_ARGUMENTS')


def command_parser():
    p=Parser(prog='mt5',allow_abbrev=False,description='Linux-MT5 management (no order submission). --json on any command.')
    p.add_argument('--version',action='version',version=__version__)
    groups=p.add_subparsers(dest='group',required=True)
    groups.add_parser('version')
    status=groups.add_parser('status',help='Read cached account/system status; --live polls display only')
    status.add_argument('--live',action='store_true')
    status.add_argument('--interval',type=float)
    status.add_argument('--count',type=int,help='Bound live refresh count')
    for name in ('start','stop','restart'):
        q=groups.add_parser(name,help='Explicit observer lifecycle, per role (not terminal/trading)')
        q.add_argument('--role',choices=accounts.ROLES,required=True)
    groups.add_parser('doctor')
    groups.add_parser('logs')
    groups.add_parser('backup').add_argument('destination')
    for name, action in [('terminal','status'),('watchdog','status'),('time','status'),
                         ('risk','status'),('simulator','status'),('report','list')]:
        q=groups.add_parser(name).add_subparsers(dest='action',required=True)
        q.add_parser(action)
    book=groups.add_parser('account').add_subparsers(dest='action',required=True)
    for action in ('list','add'):
        book.add_parser(action)
    for action in ('edit','remove','select','status','balance','equity','margin','positions','orders','history','verify'):
        q=book.add_parser(action)
        q.add_argument('reference')
        if action=='select':
            q.add_argument('role',choices=accounts.ROLES)
    model=groups.add_parser('model').add_subparsers(dest='action',required=True)
    model.add_parser('list')
    q=model.add_parser('create')
    q.add_argument('name')
    q.add_argument('--type',choices=('single','twoside','mirror'),required=True)
    for option in ('account','prop','personal'):
        q.add_argument('--'+option)
    q.add_argument('--strategy',required=True,choices=strategies.NAMES)
    q.add_argument('--symbol',required=True)
    q.add_argument('--timeframe',default='M1')
    q.add_argument('--volume',default='0.01')
    for action in ('config','status','remove','start','stop'):
        q=model.add_parser(action)
        q.add_argument('reference')
        if action=='start':
            q.add_argument('--mode',choices=('simulation','dry-run'),required=True)
    strategy=groups.add_parser('strategy').add_subparsers(dest='action',required=True)
    strategy.add_parser('list')
    for action in ('info','config','test'):
        q=strategy.add_parser(action)
        q.add_argument('reference',choices=strategies.NAMES)
        if action=='test':
            q.add_argument('--input',required=True)
            q.add_argument('--now',type=float,help='Historical signal test only; never used for dispatch')
    return p


def normalize(argv):
    args=list(argv)
    json_mode='--json' in args
    args=[a for a in args if a!='--json']
    if json_mode and args==['--version']:args=['version']
    # Accept both the documented ref-first and action-first forms. Explicit
    # name: references escape a name identical to a command keyword.
    ref_actions={'account':('status','balance','equity','margin','positions','orders','history','verify'),
                 'model':('config','status','start','stop'), 'strategy':('info','config','test')}
    if len(args)>=3 and args[0] in ref_actions and args[2] in ref_actions[args[0]]:
        actions=ref_actions[args[0]]+('list','add','edit','remove','select','create')
        if args[1] not in actions:
            args[1],args[2]=args[2],args[1]
    return args,json_mode


def dispatch(a):
    op=a.group
    action=getattr(a,'action',None)
    if op=='version':return {'version':__version__}
    if op=='status':return system.status()
    if op in ('start','stop','restart'):return system.lifecycle(op,a.role)
    if op=='doctor':return system.doctor()
    if op=='backup':return system.backup(a.destination)
    if op=='logs':return system.logs()
    if op=='terminal':return system.terminal_status()
    if op=='watchdog':return system.watchdog_status()
    if op=='time':return system.time_status()
    if op=='report':return system.reports()
    if op=='simulator':return system.reports() | {'execution':False}
    if op=='risk':return system.risk_status()
    if op=='account':
        if action=='list':return accounts.list_accounts()
        if action=='add':return accounts.admin('book','add-form',interactive=True)
        if action=='select':return accounts.admin('book','select-ref',a.reference,a.role,interactive=True)
        if action in ('edit','remove'):return accounts.admin('book',action,a.reference,interactive=True)
        return accounts.account_read(a.reference,action)
    if op=='strategy':
        if action=='list':return {'strategies':strategies.catalogue()}
        if action=='test':return strategies.test(a.reference,a.input,a.now)
        return strategies.info(a.reference)
    if op=='model':
        if action=='list':return accounts.admin('model','list')
        if action=='create':
            args=['model','create',a.name]
            for option in ('type','account','prop','personal','strategy','symbol','timeframe','volume'):
                value=getattr(a,option)
                if value is not None:args.extend(['--'+option,value])
            return accounts.admin(*args,interactive=True)
        args=['model',action,a.reference]
        if action=='start':args.extend(['--mode',a.mode])
        return accounts.admin(*args,interactive=action in ('remove','start','stop'))
    raise ManagementError('UNSUPPORTED_OPERATION')


def render(data, json_mode):
    if json_mode:
        print(json.dumps({'schema_version':'2.1','ok':True,'data':data},allow_nan=False),flush=True)
    else:
        def lines(value,level=0):
            pad='  '*level
            if isinstance(value,dict):
                for key,item in value.items():
                    if isinstance(item,(dict,list)):
                        print(pad+key+':')
                        lines(item,level+1)
                    else:print(pad+key+': '+('unknown' if item is None else str(item)))
            elif isinstance(value,list):
                if not value:print(pad+'(empty)')
                for item in value:
                    print(pad+'-')
                    lines(item,level+1)
            else:print(pad+str(value))
        lines(data)


def main(argv=None):
    os.umask(0o077)
    raw=sys.argv[1:] if argv is None else argv
    args,json_mode=normalize(raw)
    try:
        # Argparse disables abbreviation in the root parser; also enforce it
        # on descendants to avoid accidental option/mutation selection.
        p=command_parser()
        def strict(parser):
            parser.allow_abbrev=False
            for action in parser._actions:
                if isinstance(action,argparse._SubParsersAction):
                    for child in action.choices.values():strict(child)
        strict(p)
        parsed=p.parse_args(args)
        if parsed.group=='status':
            require(parsed.live or (parsed.interval is None and parsed.count is None),'LIVE_OPTION_REQUIRED')
            interval=1 if parsed.interval is None else parsed.interval
            count=parsed.count
            require(math.isfinite(interval) and 1<=interval<=60 and
                    (count is None or 1<=count<=10000),'INVALID_POLL_OPTIONS')
            if parsed.live:
                while True:
                    render(dispatch(parsed),json_mode)
                    if count is not None:
                        count-=1
                        if count==0:break
                    time.sleep(interval)
                return 0
        render(dispatch(parsed),json_mode)
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        code=getattr(error,'code','OPERATION_FAILED')
        code=ManagementError(code).code
        if json_mode:
            print(json.dumps({'schema_version':'2.1','ok':False,'error':{'code':code}}))
        else:
            print('Error: '+code,file=sys.stderr)
        return 2
