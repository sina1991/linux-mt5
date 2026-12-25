"""Root-owned RC9.1 metadata contracts. No broker or credential-value handling."""
import json
from pathlib import Path
BASE=Path('/etc/linux-mt5')
HOME=Path('/home/linux-mt5')
BRIDGE=HOME/'.config/linux-mt5/bridge.json'
STATE=HOME/'.local/state/linux-mt5'
ROLES=('personal','prop')
class AdminError(Exception):pass

def safe_error(error):
    """Export only fixed diagnostic codes; never exception messages or locals."""
    if isinstance(error,AdminError):return str(error)
    known={'CONNECTION_UNVERIFIED','BRIDGE_UNAVAILABLE','BRIDGE_CONFIG','CONFIG_BUSY',
           'TERMINAL_BUSY','CREDENTIAL_MISSING','ACCOUNT_NOT_FOUND','CONFIG_CLOSED',
           'ACCOUNT_BUSY','ACCOUNT_UNRESOLVED','EXPOSURE_UNVERIFIED','TERMINAL_NOT_READY',
           'TERMINAL_STOPPED','TERMINAL_START_UNCONFIRMED','TERMINAL_IDENTITY_UNVERIFIED',
           'TERMINAL_NOT_REGISTERED','STARTUP_WAIT_INVALID','TERMINAL_CONTROL_UNCONFIRMED',
           'TERMINAL_CONTROL','TERMINAL_DISABLED','TERMINAL_STOP_UNCONFIRMED','BOOT_ID_UNAVAILABLE','TERMINAL_POLICY_INVALID'}
    code=getattr(error,'code',None)
    if isinstance(code,str) and code in known:return code
    for kind,code in ((PermissionError,'RUNTIME_PERMISSION_DENIED'),
                      (FileNotFoundError,'RUNTIME_FILE_MISSING'),
                      (UnicodeDecodeError,'CREDENTIAL_ENCODING_INVALID')):
        if isinstance(error,kind):return code
    return 'ACCOUNT_OPERATION_FAILED'

def require(ok,code):
    if not ok: raise AdminError(code)

def read_json(path):
    require(not path.is_symlink(),'SYMLINK_REJECTED')
    return json.loads(path.read_text())

def validate(p,role):
    require(role in ROLES and p.get('role')==role and p.get('alias')==role.upper(),'PROFILE_ROLE')
    require(p.get('schema_version')==1,'PROFILE_VERSION')
    require(isinstance(p.get('login'),str) and p['login'].isdigit() and int(p['login'])>0,'PROFILE_LOGIN')
    require(isinstance(p.get('server'),str) and 0<len(p['server'])<=128 and not any(c in p['server'] for c in '\r\n\x00'),'PROFILE_SERVER')
    require(type(p.get('enabled')) is bool and type(p.get('dry_run')) is bool,'PROFILE_SWITCH')
    require(p['dry_run'] is True and p.get('authentication')=='MASTER','RC91_SAFETY')
    require(p.get('terminal_id')==role.upper() and p.get('terminal')=='C:\\LinuxMT5\\'+role.upper()+'\\terminal64.exe','PROFILE_TERMINAL')
    require(p.get('password_env')=='MT5_'+role.upper()+'_PASSWORD','PROFILE_PASSWORD_ENV')
    require(p.get('credential_id')=='mt5-'+role+'-password','PROFILE_CREDENTIAL_ID')
    return p

def profile(role):
    require(role in ROLES,'UNKNOWN_ROLE')
    return validate(read_json(BASE/'accounts'/f'{role}.json'),role)

def identity(p):return {'login':p['login'],'server':p['server']}

def permitted(p):
    policy=read_json(BASE/'policy.json')
    require(policy.get('order_execution_authorized') is False,'ORDERS_NOT_AUTHORIZED')
    allowed=policy.get('authorized_demo_identities',{}).get(p['role'],[])
    if isinstance(allowed,dict):allowed=[allowed]
    require(isinstance(allowed,list) and identity(p) in allowed,'DEMO_CONNECTION_NOT_AUTHORIZED')

def match_bridge(p,data):
    a=data.get('accounts',{}).get(p['alias'])
    require(a is not None,'BRIDGE_ACCOUNT_MISSING')
    expected={**identity(p),'password_env':p['password_env'],'dry_run':True,'terminal':p['terminal'] if p['enabled'] else None}
    require(all(a.get(k)==v for k,v in expected.items()),'PROFILE_BRIDGE_MISMATCH')
    # Legacy root profile seeds the offset; explicit Time Manager metadata is authoritative.
    if 'time_manager' not in a:
        require(a.get('tick_offset_minutes',0)==p.get('tick_offset_minutes',0),'PROFILE_BRIDGE_OFFSET_MISMATCH')
    return a

def bridge_entry(p):
    return {'tick_offset_minutes':p.get('tick_offset_minutes',0),**identity(p),'password_env':p['password_env'],'dry_run':True,'terminal':p['terminal'] if p['enabled'] else None}


GRANT_DIRECTORY=Path('/run/linux-mt5-profile-control')
GRANT_OWNER=0


def grant_digest(p):
    import hashlib
    fields=('role','alias','book_id','login','server','terminal','credential_binding')
    return hashlib.sha256(json.dumps([p[k] for k in fields],sort_keys=True).encode()).hexdigest()


def broker_authorized(host):
    """Boot-scoped profile permission. Global and observer transports remain protected."""
    try:
        role=host['role']
        require(role in ROLES and host['enabled'] is True and host['dry_run'] is True
                and host['credential_binding']==identity(host) and host['book_id'],'PROFILE_BINDING_CHANGED')
        path=GRANT_DIRECTORY/(role+'.grant')
        return (not GRANT_DIRECTORY.is_symlink() and GRANT_DIRECTORY.stat().st_uid==GRANT_OWNER
                and GRANT_DIRECTORY.stat().st_mode & 0o777==0o755
                and not path.is_symlink() and path.is_file() and path.stat().st_uid==GRANT_OWNER
                and path.stat().st_mode & 0o777==0o644 and path.read_text()==grant_digest(host))
    except (OSError,ValueError,TypeError,KeyError,AdminError):
        return False
