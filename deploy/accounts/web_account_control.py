"""Fixed, asynchronous broker connection/terminal lifecycle adapter.

Installed separately from the account catalogue. No execution/strategy API.
The existing account-book service performs identity selection and verification.
"""
import contextlib
import fcntl
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid

STATE = Path('/var/lib/30na-login/013-broker-jobs')
LIB = Path('/usr/local/libexec/linux-mt5-accounts')
WORKER = 'mt5-013-broker-job.service'
ACTIVE = {'active','activating','deactivating','reloading'}
NUMBER = re.compile(r'[1-9][0-9]{0,8}')
CODE = re.compile(r'[A-Z][A-Z0-9_]{1,79}')


class Blocked(Exception):
    pass


def need(ok, code):
    if not ok:
        raise Blocked(code)


def root_path(path):
    for p in (path,*path.parents):
        need(not p.is_symlink() and p.stat().st_uid==0 and not p.stat().st_mode & 0o022,
             'UNTRUSTED_CONTROL_PATH')


@contextlib.contextmanager
def lock():
    root_path(STATE)
    need(STATE.stat().st_mode & 0o777==0o700,'UNSAFE_JOB_DIRECTORY')
    fd=os.open(STATE/'lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    with os.fdopen(fd,'a') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        yield


def read_job():
    path=STATE/'job.json'
    if not path.exists():
        return None
    root_path(path)
    return json.loads(path.read_text())


def write_atomic(path, job):
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.job-')
    try:
        with os.fdopen(fd,'w') as stream:
            json.dump(job,stream,allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name,path)
        fd=os.open(path.parent,os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def receipt_path(request_id):
    directory=STATE/'receipts'
    if not directory.exists():
        directory.mkdir(mode=0o700)
    root_path(directory)
    need(directory.stat().st_mode & 0o777==0o700,'UNSAFE_JOB_RECEIPTS')
    return directory/(request_id+'.json')


def read_receipt(request_id):
    path=receipt_path(request_id)
    if not path.exists():
        return None
    root_path(path)
    return json.loads(path.read_text())


def persist(job):
    # Latest state first makes an interrupted write fail-closed. Receipts
    # retain every request ID, so a delayed replay cannot switch accounts.
    write_atomic(STATE/'job.json',job)
    write_atomic(receipt_path(job['request']['request_id']),job)


def boot():
    return Path('/proc/sys/kernel/random/boot_id').read_text().strip()


def worker_state():
    result=subprocess.run(['/usr/bin/systemctl','show',WORKER,'-p','ActiveState','--value'],
                          capture_output=True,text=True,timeout=5)
    need(result.returncode==0 and result.stdout.strip() in ACTIVE|{'inactive','failed'},
         'JOB_WORKER_UNAVAILABLE')
    return result.stdout.strip()


def validate(request):
    need(isinstance(request,dict),'INVALID_ACCOUNT_JOB')
    if request=={'action':'status'}:
        return
    need(set(request)=={'action','request_id','role','number','expected_bound','confirm_quiesced'}
         and request['action'] in ('terminal-connect','terminal-release-job')
         and request['role'] in ('personal','prop')
         and request['confirm_quiesced'] is True,'INVALID_ACCOUNT_JOB')
    try:
        request_id=str(uuid.UUID(request['request_id']))
    except (ValueError,TypeError,AttributeError):
        raise Blocked('INVALID_ACCOUNT_JOB') from None
    need(request_id==request['request_id'],'INVALID_ACCOUNT_JOB')
    number=request['number']
    expected=request['expected_bound']
    need(isinstance(number,str) and NUMBER.fullmatch(number)
         and (expected is None or isinstance(expected,str) and NUMBER.fullmatch(expected)),
         'INVALID_ACCOUNT_JOB')
    if request['action']=='terminal-release-job':
        need(expected==number,'INVALID_ACCOUNT_JOB')


def projection(job):
    if not job:
        return {'available':True,'job':None,'trading_authorized':False}
    view={k:v for k,v in job.items() if k not in ('boot','request')}
    view.update({k:job['request'][k] for k in ('action','request_id','role','number')})
    if job['state'] in ('queued','running'):
        if (job['boot']!=boot() or
                (time.time()-job['updated']>20 and worker_state() not in ACTIVE)):
            view.update(state='review_required',error='JOB_INTERRUPTED_REVIEW_REQUIRED')
    return {'available':True,'job':view,'trading_authorized':False}


def handle(request):
    validate(request)
    with lock():
        previous=read_job()
        if request['action']=='status':
            return projection(previous)
        if previous and previous['request']['request_id']==request['request_id']:
            need(previous['request']==request,'JOB_ID_CONFLICT')
            return projection(previous)
        receipt=read_receipt(request['request_id'])
        if receipt is not None:
            need(receipt['request']==request,'JOB_ID_CONFLICT')
            return projection(receipt)
        need(not previous or previous['state'] in ('verified','blocked','reviewed'), 'ACCOUNT_JOB_REVIEW_REQUIRED')
        need(worker_state() not in ACTIVE,'ACCOUNT_JOB_ACTIVE')
        job=dict(request=request,state='queued',updated=time.time(),boot=boot())
        persist(job)
        try:
            subprocess.run(['/usr/bin/systemctl','start','--no-block',WORKER],check=True,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
        except (OSError,subprocess.SubprocessError):
            job.update(state='review_required',error='JOB_LAUNCH_UNCONFIRMED',updated=time.time())
            persist(job)
        return projection(job)


def get_state(admin,book,unit,user=True):
    args=('show','-p','LoadState','-p','ActiveState',unit)
    if user:
        result=book.runtime(admin,'/usr/bin/systemctl','--user',*args)
    else:
        result=subprocess.run(['/usr/bin/systemctl',*args],
                              env=admin.SAFE_ENV,capture_output=True,text=True,timeout=15)
    values=dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
    need(result.returncode==0 and values.get('LoadState')=='loaded'
         and values.get('ActiveState') in {'active','inactive'},'SERVICE_REVIEW_REQUIRED')
    return values['ActiveState']


def preflight(request,admin,book,engine,catalogue):
    need(not engine.load()['active'],'EXECUTION_RECORD_PRESENT')
    items=book.records()
    roles=book.active_roles(items,admin)
    role=request['role']
    current=next((k for k,v in roles.items() if v==role),None)
    number=request['number']
    need(current==request['expected_bound'],'ACCOUNT_BINDING_CHANGED_REFRESH')
    need(number in items and items[number]['Server'].casefold()!='mt5-linux','BROKER_ACCOUNT_REQUIRED')
    need(roles.get(number,role)==role,'ACCOUNT_ALREADY_SELECTED')
    for n in {current,number}-{None}:
        need(not catalogue.referenced(n),'ACCOUNT_REFERENCED_BY_SLOT')
    for writer in ('monitor','paper','pair-watch'):
        need(get_state(admin,book,'linux-mt5-'+writer+'.service')=='inactive','LOCAL_WRITER_ACTIVE')
    if current is not None and (request['action']=='terminal-release-job' or current!=number):
        exposure=admin.credential_operation(role,'exposure').get('exposure',{})
        need(type(exposure.get('positions')) is int and exposure['positions']==0
             and type(exposure.get('orders')) is int and exposure['orders']==0,'ACCOUNT_BUSY_OR_UNVERIFIED')
    return current


def release(request,admin,book):
    role=request['role']
    terminal='linux-mt5-terminal@'+role.upper()+'.service'
    timer='linux-mt5-watchdog@'+role.upper()+'.timer'
    watchdog='linux-mt5-watchdog@'+role.upper()+'.service'
    observer='linux-mt5-account-'+role+'.service'
    need(get_state(admin,book,terminal)=='active','TERMINAL_REVIEW_REQUIRED')
    # Explicit release pauses only the selected account's managed observers.
    # Do not stop or change other writers or order policy.
    book.user_unit(admin,'stop',timer)
    book.user_unit(admin,'stop',watchdog)
    if admin.active(role):
        admin.systemctl('stop',role)
    for unit,user in ((timer,True),(watchdog,True),(observer,False)):
        need(get_state(admin,book,unit,user)=='inactive','QUIESCE_SERVICES_FIRST')
    for writer in ('monitor','paper','pair-watch'):
        need(get_state(admin,book,'linux-mt5-'+writer+'.service')=='inactive','LOCAL_WRITER_ACTIVE')
    # The existing credential-backed ExecStop independently validates exposure
    # and writes the shutdown hold; it does not delete the account binding.
    book.user_unit(admin,'stop',terminal)
    need(get_state(admin,book,terminal)=='inactive'
         and get_state(admin,book,'linux-mt5-terminal-start-'+role.upper()+'.service',False)=='inactive',
         'TERMINAL_LIFECYCLE_UNCONFIRMED')


def work():
    with lock():
        job=read_job()
        need(job and job['state']=='queued' and job['boot']==boot(),'JOB_REVIEW_REQUIRED')
        job.update(state='running',updated=time.time())
        persist(job)
    mutating=False
    try:
        root_path(LIB)
        for name in ('manager.py','account_book.py','profile_engine.py','catalogue_v2.py'):
            root_path(LIB/name)
        sys.path.insert(0,str(LIB))
        import manager as admin
        import account_book as book
        import profile_engine as engine
        import catalogue_v2 as catalogue
        request=job['request']
        validate(request)
        with admin.config_lock():
            preflight(request,admin,book,engine,catalogue)
            mutating=True
            if request['action']=='terminal-connect':
                # Same fixed account-book contract, with the original writer
                # confirmation supplied by the explicitly acknowledged request.
                original=sys.stdin
                try:
                    sys.stdin=io.StringIO('yes\n')
                    result=book.select(admin,request['number'],request['role'])
                finally:
                    sys.stdin=original
                need(result.get('verified') is True and result.get('trading_authorized') is False
                     and result.get('number')==request['number'] and result.get('role')==request['role'],
                     'CONNECTION_UNVERIFIED')
            else:
                release(request,admin,book)
        result={'state':'verified'}
    except Exception as error:
        code=str(error)
        result={'state':'review_required' if mutating else 'blocked',
                'error':code if CODE.fullmatch(code) else 'ACCOUNT_JOB_UNCONFIRMED'}
    with lock():
        job.update(result,updated=time.time())
        persist(job)


def acknowledge():
    root_path(LIB)
    sys.path.insert(0,str(LIB))
    import manager as admin
    import account_book as book
    import profile_engine as engine
    with lock():
        job=read_job()
        need(job and projection(job)['job']['state']=='review_required'
             and worker_state() not in ACTIVE,'JOB_NOT_IN_MANUAL_REVIEW')
        need(input('Verify current MT5 identity, exposure, observer/watchdog and recovery status. Type REVIEWED to acknowledge only: ')=='REVIEWED',
             'REVIEW_NOT_CONFIRMED')
        with admin.config_lock():
            need(not engine.load()['active'],'EXECUTION_RECORD_PRESENT')
            book.active_roles(book.records(),admin)  # refuses unfinished selection and mismatches
        job.update(state='reviewed',updated=time.time(),error='OWNER_ACKNOWLEDGED_REVIEW')
        persist(job)
    print('Owner acknowledgement recorded; no account or terminal operation performed')


def main():
    need(os.geteuid()==0,'ROOT_REQUIRED')
    if sys.argv[1:]==['worker']:
        work()
        return
    if sys.argv[1:]==['acknowledge']:
        acknowledge()
        return
    need(sys.argv[1:]==['serve'],'INVALID_ACCOUNT_JOB')
    try:
        body=sys.stdin.buffer.read(8193)
        need(len(body)<=8192,'INVALID_ACCOUNT_JOB')
        result=handle(json.loads(body))
    except Exception as error:
        code=str(error)
        result={'available':False,'error':code if CODE.fullmatch(code) else 'ACCOUNT_CONTROL_UNAVAILABLE'}
    print(json.dumps(result,allow_nan=False),flush=True)


if __name__=='__main__':
    main()
