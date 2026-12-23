"""Persistent per-path desired state using the existing SQLite state ledger."""
from .settings import terminal_key
from .terminal_policy import view, transition


def read_desired(store, path, legacy, boot):
    return view(store.state('terminal-desired:' + terminal_key(path)), legacy, boot)


def change_desired(store, path, legacy, boot, action, **options):
    with store.transaction():
        state = transition(read_desired(store, path, legacy, boot), action, boot, **options)
        store.set_state('terminal-desired:' + terminal_key(path), state)
        store.event('terminal.desired', dict(path=terminal_key(path), action=action, state=state))
    return read_desired(store, path, legacy, boot)
