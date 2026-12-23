"""Backend-local persistent entry gate and explicit V2 liquidation intent."""
import json
import time
from ..contracts import identifier, require

KEY = 'safety:emergency'


def status(store):
    return store.state(KEY, dict(halted=False, drain=False, generation=0))


def allow_entry(store):
    require(not status(store)['halted'], 'ENTRY_HALTED', 'Emergency stop is latched for this ledger.')


def change(store, action, reason, generation=None):
    """Serialize with entry reservation. Never clear a newer stop or unresolved exposure."""
    identifier(reason)
    require(action in ('halt', 'drain', 'resume'), 'SAFETY_ACTION', 'Unknown safety operation.')
    with store.transaction():
        old = status(store)
        if action != 'halt':
            require(old['halted'] and old['generation'] == generation,
                    'STOP_CHANGED', 'Check the active stop generation.')
        if action == 'resume':
            busy = any(json.loads(row[0])['status'] not in ('completed', 'rejected')
                       for row in store.db.execute("SELECT value FROM states WHERE key LIKE 'pair:%'"))
            busy |= bool(store.db.execute("SELECT 1 FROM positions WHERE status='open'").fetchone())
            if store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='broker_jobs'").fetchone():
                busy |= bool(store.db.execute(
                    "SELECT 1 FROM broker_jobs WHERE state IN ('unknown','review','filled')").fetchone())
            require(not busy, 'STOP_UNRESOLVED', 'Resolve managed exposure before resuming.')
        state = dict(halted=action != 'resume', drain=action != 'resume' and (old['drain'] or action == 'drain'),
                     generation=old['generation']+1, action=action, reason=reason, at=time.time())
        store.set_state(KEY, state)
        store.event('safety.'+action, state)
        return state
