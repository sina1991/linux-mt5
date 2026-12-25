"""Account ownership checks shared by broker entry and pair coordination."""
from ..contracts import require

FINAL = ('completed', 'rejected')


def check_reservation(store, account, pair_id, *, owner_run=None):
    hold = store.state('profile-broker-owner:' + account)
    if hold is not None:
        pair = store.state('pair:' + pair_id) if pair_id else None
        require(isinstance(hold, dict) and isinstance(hold.get('run_id'), str)
                and (owner_run == hold['run_id'] or
                     (pair and pair.get('chain', {}).get('run_id') == hold['run_id']
                      and account in (pair.get('prop'), pair.get('personal')))),
                'ACCOUNT_RESERVED', 'Account is held by a pinned profile run.')
    for state in store.active_pairs():
        if account in (state.get('prop'), state.get('personal')) and state['status'] not in FINAL:
            require(state['request_id'] == pair_id, 'ACCOUNT_RESERVED', 'Account has an unresolved pair.')
    # Final execution and successful accounting are separate commitments.
    for chain in store.pending_chains():
        if account in chain['accounts']:
            require(chain['pending'] == pair_id, 'ACCOUNT_RESERVED', 'Chain settlement is pending.')
