#!/usr/bin/env python3
"""Administrative RC9.1 control plane. Never runs Wine or imports runtime code as root."""
import grp
import re
import argparse,fcntl,getpass,json,os,resource,subprocess,sys,tempfile,math
from contextlib import contextmanager
from pathlib import Path
LIB=Path(__file__).resolve().parent
sys.path.insert(0,str(LIB))
from profiles import BASE,HOME,BRIDGE,ROLES,AdminError,profile,validate,identity,permitted,require,safe_error

SAFE_ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LANG':'C.UTF-8','HOME':'/root'}

def atomic(path,data,mode=0o640,gid=None):
    require(not path.is_symlink(),'SYMLINK_REJECTED')
    fd,name=tempfile.mkstemp(prefix='.'+path.name+'.',dir=path.parent)
    try:
        os.fchmod(fd,mode);os.fchown(fd,0,grp.getgrnam("linux-mt5").gr_gid if gid is None else gid)
        with os.fdopen(fd,'wb') as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.replace(name,path)
        directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(directory)
        finally:os.close(directory)
    finally:
        if os.path.exists(name):os.unlink(name)

def save(p):atomic(BASE/'accounts'/f"{p['role']}.json",(json.dumps(p,indent=2)+'\n').encode())

def unit(role):return 'linux-mt5-account-'+role+'.service'
def active(role):return subprocess.run(['systemctl','is-active','--quiet',unit(role)],env=SAFE_ENV).returncode==0

def systemctl(action,role):
    if action=='reset-failed':
        state=subprocess.run(['systemctl','is-failed','--quiet',unit(role)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=SAFE_ENV)
        if state.returncode!=0:return
    r=subprocess.run(['systemctl',action,unit(role)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=SAFE_ENV)
    require(r.returncode==0,'SERVICE_OPERATION_FAILED')

@contextmanager
def config_lock():
    directory=Path('/run/linux-mt5-account-admin')
    directory.mkdir(mode=0o700,exist_ok=True)
    require(not directory.is_symlink() and directory.stat().st_uid==0 and directory.stat().st_mode & 0o777 == 0o700,'UNSAFE_ADMIN_LOCK_DIRECTORY')
    fd=os.open(directory/'configuration.lock',os.O_CREAT|os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'a') as lock:
        require(os.fstat(lock.fileno()).st_uid==0,'UNSAFE_ADMIN_LOCK')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);yield

def decoded(result):
    if result.returncode:
        try:error=json.loads(result.stdout).get('error','ACCOUNT_OPERATION_FAILED')
        except Exception:error='ACCOUNT_OPERATION_FAILED'
        if isinstance(error,dict):error=error.get('code')
        require(False,error if isinstance(error,str) and re.fullmatch('[A-Z0-9_]{1,80}',error) else 'ACCOUNT_OPERATION_FAILED')
    try:return json.loads(result.stdout)
    except Exception:raise AdminError('INVALID_ADMIN_RESPONSE') from None

def local(action,*values):
    return decoded(subprocess.run(['/usr/sbin/runuser','-u','linux-mt5','--','/usr/bin/python3',str(LIB/'bridge_admin.py'),action,*values],capture_output=True,text=True,env=SAFE_ENV))

def credential_operation(role,action,*values,pair=False):
    roles=ROLES if pair else (role,)
    cmd=['systemd-run','--quiet','--wait','--pipe','--collect','--service-type=exec',
         '--property=User=linux-mt5','--property=Group=linux-mt5','--property=WorkingDirectory='+str(HOME),
         '--property=UMask=0077','--property=LimitCORE=0','--property=NoNewPrivileges=yes','--property=TimeoutStartSec=90','--property=RuntimeMaxSec=90']
    for r in roles:
        p=profile(r);permitted(p)
        require(p['enabled'],'ACCOUNT_DISABLED')
        require((BASE/'credentials'/f'{r}.cred').is_file() and p.get('credential_binding')==identity(p),'PASSWORD_ENTRY_REQUIRED')
        cmd.append('--property=LoadCredentialEncrypted='+p['credential_id']+':'+str(BASE/'credentials'/f'{r}.cred'))
    cmd += ['/usr/bin/python3',str(LIB/'credential_run.py'),role,action,*values]
    result=subprocess.run(cmd,capture_output=True,text=True,env=SAFE_ENV)
    return decoded(result)

def encrypt(p,password):
    require(password and len(password)<=1024 and not any(c in password for c in '\x00\r\n'),'INVALID_PASSWORD_INPUT')
    # Raw password travels only over stdin. Ciphertext alone is returned.
    result=subprocess.run(['systemd-creds','encrypt','--with-key=host','--name='+p['credential_id'],'-','-'],input=password.encode(),capture_output=True,env=SAFE_ENV)
    require(result.returncode==0 and result.stdout,'CREDENTIAL_ENCRYPTION_FAILED')
    return result.stdout

def passwords(roles):
    require(sys.stdin.isatty(),'INTERACTIVE_SSH_TTY_REQUIRED')
    values={};encrypted={};profiles={}
    for role in roles:
        p=profile(role);permitted(p);profiles[role]=p
        password=getpass.getpass(p['alias']+' MASTER password: ')
        confirmation=getpass.getpass(p['alias']+' confirm MASTER password: ')
        require(password==confirmation,'PASSWORD_CONFIRMATION_MISMATCH')
        require(bool(password),'EMPTY_PASSWORD')
        values[role]=password
    # Encrypt all requested inputs before replacing any existing credential.
    for role,p in profiles.items():encrypted[role]=encrypt(p,values[role])
    values.clear()
    restarted=[]
    for role,p in profiles.items():
        was_active=active(role)
        atomic(BASE/'credentials'/f'{role}.cred',encrypted[role],0o600,0)
        p['credential_binding']=identity(p);p['master_access_verified']=False;save(p)
        if was_active:systemctl('restart',role);restarted.append(role)
    return {'encrypted_credentials_updated':list(roles),'monitor_restarted':restarted,'connected':None if restarted else False,'master_access_verified':False,'passwords_printed':False}

def summary(role):
    p=profile(role)
    return {**p,'credential_present':(BASE/'credentials'/f'{role}.cred').is_file(),
            'monitor_active':active(role),'trading_authorized':False}

def main():
    resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.umask(0o077)
    parser=argparse.ArgumentParser(description='RC9.1 demo administration; no order-execution commands.')
    parser.add_argument('--machine',action='store_true',help='Send progress to stderr; JSON only on stdout')
    sub=parser.add_subparsers(dest='operation',required=True)
    sub.add_parser('list')
    sub.add_parser('catalogue-v2')
    engine=sub.add_parser('engine').add_subparsers(dest='engine_action',required=True)
    engine.add_parser('status')
    q=engine.add_parser('pause');q.add_argument('--profile',choices=('blue','yellow'))
    for action in ('start','background-start','arm-web'):
        q=engine.add_parser(action);q.add_argument('profile',choices=('blue','yellow'));q.add_argument('--market-role',choices=ROLES,required=True)
        q.add_argument('--cycles',type=int,default=0)
    q=engine.add_parser('service-run',help=argparse.SUPPRESS);q.add_argument('--profile',choices=('blue','yellow'),required=True)
    q.add_argument('--run-id',required=True);q.add_argument('--token',required=True);q.add_argument('--cycles',type=int,default=0)
    for action in ('resume','background-resume','close','finish','resolve','stop','recover'):
        q=engine.add_parser(action);q.add_argument('--profile',choices=('blue','yellow'));q.add_argument('--cycles',type=int,default=0)
    book=sub.add_parser('book').add_subparsers(dest='book_action',required=True)
    for action in ('setup','list','add','resume-initial'):
        book.add_parser(action)
    for action in ('prepare-initial','install-initial'):
        book.add_parser(action).add_argument('directory')
    book.add_parser('password').add_argument('number')
    book.add_parser('add-form')
    book.add_parser('list-v2')
    for action in ('resolve','edit','remove'):
        book.add_parser(action).add_argument('reference')
    select=book.add_parser('select');select.add_argument('number');select.add_argument('role',choices=ROLES)
    ref_select=book.add_parser('select-ref');ref_select.add_argument('reference');ref_select.add_argument('role',choices=ROLES)

    model=sub.add_parser('model').add_subparsers(dest='model_action',required=True)
    model.add_parser('list')
    create=model.add_parser('create');create.add_argument('name')
    create.add_argument('--type',choices=('single','twoside','mirror'),required=True)
    for option in ('account','prop','personal'):
        create.add_argument('--'+option)
    create.add_argument('--strategy',required=True);create.add_argument('--symbol',required=True)
    create.add_argument('--timeframe',default='M1');create.add_argument('--volume',default='0.01')
    for action in ('config','status','remove','start','stop'):
        q=model.add_parser(action);q.add_argument('reference')
        if action=='start':q.add_argument('--mode',choices=('simulation','dry-run'),required=True)

    for switch in ('monitor','autostart'):
        q=sub.add_parser(switch)
        q.add_argument('role',choices=ROLES)
        q.add_argument('mode',choices=('show','on','off'),nargs='?',default='show')
    for name in ('create','status','enable','disable','start','stop','diagnose','benchmark','snapshot','health','exposure'):
        q=sub.add_parser(name);q.add_argument('role',choices=ROLES)
    q=sub.add_parser('audit');q.add_argument('role',choices=ROLES);q.add_argument('--volume',default='0.01')
    q=sub.add_parser('passwords');q.add_argument('role',choices=(*ROLES,'all'),nargs='?',default='all')
    for name in ('set-login','set-server'):
        q=sub.add_parser(name);q.add_argument('role',choices=ROLES);q.add_argument('value')
    q=sub.add_parser('dry-run');q.add_argument('role',choices=ROLES);q.add_argument('mode',choices=('show','on','off'),default='show',nargs='?')
    q=sub.add_parser('preflight');q.add_argument('--prop-volume',required=True);q.add_argument('--personal-volume',required=True)
    args=parser.parse_args();require(os.geteuid()==0,'RUN_FROM_ADMINISTRATIVE_SSH_WITH_SUDO')
    op=args.operation
    if op in ('monitor','autostart'):
        from switches import control
        return control(args.role,op,args.mode,sys.modules[__name__])
    if op=='engine':
        from profile_engine import run
        require(getattr(args,'cycles',0)>=0,'PROFILE_INTERVAL')
        return run(args,sys.modules[__name__])
    if op=='catalogue-v2':
        from catalogue_v2 import run, MAX_BODY
        raw=sys.stdin.buffer.read(MAX_BODY+1)
        require(len(raw)<=MAX_BODY,'INVALID_CATALOGUE_REQUEST')
        request=json.loads(raw)
        if isinstance(request,dict) and request.get('action')=='engine-launch':
            from profile_engine import web_launch
            return web_launch(request,sys.modules[__name__])
        with config_lock():return run(request,sys.modules[__name__])
    if op=='model':
        from model_book import run
        with config_lock():return run(args,sys.modules[__name__])
    if op=='book':
        from account_book import run
        with config_lock():return run(args,sys.modules[__name__])
    if op=='list':return {'accounts':[summary(r) for r in ROLES if (BASE/'accounts'/f'{r}.json').exists()]}
    if op=='status':
        p=profile(args.role)
        if not p['enabled']:return {'account':args.role,'enabled':False,'connected':False,'trading_authorized':False}
        if active(args.role):
            from rpc_client import call
            return call(args.role,'status')
        return credential_operation(args.role,'status')
    if op=='exposure':
        if active(args.role):
            from rpc_client import call
            return call(args.role,'exposure')
        return credential_operation(args.role,'exposure')
    if op in ('snapshot','health'):
        from rpc_client import call
        return call(args.role,op)
    if op=='audit':
        if active(args.role):
            from rpc_client import call
            volume=float(args.volume);require(math.isfinite(volume) and volume>0,'INVALID_VOLUME')
            result=call(args.role,'audit')
            if result.get('ok'):
                spec=result['symbol']
                spec['volume_valid']=spec['minimum']<=volume<=spec['maximum'] and abs(volume/spec['step']-round(volume/spec['step']))<1e-7
            return result
        return credential_operation(args.role,'audit',args.volume)
    if op in ('diagnose','benchmark'):return credential_operation(args.role,op)
    if op=='preflight':return credential_operation('prop','preflight',args.prop_volume,args.personal_volume,pair=True)
    if op=='passwords':
        with config_lock():return passwords(ROLES if args.role=='all' else (args.role,))
    with config_lock():
        p=profile(args.role)
        if op=='create':return local('create',args.role)
        if op=='dry-run':
            require(args.mode!='off','ORDER_EXECUTION_NOT_AUTHORIZED')
            if args.mode=='on':local('dry-run',args.role)
            local('check-one',args.role)
            return {'role':args.role,'dry_run':True,'trading_authorized':False}
        if op=='start':
            credential_operation(args.role,'status')
            p['master_access_verified']=True;save(p)
            systemctl('reset-failed',args.role);systemctl('enable',args.role);systemctl('start',args.role)
            return {'role':args.role,'monitor_started':True,'read_only':True}
        if op=='stop':
            systemctl('stop',args.role)
            return {'role':args.role,'monitor_stopped':True,'terminal_stopped':False}
        if op=='enable':
            if not p['enabled']:local('enable',args.role);p['enabled']=True;save(p)
            return summary(args.role)
        if op=='disable':
            if p['enabled']:
                was_active=active(args.role)
                if was_active:systemctl('stop',args.role)
                try:credential_operation(args.role,'disable')
                except Exception:
                    if was_active:systemctl('start',args.role)
                    raise
                p['enabled']=False;save(p);systemctl('disable',args.role)
            return summary(args.role)
        if op in ('set-login','set-server'):
            require(p['enabled'],'ENABLE_ACCOUNT_BEFORE_IDENTITY_CHANGE')
            if op=='set-login':require(args.value.isdigit() and int(args.value)>0,'INVALID_LOGIN')
            else:require(0<len(args.value)<=128 and not any(c in args.value for c in '\r\n\x00'),'INVALID_SERVER')
            candidate=dict(p)
            candidate['login' if op=='set-login' else 'server']=str(int(args.value)) if op=='set-login' else args.value
            permitted(candidate)
            if identity(candidate)==identity(p):return {'role':args.role,'metadata_changed':False}
            was_active=active(args.role)
            if was_active:systemctl('stop',args.role)
            try:credential_operation(args.role,op,args.value)
            except Exception:
                if was_active:systemctl('start',args.role)
                raise
            p['login' if op=='set-login' else 'server']=str(int(args.value)) if op=='set-login' else args.value
            p['master_access_verified']=False;save(p);systemctl('disable',args.role)
            return {'role':args.role,'metadata_updated':True,'credential_reentry_required':True,'new_identity_authorization_required':True,'monitor_active':False}
    require(False,'UNSUPPORTED_ADMIN_ACTION')

if __name__=='__main__':
    try:
        from contextlib import redirect_stdout, nullcontext
        with redirect_stdout(sys.stderr) if '--machine' in sys.argv[1:] else nullcontext():
            result=main()
        print(json.dumps(result,indent=2,allow_nan=False))
    except Exception as e:
        code=safe_error(e)
        print(json.dumps({'ok':False,'error':code,'trading_authorized':False}));sys.exit(2)
