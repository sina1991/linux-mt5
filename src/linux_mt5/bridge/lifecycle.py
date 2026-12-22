"""Read operator process intent without initializing a Terminal."""
import json
from .settings import terminal_key, runtime_identity


def terminal_control(store, settings, entry):
    path = entry.get('terminal')
    if path is None or not store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='terminal_processes'").fetchone():
        return {}
    row = store.db.execute('SELECT record FROM terminal_processes WHERE path=?', (terminal_key(path),)).fetchone()
    record = json.loads(row[0]) if row else {}
    return record if record.get('runtime') == runtime_identity(settings.data, settings.path) else {}
