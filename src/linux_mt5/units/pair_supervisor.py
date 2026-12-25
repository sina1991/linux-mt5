"""Pure cross-leg decisions. No transport, database, clock or account controller."""
from dataclasses import dataclass
from .display_leg import suggestion


@dataclass(frozen=True)
class Decision:
    status: str
    reason: str
    closing: bool = False
    exits: tuple = ()


def notice(order, signal, now, closing=False):
    result = suggestion(order,signal)
    if result['action']=='manual_entry_if_not_open' and (closing or order.expires_at <= now):
        result['action']='monitor_only'
    return result


def decide(legs, routing, policy, age, *, closing=False, drain=False):
    """Observe both reports, never authorize an exit from an unverified ticket."""
    active = legs[:1] if routing[1]=='display' else legs
    if all(o['status']=='rejected' for o in active):
        return Decision('rejected','no_entry')
    if all(o['status']=='rejected' or o.get('closed') for o in active):
        return Decision('completed','all_resolved')
    unknown = any(o['status'] not in ('filled','partial','paper','rejected') for o in active)
    reason = None
    if drain:
        reason = 'emergency'
    elif closing:
        reason = 'close_requested'
    elif any(o['status']=='rejected' for o in active):
        reason = 'peer_rejected'
    elif any(o['status']=='partial' or o.get('partial_pending') for o in active):
        reason = 'partial_fill'
    elif any(o.get('closed') and (policy!='independent' or o.get('reason') not in ('sl','tp'))
             for o in active):
        reason = 'synchronized_or_abnormal_exit'
    elif unknown and age >= 30:
        reason = 'unresolved_timeout'
    if reason:
        exits = tuple(i for i,o in enumerate(active) if routing[i] in ('broker','local')
                      and o.get('ticket') and not o.get('closed') and o['status'] in ('filled','partial'))
        return Decision('review',reason,True,exits)
    if unknown:
        return Decision('review','awaiting_evidence')
    if active[0].get('closed'):
        return Decision('personal_open','independent_exit')
    if len(active)==1 or active[1].get('closed'):
        return Decision('paper_open' if routing[0]=='paper' else 'prop_open',
                        'display_only' if len(active)==1 else 'independent_exit')
    return Decision('personal_open' if routing[0]=='paper' else 'paired','both_confirmed')
