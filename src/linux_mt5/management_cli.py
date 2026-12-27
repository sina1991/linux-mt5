"""Unified CLI v2.1: presentation only; management services remain independent."""
import argparse
import json
import math
import os
import sys
import time

from . import __version__
from .management import accounts, system, strategies, models, monitoring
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
    status.add_argument('--full',action='store_true',help='Expanded text; JSON is always complete')
    status.add_argument('--interval',type=float)
    status.add_argument('--count',type=int,help='Bound live refresh count')
    for name in ('start','stop','restart'):
        q=groups.add_parser(name,help='Explicit observer lifecycle, per role (not terminal/trading)')
        q.add_argument('--role',choices=accounts.ROLES,required=True)
    groups.add_parser('doctor')
    groups.add_parser('logs')
    groups.add_parser('backup').add_argument('destination')
    restore=groups.add_parser('restore',help='Verify and restore to a new staging directory only')
    restore.add_argument('source')
    restore.add_argument('destination')
    monitor=groups.add_parser('monitor',help='Read-only management telemetry').add_subparsers(dest='action',required=True)
    for operation in ('history','reports','performance','services','time','events'):
        monitor.add_parser(operation)
    for name, action in [('terminal','status'),('watchdog','status'),('time','status'),
                         ('risk','status'),('simulator','status'),('report','list')]:
        q=groups.add_parser(name).add_subparsers(dest='action',required=True)
        q.add_parser(action)
        if name=='terminal':
            for operation in ('start','stop','release'):
                t=q.add_parser(operation,help='Existing guarded terminal wrapper; quiesce observers/watchdogs/writers first')
                t.add_argument('--role',choices=accounts.ROLES,required=True)
                t.add_argument('--confirm-quiesced',action='store_true',required=True)
        if name=='time':
            q.add_parser('diagnose')
        if name=='simulator':
            for operation in ('create','run','step','pause','resume','stop','report','history'):
                t=q.add_parser(operation)
                t.add_argument('simulation_id')
                if operation=='create':t.add_argument('--input',required=True)
    book=groups.add_parser('account').add_subparsers(dest='action',required=True)
    for action in ('list','add','catalogue'):
        book.add_parser(action)
    for action in ('edit','remove','select','status','balance','equity','margin','positions','orders','history','verify'):
        q=book.add_parser(action)
        q.add_argument('reference')
        if action=='select':
            q.add_argument('role',choices=accounts.ROLES)
    profile=groups.add_parser('profile',help='Planning and owner-armed session controls').add_subparsers(dest='action',required=True)
    profile.add_parser('list')
    profile.add_parser('readiness')
    profile.add_parser('preflight').add_argument('profile',choices=('blue','yellow'))
    for action in ('start','pause','resume'):
        q=profile.add_parser(action)
        q.add_argument('profile',choices=('blue','yellow'))
        q.add_argument('--run-id',required=True)
        q.add_argument('--revision',required=True,help='Session revision for pause, web launch revision otherwise')
        q.add_argument('--confirm',action='store_true',required=True)
    for action in ('activate','prepare','bind','transfer','archive'):
        q=profile.add_parser(action)
        q.add_argument('profile',choices=('blue','yellow'))
        if action=='transfer':q.add_argument('destination',choices=('blue','yellow'))
        if action in ('activate','transfer'):q.add_argument('phase',type=int,choices=(1,2,3))
        q.add_argument('--confirm',action='store_true',required=True,help='Confirm configuration change only')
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
    for action in ('config','status','remove','start','stop','step','run','pause','resume','report','history'):
        q=model.add_parser(action)
        q.add_argument('reference')
        if action=='start':
            q.add_argument('--mode',choices=('simulation','dry-run'),required=True)
            q.add_argument('--input',required=True,help='Explicit offline scenario or signal snapshot; no broker access')
            q.add_argument('--now',type=float)
            q.add_argument('--run',help='Named persisted replay; if omitted, run a synchronous preview')
        if action=='status':
            q.add_argument('--run')
        if action in ('stop','step','run','pause','resume','report','history'):
            q.add_argument('--run',required=True)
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
                 'model':('config','status','start','stop','step','run','pause','resume','report','history'), 'strategy':('info','config','test')}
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
    if op=='restore':return system.restore(a.source,a.destination)
    if op=='monitor':return getattr(monitoring,action)()
    if op=='logs':return system.logs()
    if op=='terminal':
        if action=='status':return system.terminal_status()
        return system.terminal_lifecycle('stop' if action=='release' else action,a.role)
    if op=='watchdog':return system.watchdog_status()
    if op=='time':return system.time_diagnose() if action=='diagnose' else system.time_status()
    if op=='report':return system.reports()
    if op=='simulator':return system.simulation(action,getattr(a,'simulation_id',None),getattr(a,'input',None))
    if op=='risk':return system.risk_status()
    if op=='profile':
        catalogue=accounts.catalogue_request({'action':'list'})
        require('profile_plan' in catalogue,'PROFILE_HELPER_UNAVAILABLE')
        if action=='list':return catalogue['profile_plan']
        if action=='readiness':return accounts.catalogue_observed(catalogue)['execution']
        if action=='preflight':return accounts.broker_binding_preflight(catalogue,a.profile)
        if action in ('start','pause','resume'):
            run=catalogue.get('execution',{}).get('runs',{}).get(a.profile,{})
            pause=action=='pause'
            field='session_revision' if pause else 'web_launch_revision'
            reason='OWNER_WEB_ARMED' if action=='start' else 'OWNER_RESUME_REQUIRED'
            require(run.get('run_id')==a.run_id and run.get(field)==a.revision
                    and (pause or run.get('reason')==reason),'PROFILE_SESSION_CHANGED_REFRESH')
            request=dict(action='engine-pause' if pause else 'engine-launch',profile=a.profile,
                         revision=catalogue['revision'],run_id=a.run_id)
            request['session_revision' if pause else 'launch_revision']=a.revision
            return accounts.catalogue_request(request)
        request=dict(action='phase-activate' if action=='activate' else 'chain-'+action,
                     profile=a.profile,revision=catalogue['revision'],
                     profile_revision=catalogue['profile_plan']['revision'])
        if action in ('activate','transfer'):request['phase']=a.phase
        if action=='transfer':request['destination']=a.destination
        return accounts.catalogue_request(request)
    if op=='account':
        if action=='list':return accounts.list_accounts()
        if action=='catalogue':return accounts.catalogue_request({'action':'list'})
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
        model=accounts.admin('model','config',a.reference)
        if action=='config':return model
        if action=='remove':
            models.ensure_removable(system.STATE,model)
            return accounts.admin('model','remove','id:'+model['id'],interactive=True)
        if action=='start':
            if a.run is not None:
                require(a.mode=='simulation' and a.now is None,'MODEL_PREVIEW_UNSUPPORTED')
                return models.replay(system.STATE,model,'start',a.run,a.input)
            return models.preview(model,a.mode,a.input,a.now)
        if action=='status' and a.run is None:
            return model | {'offline_replays':models.replays(system.STATE,model),'background':False}
        return models.replay(system.STATE,model,action,a.run)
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


def render_status(data, json_mode, full=False):
    if json_mode or full:
        return render(data,json_mode)
    for role, account in data['accounts'].items():
        if account.get('verified') is True:
            print(f"{role.upper()}: Balance {account.get('balance')} | Equity {account.get('equity')} {account.get('currency')} | verified")
        else:
            print(f"{role.upper()}: unknown ({account.get('error','UNVERIFIED')})")
        terminal=data['terminals']['roles'][role]
        watchdog=data['watchdog']['roles'][role]
        observer=data['observers'][role]
        ownership='verified' if terminal.get('ownership_verified') else 'unverified'
        print(f"  Terminal {terminal['state']} ({ownership}) | Observer {observer['state']} | Watchdog {watchdog['state']}")
    print('Clock: '+str(data['clock'].get('clock_health','unknown'))+
          (' ('+str(data['clock']['blocking_reason'])+')' if data['clock'].get('blocking_reason') else ''))
    print('Trading authorized: False',flush=True)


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
                    render_status(dispatch(parsed),json_mode,parsed.full)
                    if count is not None:
                        count-=1
                        if count==0:break
                    time.sleep(interval)
                return 0
        if parsed.group=='status':render_status(dispatch(parsed),json_mode,parsed.full)
        else:render(dispatch(parsed),json_mode)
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
