"""Persistent profile/phase planning state, under the catalogue admin lock.

No execution permission, broker switch or phase completion from public input.
The trusted settlement publisher is an independent integration boundary.
"""
import json
import re
import time
import uuid

import account_book as book
from profiles import require

PROFILES = ('blue', 'yellow')
PHASES = (1, 2, 3)
SIDES = ('prop', 'personal')
MODE = 'full_automatic'
ACTIONS = ('phase-activate','chain-prepare','chain-bind','chain-transfer','chain-archive')
MAX_EVENTS = 10000


def path():
    return book.BOOK / 'profile-plans-v1.json'


def initial():
    return dict(schema_version=1, revision=0,
                profiles={p:dict(active_phase=1, chain_id=None, mode=MODE) for p in PROFILES},
                chains={}, events=[])


def valid_context(profile, phase):
    return profile in PROFILES and type(phase) is int and phase in PHASES


def valid_id(value):
    return isinstance(value,str) and bool(re.fullmatch(r'[a-f0-9]{32}',value))


def binding(slots, profile, phase):
    result = {}
    for side in SIDES:
        slot=slots.get(f'{profile}:{phase}:{side}')
        if not slot or slot.get('locked') is not True:
            return None
        result[side]=slot['number']
    require(result['prop']!=result['personal'],'PROFILE_SLOT_CONFLICT')
    return result


def checked_state(state, slots):
    """Reject ambiguous ownership and stale captured assignments on every read."""
    require(isinstance(state,dict) and set(state)=={'schema_version','revision','profiles','chains','events'}
            and state['schema_version']==1 and type(state['revision']) is int
            and 0<=state['revision'] and isinstance(state['profiles'],dict)
            and set(state['profiles'])==set(PROFILES) and isinstance(state['chains'],dict)
            and isinstance(state['events'],list), 'PROFILE_REVIEW_REQUIRED')
    attached=set()
    for profile, value in state['profiles'].items():
        require(isinstance(value,dict) and set(value)=={'active_phase','chain_id','mode'}
                and valid_context(profile,value['active_phase']) and value['mode']==MODE,
                'PROFILE_REVIEW_REQUIRED')
        chain_id=value['chain_id']
        if chain_id is not None:
            require(valid_id(chain_id) and chain_id not in attached
                    and chain_id in state['chains'],'PROFILE_REVIEW_REQUIRED')
            attached.add(chain_id)
            c=state['chains'][chain_id]
            require(c['profile']==profile and c['phase']==value['active_phase']
                    and c['status'] in ('prepared','awaiting_accounts'),'PROFILE_REVIEW_REQUIRED')
    for chain_id,c in state['chains'].items():
        require(valid_id(chain_id) and isinstance(c,dict)
                and set(c)=={'profile','phase','status','binding','passed_phases'}
                and valid_context(c['profile'],c['phase'])
                and c['status'] in ('prepared','awaiting_accounts','archived','completed')
                and isinstance(c['passed_phases'],list)
                and all(type(n) is int and n in PHASES for n in c['passed_phases'])
                and c['passed_phases']==sorted(set(c['passed_phases'])),
                'PROFILE_REVIEW_REQUIRED')
        if chain_id in attached:
            require(c['status']!='prepared' or (c['binding'] is not None
                    and c['binding']==binding(slots,c['profile'],c['phase'])),
                    'PROFILE_BINDING_CHANGED_REVIEW')
            require(c['status']!='awaiting_accounts' or c['binding'] is None,'PROFILE_REVIEW_REQUIRED')
            require(all(n<c['phase'] for n in c['passed_phases']),'PROFILE_REVIEW_REQUIRED')
        else:
            require(c['status'] in ('archived','completed') and c['binding'] is None,
                    'PROFILE_REVIEW_REQUIRED')
            require(c['status']!='completed' or 3 in c['passed_phases'],'PROFILE_REVIEW_REQUIRED')
    require(len(state['events'])<=MAX_EVENTS and len(state['events'])==state['revision'],
            'PROFILE_REVIEW_REQUIRED')
    verified={cid:[] for cid in state['chains']}
    receipts=set()
    for i,event in enumerate(state['events'],1):
        require(isinstance(event,dict) and event.get('sequence')==i
                and valid_context(event.get('profile'),event.get('phase'))
                and event.get('kind') in ('activate','prepare','bind','transfer','archive','verified_pass')
                and (event.get('chain_id') is None or event['chain_id'] in state['chains']),
                'PROFILE_REVIEW_REQUIRED')
        if event['kind']=='verified_pass':
            cid=event['chain_id'];rid=event.get('settlement_id')
            require(cid in verified and isinstance(rid,str) and re.fullmatch('[a-f0-9]{64}',rid)
                    and rid not in receipts and event.get('passed') is True
                    and event.get('transition')=='automatic','PROFILE_REVIEW_REQUIRED')
            receipts.add(rid)
            verified[cid].append(event['phase'])
    require(all(c['passed_phases']==verified[cid] for cid,c in state['chains'].items()),
            'PROFILE_REVIEW_REQUIRED')
    return state


def load(slots):
    p=path()
    if not p.exists() and not p.is_symlink():
        return initial()
    return checked_state(json.loads(book.private_read(p)),slots)


def persist(admin,state,slots,kind,profile,phase,chain_id=None,**details):
    require(len(state['events'])<MAX_EVENTS,'PROFILE_HISTORY_LIMIT')
    state['revision']+=1
    state['events'].append(dict(sequence=state['revision'],kind=kind,profile=profile,
                                phase=phase,chain_id=chain_id,at=time.time(),**details))
    checked_state(state,slots)
    admin.atomic(path(),(json.dumps(state,allow_nan=False,sort_keys=True)+'\n').encode(),0o600,0)
    return state


def slot_protected(state, profile, phase):
    c=state['chains'].get(state['profiles'][profile]['chain_id'])
    return bool(c and c['phase']==phase and c['status']=='prepared')


def move(state, slots, chain_id, profile, phase):
    c=state['chains'][chain_id]
    require(all(n<phase for n in c['passed_phases']),'PHASE_ALREADY_PASSED')
    old=c['profile']
    require(old==profile or state['profiles'][profile]['chain_id'] is None,
            'DESTINATION_CHAIN_OCCUPIED')
    state['profiles'][old]['chain_id']=None
    selected=binding(slots,profile,phase)
    c.update(profile=profile,phase=phase,binding=selected,
             status='prepared' if selected else 'awaiting_accounts')
    state['profiles'][profile].update(active_phase=phase,chain_id=chain_id)


def configure(request,admin,slots,catalogue_revision):
    """Public configuration actions only; common catalogue lock held by caller."""
    action=request['action']
    extra={'phase-activate':{'phase'},'chain-prepare':set(),'chain-bind':set(),
           'chain-transfer':{'destination','phase'},'chain-archive':set()}
    require(action in ACTIONS and set(request)=={'action','profile','profile_revision','revision'}|extra[action],
            'INVALID_PROFILE_REQUEST')
    require(type(request['revision']) is int and request['revision']==catalogue_revision,
            'CATALOGUE_CHANGED_REFRESH')
    state=load(slots)
    require(type(request['profile_revision']) is int and request['profile_revision']==state['revision'],
            'PROFILE_CHANGED_REFRESH')
    profile=request['profile']
    require(profile in PROFILES,'INVALID_PROFILE')
    from profile_engine import protected
    require(not protected(profile),'PROFILE_EXECUTION_HELD')
    if action=='chain-transfer':
        require(not protected(request['destination']),'PROFILE_EXECUTION_HELD')
    p=state['profiles'][profile]
    phase=p['active_phase']
    chain_id=p['chain_id']
    if action=='phase-activate':
        dest=request['phase']
        require(valid_context(profile,dest),'INVALID_PHASE')
        if phase==dest:
            return state
        previous=state['chains'][chain_id]['binding'] if chain_id else None
        if chain_id:
            move(state,slots,chain_id,profile,dest)
        else:
            p['active_phase']=dest
        return persist(admin,state,slots,'activate',profile,dest,chain_id,from_phase=phase,
                       previous_accounts=previous,
                       accounts=state['chains'][chain_id]['binding'] if chain_id else None,
                       transition='manual',passed=False)
    if action=='chain-prepare':
        require(chain_id is None,'PROFILE_CHAIN_OCCUPIED')
        selected=binding(slots,profile,phase)
        require(selected is not None,'LOCK_BOTH_ACCOUNT_SLOTS')
        chain_id=uuid.uuid4().hex
        state['chains'][chain_id]=dict(profile=profile,phase=phase,status='prepared',
                                       binding=selected,passed_phases=[])
        p['chain_id']=chain_id
        return persist(admin,state,slots,'prepare',profile,phase,chain_id,accounts=selected)
    require(chain_id is not None,'PROFILE_CHAIN_REQUIRED')
    c=state['chains'][chain_id]
    if action=='chain-bind':
        require(c['status']=='awaiting_accounts','PROFILE_CHAIN_NOT_AWAITING_ACCOUNTS')
        selected=binding(slots,profile,phase)
        require(selected is not None,'LOCK_BOTH_ACCOUNT_SLOTS')
        c.update(status='prepared',binding=selected)
        return persist(admin,state,slots,'bind',profile,phase,chain_id,accounts=selected)
    if action=='chain-transfer':
        dest=request['destination']
        target=request['phase']
        require(dest!=profile and valid_context(dest,target) and target in (phase,phase+1),
                'INVALID_CHAIN_TRANSFER')
        previous=c['binding']
        move(state,slots,chain_id,dest,target)
        return persist(admin,state,slots,'transfer',dest,target,chain_id,from_profile=profile,
                       from_phase=phase,previous_accounts=previous,accounts=c['binding'],
                       transition='manual',passed=False)
    require(action=='chain-archive','INVALID_PROFILE_REQUEST')
    previous=c['binding']
    c.update(status='archived',binding=None)
    p['chain_id']=None
    return persist(admin,state,slots,'archive',profile,phase,chain_id,accounts=previous)


def advance_verified(admin, slots, receipt, verify):
    """Private trusted publisher boundary; never exposed in manager HTTP/CLI.

    verify(receipt) must read/revalidate committed settlement and current empty
    exposure under the engine's ownership/maintenance protocol. The verifier
    must return the canonical evidence below, or raise. Stage 4 wires it to
    operational run IDs and broker/local ledger; browser claims cannot reach it.
    Caller holds the root catalogue lock. A replay is idempotent.
    """
    state=load(slots)
    evidence=verify(receipt)
    required={'chain_id','profile','phase','accounts','settlement_id','status','reason','exposure_empty'}
    require(isinstance(evidence,dict) and set(evidence)==required
            and valid_id(evidence['chain_id']) and valid_context(evidence['profile'],evidence['phase'])
            and isinstance(evidence['settlement_id'],str)
            and bool(re.fullmatch(r'[a-f0-9]{64}',evidence['settlement_id']))
            and evidence['status']=='passed' and evidence['reason']=='TARGET_REACHED'
            and evidence['exposure_empty'] is True,'PHASE_SETTLEMENT_UNVERIFIED')
    chain_id=evidence['chain_id'];profile=evidence['profile'];phase=evidence['phase']
    for event in state['events']:
        if event.get('settlement_id')==evidence['settlement_id']:
            require(event['chain_id']==chain_id and event['profile']==profile and event['phase']==phase
                    and event.get('accounts')==evidence['accounts'],'PHASE_SETTLEMENT_CONFLICT')
            return state
    p=state['profiles'][profile]
    require(p['active_phase']==phase and p['chain_id']==chain_id,'PHASE_SETTLEMENT_CONTEXT_MISMATCH')
    c=state['chains'][chain_id]
    require(c['status']=='prepared' and c['binding']==evidence['accounts']
            and phase not in c['passed_phases'],'PHASE_SETTLEMENT_CONTEXT_MISMATCH')
    c['passed_phases'].append(phase)
    if phase==3:
        c.update(status='completed',binding=None)
        p['chain_id']=None
    else:
        move(state,slots,chain_id,profile,phase+1)
    return persist(admin,state,slots,'verified_pass',profile,phase,chain_id,
                   settlement_id=evidence['settlement_id'],accounts=evidence['accounts'],
                   next_phase=phase+1 if phase<3 else None,transition='automatic',passed=True)
