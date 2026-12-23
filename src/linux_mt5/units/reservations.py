"""Account ownership checks shared by broker entry and pair coordination."""
import json
from ..contracts import require

FINAL = ('completed', 'rejected')


def check_reservation(store, account, pair_id):
    for row in store.db.execute("SELECT value FROM states WHERE key LIKE 'pair:%'"):
        state = json.loads(row[0])
        if account in (state.get('prop'), state.get('personal')) and state['status'] not in FINAL:
            require(state['request_id'] == pair_id, 'ACCOUNT_RESERVED', 'Account has an unresolved pair.')
