"""Read operator process intent without initializing a Terminal."""
import json
from .settings import terminal_key, runtime_identity
from .startup import boot_identity
from .desired_state import read_desired
from .terminal_policy import denied


def terminal_control(store, settings, entry):
    path = entry.get('terminal')
    if path is None or not store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='terminal_processes'").fetchone():
        return {}
    row = store.db.execute('SELECT record FROM terminal_processes WHERE path=?', (terminal_key(path),)).fetchone()
    record = json.loads(row[0]) if row else {}
    visible = record if record.get('runtime') == runtime_identity(settings.data, settings.path) else {}
    boot = boot_identity()
    desired = read_desired(store, path, record, boot)
    return dict(visible, desired=desired, desired_block=denied(desired, boot, 'attachment'))
