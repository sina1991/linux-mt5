"""Pure account routing and non-executable follower presentation."""
from ..contracts import require


def modes(config, accounts):
    prop, personal = (config['accounts'][a].get('dry_run',False) for a in accounts)
    return ('paper' if prop else 'broker', 'display' if personal else 'broker')


def verify(config, accounts, routing):
    require(tuple(routing)==modes(config,accounts),'MODE_CHANGED','Account switches changed.')


def suggestion(order, prop):
    action = 'wait'
    if prop.get('closed') and prop['status'] in ('filled','paper'):
        action = 'manual_exit_if_open'
    elif prop['status'] in ('filled','paper'):
        action = 'manual_entry_if_not_open'
    elif prop['status']=='rejected':
        action = 'cancel'
    return dict(status='display_only',submitted=False,managed=False,action=action,
                plan=order.payload(),ticket=None,net=None)
