"""Private editable account catalogue and explicit host role selection."""
import getpass
import json
import os
from pathlib import Path
import re
import subprocess
import time
import tempfile

from profiles import BASE, HOME, ROLES, identity, read_json, require, validate, AdminError

BOOK = BASE / 'account-book'
FIELDS = ('Name', 'Type', 'Server', 'Login', 'Password', 'Role')
ROLE_NAMES = {'prop': 'Prop', 'personal': 'Personal', 'reserve': 'Reserve'}


def parse(text):
    """Read exactly one account; password is always obtained via a hidden prompt."""
    values = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(':')
        key = key.strip()
        require(sep and key in FIELDS and key not in values, 'INVALID_ACCOUNT_FILE')
        values[key] = value.strip()
    require(set(values) in (set(FIELDS), set(FIELDS)-{'Role'}), 'INVALID_ACCOUNT_FILE')
    values.setdefault('Role','Reserve')
    internal = values['Server'].casefold() == 'mt5-linux'
    require(values['Password'] in (('[internal]',) if internal else ('', '[encrypted]')),
            'PASSWORD_MUST_BE_ENTERED_INTERACTIVELY')
    require(all(0 < len(values[k]) <= 128 and not any(ord(ch) < 32 for ch in values[k])
                for k in ('Name', 'Type', 'Server')), 'INVALID_ACCOUNT_METADATA')
    require(bool(re.fullmatch('[0-9]{1,20}', values['Login'])) and int(values['Login']) > 0,
            'INVALID_LOGIN')
    values['Login'] = str(int(values['Login']))
    role = values['Role'].lower()
    require(role in ROLE_NAMES, 'INVALID_CATALOGUE_ROLE')
    values['Role'] = ROLE_NAMES[role]
    return values


def format_record(values):
    return ''.join(f'{key:<9}: {values[key]}\n' for key in FIELDS)


def directory():
    BOOK.mkdir(mode=0o700, exist_ok=True)
    require(not BOOK.is_symlink() and BOOK.stat().st_uid == 0
            and BOOK.stat().st_mode & 0o777 == 0o700, 'UNSAFE_ACCOUNT_BOOK')
    secrets = BOOK/'secrets'
    secrets.mkdir(mode=0o700,exist_ok=True)
    require(not secrets.is_symlink() and secrets.stat().st_uid==0
            and secrets.stat().st_mode & 0o777==0o700,'UNSAFE_ACCOUNT_BOOK')


def path_for(number):
    require(bool(re.fullmatch('[1-9][0-9]{0,8}', str(number))), 'INVALID_ACCOUNT_NUMBER')
    return BOOK / ('account-' + str(number) + '.txt')


def private_read(path, binary=False):
    require(not path.is_symlink() and path.is_file() and path.stat().st_uid == 0
            and path.stat().st_mode & 0o777 == 0o600, 'UNSAFE_ACCOUNT_FILE')
    return path.read_bytes() if binary else path.read_text()


def records():
    result = {}
    seen = set()
    for path in sorted(BOOK.glob('account-*.txt')):
        number = path.stem.removeprefix('account-')
        require(path == path_for(number), 'INVALID_ACCOUNT_NUMBER')
        value = parse(private_read(path))
        key = value['Login'], value['Server'].casefold()
        require(key not in seen, 'DUPLICATE_CATALOGUE_IDENTITY')
        seen.add(key)
        result[number] = value
    return result


def metadata(value):
    return dict(login=value['Login'], server=value['Server'])


def binding_path(number):
    return BOOK / 'secrets' / ('account-' + str(number) + '.binding.json')


def cipher_path(number):
    return BOOK / 'secrets' / ('account-' + str(number) + '.cred')


def credential_name(number):
    return 'mt5-book-' + str(number)


def capture_password(number, value, admin):
    require(value['Server'].casefold() != 'mt5-linux','INTERNAL_ACCOUNT_NO_CREDENTIAL')
    password = getpass.getpass('MASTER password: ')
    require(password == getpass.getpass('Confirm MASTER password: '), 'PASSWORD_CONFIRMATION_MISMATCH')
    ciphertext = admin.encrypt({'credential_id': credential_name(number)}, password)
    admin.atomic(cipher_path(number), ciphertext, 0o600, 0)
    admin.atomic(binding_path(number), (json.dumps(metadata(value))+'\n').encode(), 0o600, 0)


def role_cipher(number, value, role, admin):
    # The editable identity may have changed; never reuse an old password for it.
    if not binding_path(number).exists() or json.loads(private_read(binding_path(number))) != metadata(value):
        capture_password(number, value, admin)
    ciphertext = private_read(cipher_path(number), binary=True)
    opened = subprocess.run(['systemd-creds','decrypt','--name='+credential_name(number),'-','-'],
                            input=ciphertext, capture_output=True, env=admin.SAFE_ENV)
    require(opened.returncode == 0 and bool(opened.stdout), 'CATALOGUE_CREDENTIAL_UNAVAILABLE')
    return admin.encrypt({'credential_id':'mt5-'+role+'-password'}, opened.stdout.decode('utf-8'))


def add(admin, role=None):
    existing = records()
    value = {'Name':input('Name: '), 'Type':input('Type [Forex Hedged USD]: ') or 'Forex Hedged USD',
             'Server':input('Server [MetaQuotes-Demo]: ') or 'MetaQuotes-Demo',
             'Login':input('Login: '), 'Password':'', 'Role':role or input('Role [Prop/Personal/Reserve]: ')}
    value = parse(format_record(value))
    require(all((v['Login'], v['Server'].casefold()) != (value['Login'], value['Server'].casefold())
                for v in existing.values()), 'DUPLICATE_CATALOGUE_IDENTITY')
    number = next_number(existing)
    capture_password(number, value, admin)
    value['Password'] = '[encrypted]'
    admin.atomic(path_for(number), format_record(value).encode(), 0o600, 0)
    print(f'Account {number} saved; broker verification pending selection.', flush=True)
    return number



def next_number(existing):
    retired = [p.stem.removeprefix('retired-account-') for p in BOOK.glob('retired-account-*.txt')]
    require(all(re.fullmatch('[1-9][0-9]{0,8}', n) for n in retired), 'INVALID_ACCOUNT_NUMBER')
    # A failed encryption/registration can leave an orphan ciphertext; never reuse it.
    reserved = [m.group(1) for p in (BOOK/'secrets').glob('account-*')
                if (m := re.fullmatch(r'account-([1-9][0-9]{0,8})\.(?:cred|binding\.json)',p.name))]
    number = str(max([int(n) for n in (*existing, *retired, *reserved)],default=0)+1)
    path_for(number)
    return number


def active_roles(items, admin):
    roles = {}
    for role in ROLES:
        require(not (BOOK / ('selection-'+role+'.json')).exists(), 'ACCOUNT_SELECTION_REVIEW_REQUIRED')
        if not (BASE/'accounts'/f'{role}.json').exists():
            continue
        p = admin.profile(role)
        number = p.get('book_id')
        require(number in items and identity(p)==metadata(items[number]), 'ACCOUNT_SELECTION_REVIEW_REQUIRED')
        require(number not in roles, 'ACCOUNT_SELECTION_REVIEW_REQUIRED')
        roles[number] = role
    return roles


def reference(items, roles, ref):
    kind, sep, term = ref.partition(':')
    if not sep:
        term = ref
        kinds = ('id','name','login','role')
    else:
        require(kind in ('id','name','login','role'), 'INVALID_ACCOUNT_REFERENCE')
        kinds = (kind,)
    require(bool(term),'INVALID_ACCOUNT_REFERENCE')
    matches = set()
    for number,value in items.items():
        fields = {'id':number,'name':value['Name'],'login':value['Login'],'role':roles.get(number,'')}
        if any(fields[k].casefold()==term.casefold() for k in kinds):
            matches.add(number)
    require(matches,'ACCOUNT_NOT_FOUND')
    require(len(matches)==1,'ACCOUNT_REFERENCE_AMBIGUOUS')
    return matches.pop()


def public_record(number, value, roles):
    return dict(number=number, **{k:v for k,v in value.items() if k != 'Password'},
                active_role=roles.get(number), currency=None, verified=False)


def form(admin, value):
    # The temporary form contains metadata only. Password entry is hidden and
    # never included in the editor, argv or persisted plaintext.
    with tempfile.TemporaryDirectory(dir=BOOK) as tmp:
        path = Path(tmp)/'account.txt'
        admin.atomic(path,format_record(value).encode(),0o600,0)
        with open('/dev/tty','r+b',buffering=0) as tty:
            result = subprocess.run(['/usr/bin/nano','--ignorercfiles','--restricted',str(path)],
                                    stdin=tty,stdout=tty,stderr=tty,
                                    env=dict(admin.SAFE_ENV,TERM=os.environ.get('TERM','xterm')))
        require(result.returncode==0,'NANO_INPUT_CANCELLED')
        return parse(private_read(path))


def add_form(admin):
    existing = records()
    value = form(admin,dict(Name='',Type='Forex Hedged USD',Server='',Login='',Password='',Role='Reserve'))
    require(all((v['Login'],v['Server'].casefold())!=(value['Login'],value['Server'].casefold())
                for v in existing.values()),'DUPLICATE_CATALOGUE_IDENTITY')
    number = next_number(existing)
    capture_password(number,value,admin)
    value['Password']='[encrypted]'
    admin.atomic(path_for(number),format_record(value).encode(),0o600,0)
    return {'number':number,'verified':False,'balance':None}


def change_unselected(admin, number, value, items, roles, action):
    # No selected/historical/model-referenced identity can be retired or
    # rebound. A display-name edit alone cannot change an active binding.
    if action!='edit':
        require(number not in roles,'ACTIVE_ACCOUNT_PROTECTED')
    from model_book import referenced
    model_ref=referenced(number)
    from catalogue_v2 import referenced as slot_ref
    slot_protected=slot_ref(number)
    policy=read_json(BASE/'policy.json')
    historical=False
    for permitted_ids in policy.get('authorized_demo_identities',{}).values():
        if isinstance(permitted_ids,dict): permitted_ids=[permitted_ids]
        historical=historical or metadata(value) in permitted_ids
    if action=='edit':
        updated = form(admin,value)
        require(all(n==number or (v['Login'],v['Server'].casefold())!=(updated['Login'],updated['Server'].casefold())
                    for n,v in items.items()),'DUPLICATE_CATALOGUE_IDENTITY')
        # Identity edits are intentionally rejected: the old credential could
        # otherwise be associated with an unresolved historical receipt.
        require(metadata(updated)==metadata(value),'ACCOUNT_IDENTITY_IMMUTABLE_ADD_NEW')
        protected=number in roles or model_ref or historical or slot_protected
        if protected:
            require(all(updated[k]==value[k] for k in ('Type','Role')),
                    'PROTECTED_ACCOUNT_NAME_ONLY')
        updated['Password']=value['Password']
        admin.atomic(path_for(number),format_record(updated).encode(),0o600,0)
        return {'number':number,'edited':True,'identity_changed':False,
                'active_role':roles.get(number),'verified':False}
    require(not slot_protected,'ACCOUNT_REFERENCED_BY_SLOT')
    require(not model_ref,'ACCOUNT_REFERENCED_BY_MODEL')
    require(not historical,'HISTORICAL_ACCOUNT_PROTECTED')
    require(input('Retire unselected account [yes/NO]: ')=='yes','CONFIRMATION_REQUIRED')
    retire(number)
    return {'number':number,'retired':True,'credential_retained_encrypted':value['Password']=='[encrypted]'}


def retire(number):
    # Retain ID and metadata for audit; never reuse IDs or resurrect credentials.
    retired=BOOK/('retired-account-'+number+'.txt')
    require(not retired.exists() and not retired.is_symlink(),'ACCOUNT_REVIEW_REQUIRED')
    os.rename(path_for(number),retired)
    fd=os.open(BOOK,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


INITIAL_ROLES = ('prop','personal')
INITIAL_FIELDS = ('Name', 'Server', 'Login', 'Password')
INITIAL_TEMPLATE = ''.join(f'{key:<9}: ""\n' for key in INITIAL_FIELDS)


def parse_initial(text, role):
    """Parse the transient Nano form; no password is copied to the catalogue."""
    require(role in ROLES, 'UNKNOWN_ROLE')
    values = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(':')
        key, value = key.strip(), value.strip()
        require(sep and key in INITIAL_FIELDS and key not in values, 'INVALID_ACCOUNT_FILE')
        if value.startswith('"') and value.endswith('"') and len(value) >= 2:
            value = value[1:-1]
        values[key] = value
    require(set(values)==set(INITIAL_FIELDS), 'INVALID_ACCOUNT_FILE')
    password = values.pop('Password')
    require(0 < len(password) <= 1024 and not any(c in password for c in '\x00\r\n'),
            'INVALID_PASSWORD_INPUT')
    data = parse(format_record(dict(values, Type='Forex Hedged USD', Password='[encrypted]',
                                   Role=ROLE_NAMES[role])))
    # Reject surrogate escapes or unencodable strings before installation.
    password.encode('utf-8')
    return data, password


def initial_directory(path):
    path = Path(path)
    require(path.parent == Path('/run') and path.name.startswith('linux-mt5-input.')
            and not path.is_symlink() and path.is_dir() and path.stat().st_uid == 0
            and path.stat().st_mode & 0o777 == 0o700, 'UNSAFE_INITIAL_INPUT_DIRECTORY')
    return path


def prepare_initial(path, admin):
    """Collect both initial accounts on the real TTY and encrypt immediately."""
    path = initial_directory(path)
    prepared = {}
    with open('/dev/tty', 'r+b', buffering=0) as tty:
        for index, role in enumerate(INITIAL_ROLES, 1):
            # Fixed catalogue numbers for the initial two roles.
            number = str(index)
            form = path / (role.upper()+'.txt')
            admin.atomic(form, INITIAL_TEMPLATE.encode('utf-8'), 0o600, 0)
            try:
                while True:
                    print(f'Edit {role.upper()} account; Ctrl+X, Y, Enter to save.', flush=True)
                    env = dict(admin.SAFE_ENV, TERM=os.environ.get('TERM','xterm'), LC_ALL='C.UTF-8')
                    result = subprocess.run(['/usr/bin/nano','--ignorercfiles','--restricted',str(form)],
                                            stdin=tty, stdout=tty, stderr=tty, env=env)
                    require(result.returncode == 0, 'NANO_INPUT_CANCELLED')
                    try:
                        data, password = parse_initial(private_read(form, binary=True).decode('utf-8'),role)
                        require(all(metadata(value)!=metadata(data) and
                                    (value['Login'],value['Server'].casefold())!=(data['Login'],data['Server'].casefold())
                                    for value in prepared.values()), 'DUPLICATE_CATALOGUE_IDENTITY')
                    except (AdminError, UnicodeError):
                        print(f'{role.upper()}: invalid or incomplete fields; correct the form.', flush=True)
                        continue
                    ciphertext = admin.encrypt({'credential_id':credential_name(number)},password)
                    del password
                    admin.atomic(path/(number+'.cred'),ciphertext,0o600,0)
                    prepared[number] = data
                    break
            finally:
                form.unlink(missing_ok=True)
    admin.atomic(path/'initial.json',(json.dumps(prepared)+'\n').encode(),0o600,0)
    return {'prepared':len(prepared),'trading_authorized':False}


def import_initial(path, admin):
    """Import the two pre-encrypted records without prompting or changing identities."""
    path = initial_directory(path)
    prepared = json.loads(private_read(path/'initial.json'))
    require(isinstance(prepared,dict) and set(prepared)=={'1','2'},'INVALID_INITIAL_ACCOUNTS')
    current = records()
    require(set(current)<=set(prepared),'EXISTING_ACCOUNT_REVIEW_REQUIRED')
    checked = {}
    for index, role in enumerate(INITIAL_ROLES,1):
        number = str(index)
        value = parse(format_record(prepared[number]))
        require(value['Role']==ROLE_NAMES[role] and value['Password']=='[encrypted]','INVALID_INITIAL_ACCOUNTS')
        proposed = new_profile(number,value,role)
        if number in current:
            require(metadata(current[number])==metadata(value),'EXISTING_ACCOUNT_REVIEW_REQUIRED')
        if (BASE/'accounts'/f'{role}.json').exists():
            require(identity(admin.profile(role))==identity(proposed),'EXISTING_ACCOUNT_REVIEW_REQUIRED')
        ciphertext = private_read(path/(number+'.cred'), binary=True)
        require(bool(ciphertext),'CATALOGUE_CREDENTIAL_UNAVAILABLE')
        # Interrupted import may retain one of the files. Never overwrite a
        # different protected credential or binding even before role assignment.
        if cipher_path(number).exists() or cipher_path(number).is_symlink():
            require(private_read(cipher_path(number),binary=True)==ciphertext,
                    'INITIAL_ACCOUNT_INPUT_CHANGED')
        if binding_path(number).exists() or binding_path(number).is_symlink():
            require(json.loads(private_read(binding_path(number)))==metadata(value),
                    'INITIAL_ACCOUNT_INPUT_CHANGED')
        checked[number] = (value,ciphertext)
    require((checked['1'][0]['Login'],checked['1'][0]['Server'].casefold()) !=
            (checked['2'][0]['Login'],checked['2'][0]['Server'].casefold()),'DUPLICATE_CATALOGUE_IDENTITY')
    for number,(value,ciphertext) in checked.items():
        admin.atomic(cipher_path(number),ciphertext,0o600,0)
        admin.atomic(binding_path(number),(json.dumps(metadata(value))+'\n').encode(),0o600,0)
        admin.atomic(path_for(number),format_record(value).encode(),0o600,0)

def runtime(admin, *args):
    uid = os.stat(HOME).st_uid
    command = ['/usr/sbin/runuser','-u','linux-mt5','--','/usr/bin/env',
               'HOME='+str(HOME), 'XDG_RUNTIME_DIR=/run/user/'+str(uid),
               'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/'+str(uid)+'/bus',
               'DISPLAY=:97', 'XAUTHORITY='+str(HOME/'.config/linux-mt5/Xauthority'),
               'WINEPREFIX='+str(HOME/'.local/share/linux-mt5/wine'),
               'LINUX_MT5_BRIDGE_CONFIG='+str(HOME/'.config/linux-mt5/bridge.json'),
               'LINUX_MT5_HOME='+str(HOME/'.local/state/linux-mt5'),
               'WINEDLLOVERRIDES=mscoree,mshtml=', *args]
    return subprocess.run(command, cwd=HOME, env=admin.SAFE_ENV, text=True, capture_output=True, timeout=540)


def user_unit(admin, *args):
    result = runtime(admin, '/usr/bin/systemctl','--user',*args)
    require(result.returncode == 0, 'USER_UNIT_OPERATION_FAILED')


def trade(admin, *args):
    result = runtime(admin, str(HOME/'.local/bin/trade'), '--backend','mt5',*args)
    value = admin.decoded(result)
    require(value.get('ok') is True, 'RUNTIME_COMMAND_FAILED')
    return value['data']


def new_profile(number, value, role):
    return validate(dict(schema_version=1, role=role, alias=role.upper(), **metadata(value),
                         enabled=True, dry_run=True, authentication='MASTER', terminal_id=role.upper(),
                         terminal='C:\\LinuxMT5\\'+role.upper()+'\\terminal64.exe',
                         password_env='MT5_'+role.upper()+'_PASSWORD',
                         credential_id='mt5-'+role+'-password', tick_offset_minutes=120,
                         book_id=number, credential_binding=metadata(value), master_access_verified=False),role)


def allow_identity(admin, profile):
    policy = read_json(BASE/'policy.json')
    require(policy.get('order_execution_authorized') is False, 'ORDERS_NOT_AUTHORIZED')
    allowed = policy.setdefault('authorized_demo_identities', {}).setdefault(profile['role'], [])
    if isinstance(allowed, dict):
        allowed = [allowed]
        policy['authorized_demo_identities'][profile['role']] = allowed
    require(isinstance(allowed,list), 'INVALID_DEMO_POLICY')
    if identity(profile) not in allowed:
        allowed.append(identity(profile))
        admin.atomic(BASE/'policy.json', (json.dumps(policy,indent=2)+'\n').encode())


CONNECTION_RETRY_CODES = frozenset({
    'CONNECTION_UNVERIFIED', 'BRIDGE_UNAVAILABLE', 'TERMINAL_NOT_READY', 'TERMINAL_BUSY',
    'MT5_CONNECT', 'MT5_CALL_UNCONFIRMED', 'TERMINAL_OFFLINE', 'NO_ACCOUNT',
})


def verified_status(admin, role):
    # A newly installed terminal can be managed before its first authenticated
    # broker connection. Retry reads only, without restarting Wine/terminal,
    # rewriting receipts, or treating a timeout as success. Each credential
    # operation also has its existing systemd timeout.
    deadline = time.monotonic() + 180
    for attempt in range(1,9):
        try:
            result = admin.credential_operation(role,'status')
            observed = result.get('observed',{})
            require(result.get('ok') is True and observed.get('connected') is True and observed.get('verified') is True
                    and result.get('trading_authorized') is False and type(observed.get('trade_mode')) is int and observed['trade_mode'] in (0,1,2),
                    'CONNECTION_UNVERIFIED')
            return observed
        except AdminError as error:
            remaining = deadline - time.monotonic()
            if attempt == 8 or remaining <= 0 or str(error) not in CONNECTION_RETRY_CODES:
                print(f'{role.upper()} connection verification failed: {error}',flush=True)
                raise
            delay = min(5 * attempt, 20, remaining)
            print(f'{role.upper()} connection pending ({str(error)}); attempt {attempt}/8; retry in {delay:.1f}s.',flush=True)
            time.sleep(delay)
            if time.monotonic() >= deadline:
                print(f'{role.upper()} connection verification deadline expired.',flush=True)
                raise


def configure_startup_policy(admin, role):
    """Retry only the pre-mutation terminal lock rejection for lifecycle intent.

    The CLI configure operation acquires coordinated_lock before changing either
    desired-state flag. Never retry a start, stop, account switch or order here.
    """
    for flag in ('autostart', 'recovery'):
        for attempt in range(1, 9):
            try:
                trade(admin, 'mt5', 'terminal', flag, role.upper(), 'on')
                break
            except AdminError as error:
                if str(error) != 'TERMINAL_BUSY' or attempt == 8:
                    raise
                print(f'{role.upper()} {flag} policy lock busy; retry {attempt}/7.', flush=True)
                time.sleep(attempt)

def select(admin, number, role):
    require(role in ROLES, 'UNKNOWN_ROLE')
    value = records().get(str(number))
    require(value is not None, 'ACCOUNT_NUMBER_NOT_FOUND')
    require(value['Server'].casefold()!='mt5-linux','INTERNAL_ACCOUNT_CANNOT_BIND_BROKER')
    proposed = new_profile(str(number),value,role)
    for peer in ROLES:
        if peer != role and (BASE/'accounts'/f'{peer}.json').exists():
            require(identity(admin.profile(peer)) != identity(proposed), 'ACCOUNT_ALREADY_SELECTED')
    ppath = BASE/'accounts'/f'{role}.json'
    old = admin.profile(role) if ppath.exists() else None
    changed = old is not None and identity(old) != identity(proposed)
    if old is None or changed:
        from catalogue_v2 import referenced
        require(not referenced(number) and (old is None or not referenced(old.get('book_id'))),
                'ACCOUNT_REFERENCED_BY_SLOT')
    require(old is None or old['enabled'], 'ACCOUNT_DISABLED')
    pending = BOOK / ('selection-'+role+'.json')
    require(not pending.exists(), 'ACCOUNT_SELECTION_REVIEW_REQUIRED')
    # Authenticate and check old exposure before changing either identity field.
    # This operation does not send an order and does not rely on quote freshness.
    encrypted = role_cipher(number,value,role,admin)
    if changed:
        require(input('Confirm all manual/external writers paused for this role [yes/NO]: ') == 'yes',
                'WRITER_COORDINATION_REQUIRED')
        for writer in ('monitor','paper','pair-watch'):
            state = runtime(admin,'/usr/bin/systemctl','--user','show','-p','ActiveState','--value',
                            'linux-mt5-'+writer+'.service')
            require(state.returncode == 0 and state.stdout.strip() == 'inactive', 'LOCAL_WRITER_ACTIVE')
        exposure=admin.credential_operation(role,'exposure').get('exposure',{})
        require(exposure.get('positions')==0 and exposure.get('orders')==0,'ACCOUNT_BUSY')
        admin.atomic(pending,(json.dumps({'old':identity(old),'new':identity(proposed),'number':number})+'\n').encode(),0o600,0)
        if admin.active(role):
            admin.systemctl('stop',role)
        admin.systemctl('disable',role)
        allow_identity(admin,proposed)
        # Compound change under old authenticated credential; BrokerAccounts.edit
        # rechecks exposure and local unresolved requests/reservations.
        admin.credential_operation(role,'select-identity',proposed['login'],proposed['server'])
    else:
        allow_identity(admin,proposed)
    # Preserve all explicit role settings (including offset zero and time policy).
    profile = proposed if old is None else dict(old,**metadata(value),book_id=str(number),
                                               credential_binding=metadata(value),master_access_verified=False)
    admin.atomic(BASE/'credentials'/f'{role}.cred',encrypted,0o600,0)
    admin.save(profile)
    admin.local('create',role)
    if pending.exists():
        pending.unlink()
    # Existing terminal remains managed; initial startup uses only the fixed
    # credential-backed user unit, not an unrestricted Wine/CLI launch.
    if not admin.active(role):
        user_unit(admin,'start','linux-mt5-terminal@'+role.upper()+'.service')
        observed = verified_status(admin,role)
        admin.systemctl('reset-failed',role)
        admin.systemctl('enable',role)
        admin.systemctl('start',role)
    else:
        observed = verified_status(admin,role)
        admin.systemctl('restart',role)
    from rpc_client import call
    live = call(role,'status')
    require(live.get('ok') is True and live.get('stale') is False
            and live.get('observed',{}).get('verified') is True
            and live['observed'].get('login') == observed['login']
            and live['observed'].get('server') == observed['server']
            and live.get('trading_authorized') is False, 'CONNECTION_UNVERIFIED')
    profile['master_access_verified'] = True
    admin.save(profile)
    configure_startup_policy(admin,role)
    user_unit(admin,'enable','linux-mt5-terminal@'+role.upper()+'.service')
    user_unit(admin,'enable','--now','linux-mt5-watchdog@'+role.upper()+'.timer')
    print(f"Account {number} registered and verified ({role.upper()}, login {profile['login']}). "
          f"Balance: {live['observed']['balance']} {live['observed']['currency']}", flush=True)
    return {'number':str(number),'role':role,'balance':live['observed']['balance'],
            'currency':live['observed']['currency'],'verified':True,'trading_authorized':False}


def run(args, admin):
    if args.book_action == 'prepare-initial':
        return prepare_initial(args.directory,admin)
    directory()
    initial = args.book_action in ('install-initial','resume-initial')
    if args.book_action == 'install-initial':
        import_initial(args.directory,admin)
    if args.book_action in ('resume-initial','verify-initial'):
        # Only the original two prepared records may be resumed. Check both
        # encrypted bindings before touching either role; no late prompts.
        items = records()
        require(set(items)=={'1','2'},'INVALID_INITIAL_ACCOUNTS')
        original = None
        if getattr(args,'directory',None) is not None:
            original = initial_directory(args.directory)
            prepared = json.loads(private_read(original/'initial.json'))
            require(isinstance(prepared,dict) and set(prepared)=={'1','2'},'INVALID_INITIAL_ACCOUNTS')
        for index,role in enumerate(INITIAL_ROLES,1):
            number = str(index)
            value = items[number]
            require(value['Role']==ROLE_NAMES[role] and value['Password']=='[encrypted]',
                    'INVALID_INITIAL_ACCOUNTS')
            require(json.loads(private_read(binding_path(number)))==metadata(value)
                    and bool(private_read(cipher_path(number),binary=True)),
                    'CATALOGUE_CREDENTIAL_UNAVAILABLE')
            if original is not None:
                staged = parse(format_record(prepared[number]))
                require(staged==value and private_read(original/(number+'.cred'),binary=True)==private_read(cipher_path(number),binary=True),
                        'INITIAL_ACCOUNT_INPUT_CHANGED')
            if (BASE/'accounts'/f'{role}.json').exists():
                p = admin.profile(role)
                require(p.get('book_id')==number and identity(p)==metadata(value),
                        'ACCOUNT_SELECTION_REVIEW_REQUIRED')
                if original is not None:
                    require(p.get('dry_run') is True and p.get('enabled') is True,
                            'INITIAL_ACCOUNT_SAFETY_UNVERIFIED')
            elif args.book_action == 'verify-initial':
                require(False,'ACCOUNT_NOT_FOUND')
        if args.book_action == 'verify-initial':
            require(original is not None,'INVALID_INITIAL_ACCOUNTS')
            return {'verified_initial_bindings':True,'trading_authorized':False}
    if args.book_action == 'list-v2':
        items=records(); roles=active_roles(items,admin)
        return {'accounts':[public_record(n,v,roles) for n,v in sorted(items.items(),key=lambda x:int(x[0]))]}
    if args.book_action == 'list':
        return {'accounts':[dict(number=n,**{k:v for k,v in value.items() if k != 'Password'})
                            for n,value in records().items()]}
    if args.book_action in ('resolve','edit','remove','select-ref'):
        items=records()
        roles=active_roles(items,admin)
        number=reference(items,roles,args.reference)
        if args.book_action=='resolve':
            return {'account':public_record(number,items[number],roles)}
        if args.book_action=='select-ref':
            return select(admin,number,args.role)
        return change_unselected(admin,number,items[number],items,roles,args.book_action)
    if args.book_action=='add-form':
        return add_form(admin)
    if args.book_action == 'add':
        return {'number':add(admin),'verified':False}
    if args.book_action == 'password':
        value = records().get(args.number)
        require(value is not None, 'ACCOUNT_NUMBER_NOT_FOUND')
        capture_password(args.number,value,admin)
        return {'number':args.number,'credential_updated':True,'verified':False}
    if args.book_action == 'select':
        return select(admin,args.number,args.role)
    require(args.book_action == 'setup' or initial,'UNKNOWN_BOOK_ACTION')
    results = []
    for role in ('prop','personal'):
        items = records()
        if (BASE/'accounts'/f'{role}.json').exists():
            profile = admin.profile(role)
            number = profile.get('book_id')
            require(number in items and identity(profile)==metadata(items[number]),'ACCOUNT_SELECTION_REVIEW_REQUIRED')
        else:
            choices = [n for n,v in items.items() if v['Role'].lower()==role]
            if initial:
                require(len(choices)==1,'INVALID_INITIAL_ACCOUNTS')
                number = choices[0]
            elif choices:
                print(f'{role.upper()} saved accounts: '+', '.join(choices),flush=True)
                number = input('Account number (Enter to add): ').strip() or add(admin,role)
            else:
                print(f'Configure {role.upper()} account',flush=True)
                number = add(admin,role)
        # Re-running setup should not rotate working credentials or restart a peer.
        if (BASE/'accounts'/f'{role}.json').exists() and admin.active(role):
            from rpc_client import call
            live=call(role,'status')
            if (live.get('ok') is True and live.get('stale') is False
                    and live.get('trading_authorized') is False
                    and live.get('observed',{}).get('verified') is True
                    and live['observed'].get('connected') is True
                    and type(live['observed'].get('trade_mode')) is int and live['observed']['trade_mode'] in (0,1,2)
                    and live['observed'].get('dry_run') is True):
                observed=live['observed']
                require(str(observed.get('login'))==items[number]['Login'] and observed.get('server')==items[number]['Server'],
                        'CONNECTION_UNVERIFIED')
                profile=admin.profile(role)
                if profile.get('master_access_verified') is not True:
                    profile['master_access_verified']=True
                    admin.save(profile)
                configure_startup_policy(admin,role)
                user_unit(admin,'enable','linux-mt5-terminal@'+role.upper()+'.service')
                user_unit(admin,'enable','--now','linux-mt5-watchdog@'+role.upper()+'.timer')
                print(f"Account {number} verified. Balance: {observed['balance']} {observed['currency']}")
                results.append({'number':number,'role':role,'balance':observed['balance'],'currency':observed['currency'],'verified':True,'trading_authorized':False})
                continue
        print(f'{role.upper()}: activating account {number} and verifying broker connection.',flush=True)
        results.append(select(admin,number,role))
    return {'accounts':results,'trading_authorized':False}
