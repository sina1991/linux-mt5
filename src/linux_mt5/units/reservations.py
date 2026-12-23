"""Account ownership checks shared by broker entry and pair coordination."""
from ..contracts import require

FINAL = ('completed', 'rejected')


def check_reservation(store, account, pair_id):
    for state in store.active_pairs():
        if account in (state.get('prop'), state.get('personal')) and state['status'] not in FINAL:
            require(state['request_id'] == pair_id, 'ACCOUNT_RESERVED', 'Account has an unresolved pair.')
    # Final execution and successful accounting are separate commitments.
    for chain in store.pending_chains():
        if account in chain['accounts']:
            require(chain['pending'] == pair_id, 'ACCOUNT_RESERVED', 'Chain settlement is pending.')
