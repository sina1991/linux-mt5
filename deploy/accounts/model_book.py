"""Root-owned independent configuration catalogue; no order or runtime dispatch."""
import json
from pathlib import Path
import re
from decimal import Decimal, InvalidOperation

from profiles import BASE, require
from account_book import records, active_roles, reference

PATH = BASE/'models-v1.json'
STRATEGIES = ('immediate','spike','range-breakout','failed-breakout','ma-pullback','manual')


def read():
    if not PATH.exists() and not PATH.is_symlink():
        return {'schema_version':1,'next_id':1,'models':{}}
    from account_book import private_read
    value=json.loads(private_read(PATH))
    require(value.get('schema_version')==1 and type(value.get('next_id')) is int
            and isinstance(value.get('models'),dict),'MODEL_CATALOGUE_INVALID')
    return value


def referenced(number):
    return any(str(number) in model['accounts'].values() for model in read()['models'].values())


def lookup(data, ref):
    kind,sep,term=ref.partition(':')
    require(not sep or kind in ('id','name'),'INVALID_MODEL_REFERENCE')
    if not sep: kind,term='',ref
    found=[m for n,m in data['models'].items() if
           (kind!='name' and n==term) or (kind!='id' and m['name'].casefold()==term.casefold())]
    require(found,'MODEL_NOT_FOUND')
    require(len(found)==1,'MODEL_REFERENCE_AMBIGUOUS')
    return found[0]


def run(args, admin):
    data=read()
    action=args.model_action
    if action=='list':
        return {'models':list(data['models'].values())}
    if action=='create':
        require(bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',args.name)),'INVALID_MODEL_NAME')
        require(all(m['name'].casefold()!=args.name.casefold() for m in data['models'].values()),'MODEL_NAME_EXISTS')
        require(args.strategy in STRATEGIES and bool(re.fullmatch(r'[A-Za-z0-9_.-]{1,32}',args.symbol)),
                'MODEL_CONFIG_INVALID')
        require(args.timeframe=='M1','MODEL_TIMEFRAME_UNSUPPORTED')
        try:volume=Decimal(args.volume)
        except InvalidOperation:require(False,'INVALID_VOLUME')
        require(volume.is_finite() and 0<volume<=100,'INVALID_VOLUME')
        items=records();roles=active_roles(items,admin)
        if args.type=='single':
            require(args.account and not args.prop and not args.personal,'MODEL_MAPPING_INVALID')
            mapping={'account':reference(items,roles,args.account)}
        else:
            require(args.prop and args.personal and not args.account,'MODEL_MAPPING_INVALID')
            mapping={k:reference(items,roles,getattr(args,k)) for k in ('prop','personal')}
            require(mapping['prop']!=mapping['personal'],'MODEL_MAPPING_INVALID')
        number=str(data['next_id']);data['next_id']+=1
        model=dict(id=number,name=args.name,type=args.type,accounts=mapping,strategy=args.strategy,
                   symbol=args.symbol,timeframe=args.timeframe,volume=str(volume),state='configured',
                   execution=False,mode=None)
        data['models'][number]=model
    else:
        model=lookup(data,args.reference)
        if action in ('config','status'):
            return model
        require(model['state']=='configured','MODEL_BUSY')
        if action in ('start','stop'):
            require(False,'MODEL_EXECUTION_UNSUPPORTED')
        require(action=='remove','MODEL_ACTION_INVALID')
        require(input('Remove configured model [yes/NO]: ')=='yes','CONFIRMATION_REQUIRED')
        del data['models'][model['id']]
    admin.atomic(PATH,(json.dumps(data,indent=2,allow_nan=False)+'\n').encode(),0o600,0)
    return {'model':model,'removed':action=='remove'}
