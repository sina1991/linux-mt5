"""Private settlement verifier for the profile publisher (not a CLI/API route).

The future engine supplies pinned chain configuration and account identity,
committed ledger reads, and fresh authenticated empty exposure while writers
are quiesced. This never dispatches, polls a broker, or alters a policy.
"""
import hashlib
import json
import math
import time
from decimal import Decimal
from ..units import phase_policy
from .errors import require


def verified_receipt(store, config, context, fingerprint, binding, exposures, *, local=None, observer_only=False):
    """Return canonical evidence only for a settled, broker or mixed phase.

    The caller owns the engine's exclusive settlement fence and must bind
    run_id/fingerprint to this plan before any execution in Stage 4. No
    browser input or operator-entered P&L is trusted here.
    """
    route=['local' if local and b['terminal'] in local.accounts else 'broker' for b in binding]
    require(route.count('local')==int(local is not None),'PHASE_SETTLEMENT_UNVERIFIED')
    state=store.state('chain:'+config['run_id'])
    phase=context['phase']
    require(isinstance(state,dict) and state.get('fingerprint')==fingerprint
            and state.get('run_id')==config['run_id'] and state.get('phase')==phase==config['phase']
            and state.get('status')=='passed' and state.get('reason')=='TARGET_REACHED'
            and state.get('pending') is None and state.get('routing')==route
            and state.get('prop_simulated') is False and state.get('personal_display') is False
            and state.get('target_balance')==config['target_balance']
            and type(state.get('count')) is int and state['count']>0
            and isinstance(state.get('last_pair'),str), 'PHASE_SETTLEMENT_UNVERIFIED')
    pair=store.state('pair:'+state['last_pair'])
    require(isinstance(pair,dict) and pair.get('request_id')==state['last_pair']
            and pair.get('status')=='completed' and pair.get('payload',{}).get('binding')==binding
            and pair.get('payload',{}).get('routing',['broker','broker'])==route
            and pair.get('chain',{}).get('run_id')==state['run_id']
            and pair['chain'].get('phase')==phase and pair['chain'].get('number')==state['count']
            and pair.get('settlement',{}).get('phase_status')=='passed'
            and pair['settlement'].get('prop_simulated') is False
            and pair['settlement'].get('prop_balance')==state['prop_balance']
            and pair['settlement'].get('personal_balance')==state['personal_balance']
            and pair['settlement'].get('phase_pnl')==state['phase_pnl'],
            'PHASE_SETTLEMENT_UNVERIFIED')
    legs=pair.get('observed')
    require(isinstance(legs,list) and len(legs)==2 and all(
        isinstance(leg,dict) and leg.get('status')=='filled' and leg.get('closed') is True
        and (leg.get('submitted') is False)==(mode=='local') and type(leg.get('net')) in (int,float)
        and math.isfinite(leg['net']) for leg,mode in zip(legs,route)), 'PHASE_SETTLEMENT_UNVERIFIED')
    require(len(binding)==len(exposures)==2,'PHASE_EXPOSURE_UNVERIFIED')
    now=time.time()
    for role, expected, observation in zip(('prop','personal'),binding,exposures):
        if local and expected['terminal'] in local.accounts:
            i=0 if role=='prop' else 1
            account=expected['terminal']
            order=pair['payload']['orders'][i]
            require(order['account_id']==account==context['accounts'][role]
                    and order['request_id']==pair['request_id']+':'+role
                    and legs[i]==local.order_record(order['request_id'])
                    and legs[i]['intent']==order and observation==local.exposure(account)
                    and Decimal(observation['balance'])==Decimal(state[role+'_balance']),
                    'PHASE_SETTLEMENT_UNVERIFIED')
            continue
        identity=observation.get('identity',{})
        stamp=observation.get('observed_unix')
        exposure=observation.get('exposure',{})
        require(observation.get('ok') is True and observation.get('stale') is False
                and observation.get('source')=='persistent_worker_live'
                and type(stamp) in (float,int) and math.isfinite(stamp) and 0<=now-stamp<=5
                and identity.get('connected') is True and identity.get('verified') is True
                and identity.get('dry_run') is observer_only and identity.get('currency')==config['currency']
                and str(identity.get('login'))==str(expected['login'])
                and identity.get('server')==expected['server']
                and identity.get('terminal')==expected['terminal']
                and type(exposure.get('positions')) is int and exposure['positions']==0
                and type(exposure.get('orders')) is int and exposure['orders']==0,
                'PHASE_EXPOSURE_UNVERIFIED')
        require(Decimal(str(identity['balance']))==Decimal(state[role+'_balance']),
                'PHASE_BALANCE_MISMATCH')
    observed=phase_policy.snapshot(config,dict(
        {key:state[key] for key in ('prop_balance','personal_balance','phase_pnl','day_pnl','count','losses')},
        prop_equity=str(exposures[0]['balance'] if route[0]=='local' else exposures[0]['identity']['equity'])))
    require(phase_policy.assess(config,observed)==('passed','TARGET_REACHED'),'PHASE_TARGET_NOT_REACHED')
    # Stable digest excludes the dashboard chain ID, so the same settlement
    # cannot be replayed into a different profile or planning chain.
    encoded=json.dumps([state['run_id'],fingerprint,state['last_pair'],phase,binding],
                       sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    return dict(chain_id=context['chain_id'],profile=context['profile'],phase=phase,
                accounts=context['accounts'],settlement_id=hashlib.sha256(encoded).hexdigest(),
                status='passed',reason='TARGET_REACHED',exposure_empty=True)
