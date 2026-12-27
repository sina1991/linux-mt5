"""Role-free catalogue and durable planning slots. No runtime switches or orders.

Invoked only by manager under its existing root config lock. Legacy account
records and credentials remain authoritative; local balances are not broker data.
"""
import json
import re
import secrets
from decimal import Decimal, InvalidOperation

import account_book as book
import profile_plan
import model_book
from profiles import require, read_json

SERVER = 'mt5-linux'
PROFILES = ('blue', 'yellow')
SIDES = ('prop', 'personal')
MAX_BODY = 16384


def state_path():
    return book.BOOK / 'dashboard-v2.json'


def slot_key(profile, phase, side):
    require(profile in PROFILES and type(phase) is int and phase in (1, 2, 3)
            and side in SIDES, 'INVALID_SLOT')
    return f'{profile}:{phase}:{side}'


def load():
    path = state_path()
    if not path.exists() and not path.is_symlink():
        return dict(schema_version=1, revision=0, internal={}, slots={})
    state = json.loads(book.private_read(path))
    require(isinstance(state, dict) and set(state) == {'schema_version','revision','internal','slots'}
            and state['schema_version'] == 1 and type(state['revision']) is int
            and state['revision'] >= 0 and isinstance(state['internal'], dict)
            and isinstance(state['slots'], dict), 'CATALOGUE_REVIEW_REQUIRED')
    seen = set()
    for key, slot in state['slots'].items():
        require(key in {slot_key(p,n,s) for p in PROFILES for n in (1,2,3) for s in SIDES}
                and isinstance(slot, dict) and set(slot) == {'number','locked'}
                and isinstance(slot['number'],str) and type(slot['locked']) is bool
                and slot['number'] not in seen, 'CATALOGUE_REVIEW_REQUIRED')
        if not re.fullmatch(r'local:[0-9]{12}',slot['number']):
            book.path_for(slot['number'])
        seen.add(slot['number'])
    for login, value in state['internal'].items():
        require(isinstance(login,str) and re.fullmatch('[0-9]{12}',login)
                and isinstance(value,dict) and set(value) == {'currency','opening_balance','record','retired'}
                and type(value['retired']) is bool
                and value['currency'] in ('USD','EUR','GBP')
                and amount(value['opening_balance']) == value['opening_balance'],
                'CATALOGUE_REVIEW_REQUIRED')
        if value['record'] is not None:
            v=value['record']
            require(isinstance(v,dict) and set(v)=={'Name','Type','Server','Login'}
                    and v['Login']==login and v['Server']==SERVER,'CATALOGUE_REVIEW_REQUIRED')
            metadata(v)
        require(not value['retired'] or value['record'] is not None,'CATALOGUE_REVIEW_REQUIRED')
    return state


def amount(value):
    require(isinstance(value,str) and re.fullmatch(r'[0-9]{1,10}(\.[0-9]{1,2})?',value),
            'INVALID_OPENING_BALANCE')
    try:
        number = Decimal(value)
        require(0 <= number <= 1000000000, 'INVALID_OPENING_BALANCE')
        return format(number,'.2f')
    except InvalidOperation:
        require(False,'INVALID_OPENING_BALANCE')


def referenced(number):
    return any(slot['number'] == str(number) for slot in load()['slots'].values())


def persist(admin,state):
    state['revision'] += 1
    admin.atomic(state_path(),(json.dumps(state,allow_nan=False,sort_keys=True)+'\n').encode(),0o600,0)


def public(number,value,roles,state):
    local = value['Server'].casefold() == SERVER
    record = dict(number=number, **{k:value[k] for k in ('Name','Type','Server','Login')},
                  kind='internal' if local else 'broker', host_binding=roles.get(number),
                  verified=False, balance=None, currency=None)
    if local:
        entry = state['internal'].get(value['Login'])
        require(entry is not None, 'INTERNAL_ACCOUNT_REVIEW_REQUIRED')
        record.update(currency=entry['currency'], balance=entry['opening_balance'],
                      balance_source='local_opening_balance')
    return record


def schema(request, keys):
    require(set(request) == set(keys) | {'action'}, 'INVALID_CATALOGUE_REQUEST')


def items_and_retired():
    items = book.records()
    retired = [book.parse(book.private_read(p)) for p in book.BOOK.glob('retired-account-*.txt')]
    return items, retired


def metadata(request, previous=None):
    value = {}
    for key in ('Name','Type','Server','Login'):
        v = request.get(key)
        require(isinstance(v,str) and 0 < len(v) <= 128 and v == v.strip()
                and all(ord(c)>=32 and ord(c)!=127 for c in v), 'INVALID_ACCOUNT_METADATA')
        value[key] = v
    if value['Server'].casefold()==SERVER:
        value['Server']=SERVER
    value['Password'] = '[internal]' if value['Server']==SERVER else '[encrypted]'
    value['Role'] = previous['Role'] if previous else 'Reserve' # compatibility projection only
    return book.parse(book.format_record(value))


def write_record(admin, number, value):
    # Legacy on-disk format remains readable after rollback. Reserve is a
    # compatibility placeholder, never a role assignment in the new contract.
    admin.atomic(book.path_for(number),book.format_record(value).encode(),0o600,0)


def protected(number,value,roles):
    from model_book import referenced as model_ref
    policy = read_json(book.BASE/'policy.json')
    history = policy.get('authorized_demo_identities',{})
    known = any(book.metadata(value) in ([ids] if isinstance(ids,dict) else ids)
                for ids in history.values())
    return number in roles or model_ref(number) or known or referenced(number)


def revision(request,state):
    require(type(request['revision']) is int and request['revision']==state['revision'],
            'CATALOGUE_CHANGED_REFRESH')


def model_choices():
    """Keep planning preferences separate from the versioned account ledger."""
    path = book.BOOK / 'model-choices-v1.json'
    if not path.exists() and not path.is_symlink():
        return dict(revision=0, choices={}, strategies={})
    data = json.loads(book.private_read(path))
    keys = {f'{profile}:{phase}' for profile in PROFILES for phase in (1, 2, 3)}
    require(isinstance(data, dict), 'MODEL_SELECTION_INVALID')
    data.setdefault('strategies', {})
    require(set(data) == {'revision', 'choices', 'strategies'}
            and isinstance(data['strategies'], dict) and set(data['strategies']) <= keys
            and all(value in ('spike', 'immediate') for value in data['strategies'].values())
            and type(data['revision']) is int and data['revision'] >= 0
            and isinstance(data['choices'], dict) and set(data['choices']) <= keys
            and all(isinstance(value, str) and re.fullmatch('[1-9][0-9]*', value)
                    for value in data['choices'].values()), 'MODEL_SELECTION_INVALID')
    return data


def model_reason(model, slots, profile, phase):
    if model['type'] != 'twoside':
        return 'TWO_SIDE_MODEL_REQUIRED'
    if model['state'] != 'configured' or model['execution'] is not False:
        return 'MODEL_BUSY'
    for side in SIDES:
        slot = slots.get(slot_key(profile, phase, side))
        if not slot:
            return 'PHASE_ACCOUNTS_REQUIRED'
        if slot['number'] != model['accounts'][side]:
            return 'MODEL_ACCOUNT_MISMATCH'
    return None


def model_planning(slots):
    data = model_choices()
    items = []
    for model in model_book.read()['models'].values():
        item = {key: model[key] for key in
                ('id', 'name', 'type', 'strategy', 'symbol', 'timeframe', 'volume', 'state')}
        item['reasons'] = {f'{p}:{n}': model_reason(model, slots, p, n)
                           for p in PROFILES for n in (1, 2, 3)}
        items.append(item)
    return dict(data, items=items, available=True)


def select_model(request, admin, state):
    from profile_engine import load as execution_load
    strategy_only = request['action'] == 'select-strategy'
    field = 'strategy' if strategy_only else 'model_id'
    schema(request, ('revision', 'model_revision', 'profile', 'phase', field))
    revision(request, state)
    profile, phase = request['profile'], request['phase']
    slot_key(profile, phase, 'prop')
    require(profile not in execution_load()['active'], 'PROFILE_EXECUTION_HELD')
    data = model_choices()
    require(type(request['model_revision']) is int and request['model_revision'] == data['revision'],
            'MODEL_SELECTION_CHANGED_REFRESH')
    key = f'{profile}:{phase}'
    number = request.get('model_id')
    if strategy_only:
        value = request['strategy']
        require(value in ('spike', 'immediate', None), 'STRATEGY_UNSUPPORTED')
        if value is None:
            data['strategies'].pop(key, None)
        else:
            if key in data['choices']:
                model = model_book.lookup(model_book.read(), 'id:' + data['choices'][key])
                require(model['strategy'] == value, 'MODEL_STRATEGY_MISMATCH')
            data['strategies'][key] = value
    elif number is None:
        data['choices'].pop(key, None)
    else:
        require(isinstance(number, str) and re.fullmatch('[1-9][0-9]*', number),
                'INVALID_MODEL_REFERENCE')
        model = model_book.lookup(model_book.read(), 'id:' + number)
        reason = model_reason(model, state['slots'], profile, phase)
        require(reason is None, reason)
        require(key not in data['strategies'] or data['strategies'][key] == model['strategy'],
                'MODEL_STRATEGY_MISMATCH')
        data['choices'][key] = number
    data['revision'] += 1
    admin.atomic(book.BOOK / 'model-choices-v1.json', (json.dumps(data) + '\n').encode(), 0o600, 0)
    return dict(model_revision=data['revision'], trading_authorized=False)


def engine_control(request, admin, state, plans):
    """Confirm an existing owner ticket or drain its exact running session under config_lock."""
    import profile_engine as engine
    stop = request['action'] == 'engine-stop'
    field = 'session_revision' if stop else 'launch_revision'
    schema(request, ('revision', 'profile', 'run_id', field))
    revision(request, state)
    profile = request['profile']
    require(profile in PROFILES and isinstance(request[field], str) and request[field],
            'INVALID_CATALOGUE_REQUEST')
    data = engine.load()
    active = data['active'].get(profile)
    require(active and active['state'] == 'held' and active['ticket']['run_id'] == request['run_id']
            and active['ticket'].get('web_control') is True, 'PROFILE_SESSION_CHANGED_REFRESH')
    ticket = active['ticket']
    marker = engine.read_control(profile, ticket['run_id'])
    if stop:
        require(marker and marker.get('launch') == 'claimed' and marker['intent'] == 'run'
                and engine.marker_revision(marker) == request[field], 'PROFILE_SESSION_CHANGED_REFRESH')
        # Suppress new entries first. The existing supervisor drains outstanding work.
        engine.request_pause(admin, data, profile, ticket['run_id'], request[field])
        if ticket['backend'] in ('broker', 'mixed'):
            active['result'] = dict(reason='OWNER_STOP_REQUESTED')
            engine.persist(admin, data)
        return dict(stop_requested=True, exposure_verified=False, trading_authorized=False)
    require(marker is None and engine.web_revision(active) == request[field], 'PROFILE_WEB_LAUNCH_NOT_ARMED')
    context = ticket['context']
    phase = context['phase']
    current = plans['profiles'][profile]
    require(current['active_phase'] == phase and current['chain_id'] == context['chain_id'],
            'PROFILE_SESSION_CHANGED_REFRESH')
    for role, number in context['accounts'].items():
        slot = state['slots'].get(slot_key(profile, phase, role))
        require(slot and slot['locked'] and slot['number'] == number, 'PROFILE_BINDING_CHANGED')
    strategy = ticket['spec'].get('strategy')
    require(strategy in ('immediate', 'spike') and
            model_choices()['strategies'].get(f'{profile}:{phase}') == strategy, 'MODEL_STRATEGY_MISMATCH')
    return dict(confirmed=True, trading_authorized=False)


def run(request, admin):
    require(isinstance(request,dict) and isinstance(request.get('action'),str),
            'INVALID_CATALOGUE_REQUEST')
    book.directory()
    state = load()
    items, retired = items_and_retired()
    roles = book.active_roles(items,admin)
    for login,entry in state['internal'].items():
        if entry['record'] is not None:
            v=metadata(entry['record'])
            if entry['retired']:
                retired.append(v)
            else:
                items['local:'+login]=v
    require(all(s['number'] in items for s in state['slots'].values()),'CATALOGUE_REVIEW_REQUIRED')
    action = request['action']
    plans=profile_plan.load(state['slots'])
    if action in ('select-model', 'select-strategy'):
        return select_model(request, admin, state)
    if action in profile_plan.ACTIONS:
        return profile_plan.configure(request,admin,state['slots'],state['revision'])
    if action in ('engine-confirm', 'engine-stop'):
        return engine_control(request, admin, state, plans)
    if action == 'engine-pause':
        from profile_engine import request_pause
        schema(request,('revision','profile','run_id','session_revision'))
        revision(request,state)
        require(request['profile'] in profile_plan.PROFILES and isinstance(request['run_id'],str)
                and isinstance(request['session_revision'],str),'INVALID_CATALOGUE_REQUEST')
        from profile_engine import load as execution_load
        return request_pause(admin,execution_load(),request['profile'],request['run_id'],request['session_revision'])
    if action == 'list':
        from profile_engine import public as execution_status, readiness
        execution=execution_status()
        from profile_engine import load as execution_load
        current = execution_load()['active']
        for profile, run in execution['runs'].items():
            ticket = current[profile]['ticket']
            if ticket.get('web_control') is True:
                run['owner_settings'] = dict(market_role=ticket['market_role'], risk_percent=ticket['risk_percent'],
                                             daily_pairs=ticket['spec'].get('daily_pairs'))

        execution['readiness']=readiness(state,plans,items,roles,admin)
        schema(request,())
        registered = {v['Login'] for v in [*items.values(),*retired] if v['Server'].casefold()==SERVER}
        records=[public(n,v,roles,state) for n,v in sorted(items.items(),key=lambda x:(x[0].startswith('local:'), x[0] if x[0].startswith('local:') else int(x[0])))]
        for record in records:
            number=record['number']
            if any(number in run['context']['accounts'].values() for run in execution['runs'].values()):
                record.update(balance=None,balance_source='local_execution_held')
            elif number in execution['balances']:
                record.update(balance=execution['balances'][number],balance_source='local_closed_ledger')
        from profiles import AdminError
        try:
            planning = model_planning(state['slots'])
        except (AdminError, OSError, ValueError, TypeError, KeyError):
            planning = dict(available=False, error='MODEL_CATALOGUE_UNAVAILABLE')
        return dict(accounts=records, model_planning=planning,
                    pending_internal=[dict(Login=k, currency=v['currency'], opening_balance=v['opening_balance']) for k,v in sorted(state['internal'].items()) if k not in registered],
                    slots=state['slots'], revision=state['revision'], profile_plan=plans, execution=execution, trading_authorized=False)
    if action == 'create':
        schema(request,('currency','opening_balance','revision'))
        revision(request,state)
        require(request['currency'] in ('USD','EUR','GBP'),'INVALID_CURRENCY')
        balance = amount(request['opening_balance'])
        used = {v['Login'] for v in [*items.values(),*retired] if v['Server'].casefold()==SERVER}
        for _ in range(32):
            login = str(100000000000+secrets.randbelow(900000000000))
            if login not in state['internal'] and login not in used:
                break
        else:
            require(False,'INTERNAL_ID_UNAVAILABLE')
        state['internal'][login] = dict(currency=request['currency'],opening_balance=balance,record=None,retired=False)
        persist(admin,state)
        return dict(Login=login,Server=SERVER,revision=state['revision'])
    if action == 'add':
        schema(request,('Name','Type','Server','Login','password','revision'))
        revision(request,state)
        value = metadata(request)
        key = value['Login'],value['Server'].casefold()
        require(all((v['Login'],v['Server'].casefold()) != key for v in [*items.values(),*retired]),
                'DUPLICATE_CATALOGUE_IDENTITY')
        password = request['password']
        require(isinstance(password,str),'INVALID_PASSWORD_INPUT')
        if key[1]==SERVER:
            require(not password and key[0] in state['internal']
                    and state['internal'][key[0]]['record'] is None,'INTERNAL_ACCOUNT_NOT_CREATED')
            state['internal'][key[0]]['record']={k:value[k] for k in ('Name','Type','Server','Login')}
            persist(admin,state)
            return dict(number='local:'+key[0],verified=False,trading_authorized=False)
        else:
            number = book.next_number({n:v for n,v in items.items() if not n.startswith('local:')})
            require(0 < len(password) <= 1024 and not any(c in password for c in '\x00\r\n'),
                    'INVALID_PASSWORD_INPUT')
            cipher = admin.encrypt({'credential_id':book.credential_name(number)},password)
            admin.atomic(book.cipher_path(number),cipher,0o600,0)
            admin.atomic(book.binding_path(number),(json.dumps(book.metadata(value))+'\n').encode(),0o600,0)
        write_record(admin,number,value)
        # Catalogue file commits independently; revision is for slot conflicts,
        # record edits also use a compare-and-swap expected value below.
        return dict(number=number,verified=False,trading_authorized=False)
    if action in ('edit','remove'):
        schema(request,('number','expected','Name','Type') if action=='edit' else ('number','expected'))
        number = request['number']
        require(isinstance(number,str) and number in items,'ACCOUNT_NOT_FOUND')
        value = items[number]
        require(request['expected']=={k:value[k] for k in ('Name','Type','Server','Login')},
                'CATALOGUE_CHANGED_REFRESH')
        local = number.startswith('local:')
        guarded = referenced(number) if local else protected(number,value,roles)
        if action=='edit':
            updated = metadata(dict(value,Name=request['Name'],Type=request['Type']),value)
            require(not guarded or updated['Type']==value['Type'],'PROTECTED_ACCOUNT_NAME_ONLY')
            if local:
                state['internal'][value['Login']]['record']={k:updated[k] for k in ('Name','Type','Server','Login')}
                persist(admin,state)
            else:
                write_record(admin,number,updated)
            return dict(number=number,edited=True)
        require(not guarded,'ACCOUNT_REFERENCED_OR_PROTECTED')
        if local:
            state['internal'][value['Login']]['retired']=True
            persist(admin,state)
        else:
            book.retire(number)
        return dict(number=number,retired=True)
    require(action in ('assign','lock','unlock','clear'),'UNKNOWN_CATALOGUE_ACTION')
    schema(request,('profile','phase','side','revision','number') if action=='assign'
           else ('profile','phase','side','revision'))
    revision(request,state)
    key = slot_key(request['profile'],request['phase'],request['side'])
    require(not profile_plan.slot_protected(plans,request['profile'],request['phase']),
            'CHAIN_ACCOUNT_SLOTS_PROTECTED')
    slot = state['slots'].get(key)
    if action=='assign':
        number=request['number']
        require(isinstance(number,str) and number in items,'ACCOUNT_NOT_FOUND')
        require(not slot or not slot['locked'],'SLOT_LOCKED')
        require(all(k==key or s['number']!=number for k,s in state['slots'].items()),
                'ACCOUNT_ALREADY_ASSIGNED')
        state['slots'][key]=dict(number=number,locked=False)
    else:
        require(slot is not None,'SLOT_EMPTY')
        if action=='clear':
            require(not slot['locked'],'SLOT_LOCKED')
            del state['slots'][key]
        else:
            slot['locked']=action=='lock'
    persist(admin,state)
    return dict(slots=state['slots'],revision=state['revision'],trading_authorized=False)
