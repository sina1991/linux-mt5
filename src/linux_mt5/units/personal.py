"""Personal leg only. No Prop connection, phase storage or broker client."""
from decimal import Decimal

from ..contracts import OrderIntent, require, positive
from .leg import LegController
from .phase_policy import cash


def validate_brackets(brackets, limit):
    """The schedule is indexed by pair number, not by daily loss count."""
    require(isinstance(brackets,list) and len(brackets)==limit,
            'PERSONAL_PLAN','Supply one Personal bracket for every possible pair.')
    for item in brackets:
        require(isinstance(item,dict) and set(item)=={'sl_cash','tp_cash'},
                'PERSONAL_PLAN','Personal SL and TP required together.')
        for name,value in item.items():
            require(isinstance(value,str) and cash(positive(value,name))==Decimal(value),
                    'PERSONAL_PLAN','Use positive cash amounts in cents.')


def chain_order(key, account, terms, *, symbol, side, expires_at, bracket=None):
    """Build the Personal order before dispatch. No Prop receipt is needed."""
    limits = terms if bracket is None else bracket
    require(Decimal(limits['sl_cash']) <= Decimal(terms['guard_loss']),
            'PERSONAL_RISK','Personal SL exceeds the phase guard.')
    return OrderIntent(key+':personal', account, symbol, side, terms['volume'],
                       limits['sl_cash'], limits['tp_cash'], 'cash', expires_at)


class PersonalController(LegController):
    """Manage a Personal bracket independently. Display mode has no execution lane."""
    role = 'personal'
    protected_mode = 'display'
