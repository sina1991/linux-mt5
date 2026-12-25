"""Model-bound offline replays/preview; no credentials, broker or order client."""
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from .errors import require
from ..contracts import identifier
from ..units.legacy_signals import ALGORITHMS, generate
from ..units.strategy_engine import read_request
from ..units.simulation import dispatch
from ..units.simulation_policy import initial, advance

TERMINAL = ('failed','ended','exhausted','completed','stopped','scenario_exhausted','review')


def configured(model):
    require(model['state']=='configured' and model['execution'] is False,'MODEL_BUSY')


def scenario_for(model, value):
    """Check explicit replay inputs against the immutable model configuration."""
    configured(model)
    require(model['type']=='twoside','MODEL_PREVIEW_UNSUPPORTED')
    require(isinstance(value,dict) and value.get('schema_version')=='2.0'
            and isinstance(value.get('events'),list) and 0<len(value['events'])<=100,
            'MODEL_SCENARIO_REQUIRED')
    state=initial(value)
    for event in value['events']:
        if event.get('type')=='approve':
            cfg=event['config']
            require(cfg['symbol']==model['symbol'] and Decimal(cfg['prop']['volume'])==Decimal(model['volume']),
                    'MODEL_INPUT_MISMATCH')
            require(all(isinstance(v,str) and v.startswith('SIM_') for v in event['accounts'].values()),
                    'SYNTHETIC_ACCOUNTS_REQUIRED')
    # Validate reachable events using the same pure engine before persisting.
    for event in value['events']:
        if state['status'] in TERMINAL:
            break
        state=advance(state,event)
    return state


def preview(model, mode, source, now=None):
    """Synchronous preview; creates no replay ledger and no background run."""
    configured(model)
    value=read_request(source)
    if mode=='dry-run':
        require(model['type'] in ('single','twoside') and model['strategy'] in ALGORITHMS,
                'MODEL_PREVIEW_UNSUPPORTED')
        require(model['timeframe']=='M1' and isinstance(value,dict)
                and value.get('strategy')==model['strategy']
                and value.get('symbol')==model['symbol'],'MODEL_INPUT_MISMATCH')
        require(Decimal(str(value['order']['volume']))==Decimal(model['volume']),
                'MODEL_INPUT_MISMATCH')
        # Preview uses explicit synthetic aliases, never active account credentials.
        require(value['order']['account_id']=='SIM_PROP' if model['type']=='twoside'
                else value['order']['account_id']=='SIM_ACCOUNT','SYNTHETIC_ACCOUNTS_REQUIRED')
        require(value.get('personal_account')=='SIM_PERSONAL' if model['type']=='twoside'
                else 'personal_account' not in value,'SYNTHETIC_ACCOUNTS_REQUIRED')
        result=generate(value,now=now)
        data={k:v for k,v in result.items() if k not in ('request','plan')}
        return dict(model_id=model['id'],mode=mode,state='finished',result=data,
                    execution=False,trading_authorized=False)
    require(mode=='simulation' and now is None,'MODEL_PREVIEW_UNSUPPORTED')
    state=scenario_for(model,value)
    if state['status'] not in TERMINAL and state['status']!='awaiting_approval':
        state.update(status='scenario_exhausted',stop_reason='NO_MORE_EVENTS')
    return replay_result(model,state) | {'state':'finished'}


def replay_prefix(model):
    # The immutable config identity + stable numeric ID prevents silent
    # continuation under changed configuration or a reused model name.
    configured(model)
    number=identifier(model['id'])
    require(number.isascii() and number.isdigit(),'INVALID_MODEL_REFERENCE')
    digest=hashlib.sha256(json.dumps(model,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()[:20]
    return 'model-'+number+'-'+digest+'-'


def replay_result(model, state):
    return dict(model_id=model['id'],mode='simulation',result=state,
                signal_source='explicit_scenario_not_model_strategy',background=False,
                execution=False,broker_verified=False,trading_authorized=False)


def replay(home, model, action, run, source=None):
    """Manual bounded replay session: start creates; step/run advance; stop cancels."""
    identifier(run)
    ref=identifier(replay_prefix(model)+run)
    if action=='start':
        value=read_request(source)
        scenario_for(model,value)
        data=dispatch(home,ref,'create',value)
    else:
        require(action in ('status','step','run','stop','pause','resume','report','history'),
                'MODEL_ACTION_INVALID')
        data=dispatch(home,ref,action)
    return replay_result(model,data) | {'run':run,'simulation_id':ref}


def replays(home, model):
    prefix=replay_prefix(model)
    folder=Path(home)/'simulations-v1'
    require(not folder.is_symlink(),'UNSAFE_REPORT_DIRECTORY')
    result=[]
    for path in sorted(folder.glob(prefix+'*.sqlite3')):
        try:
            state=dispatch(home,path.stem,'status')
            result.append(dict(run=path.stem[len(prefix):],status=state['status'],paused=state['paused']))
        except Exception:
            result.append(dict(run=path.stem[len(prefix):],status='unavailable',paused=None))
    return result


def ensure_removable(home, model):
    # This is the invoking user's offline replay scope. Root catalogue operations
    # are configuration-only and cannot remove replay DBs or execute a model.
    require(all(run['status'] in TERMINAL for run in replays(home,model)),
            'MODEL_REPLAY_NOT_FINISHED')
