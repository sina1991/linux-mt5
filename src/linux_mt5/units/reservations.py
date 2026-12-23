"""Account ownership checks shared by broker entry and pair coordination."""
from ..contracts import require

FINAL = ('completed', 'rejected')


def check_reservation(store, account, pair_id):
    for state in store.active_pairs():
        if account in (state.get('prop'), state.get('personal')) and state['status'] not in FINAL:
            require(state['request_id'] == pair_id, 'ACCOUNT_RESERVED', 'Account has an unresolved pair.')
