"""Offline recovery bundles. Always restore to a fresh staging directory."""
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile

FILES = ('state/simulator.sqlite','state/broker/simulator.sqlite','state/profile-local/simulator.sqlite','config/bridge.json','config/chain.json')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def validate_db(path):
    db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)
    try:
        if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise ValueError('SQLite integrity check failed')
        db.execute('SELECT key,value FROM states LIMIT 0')
    finally:
        db.close()


def database_copy(source, target):
    src = sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        dest = sqlite3.connect(target)
        try:
            src.backup(dest)
            dest.execute('PRAGMA journal_mode=DELETE')
        finally:
            dest.close()
    finally:
        src.close()
    validate_db(target)


def bundle(state, config, destination, restore=None):
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError('Use a new destination. Existing data cannot be overwritten.')
    destination.parent.mkdir(parents=True,exist_ok=True)
    sources = {}
    if restore:
        restore = Path(restore).resolve(strict=True)
        manifest = json.loads((restore/'manifest.json').read_text())
        if manifest.get('schema') != 1 or not isinstance(manifest.get('files'),dict):
            raise ValueError('Invalid manifest')
        for name,checksum in manifest['files'].items():
            path = restore/name
            if name not in FILES or path.resolve()!=path or not path.is_file() or digest(path)!=checksum:
                raise ValueError('Backup path or checksum mismatch')
            sources[name] = path
    else:
        for name in FILES:
            group,rel = name.split('/',1)
            path = state/rel if group=='state' else config/rel
            if path.is_file():
                sources[name]=path
    if not sources:
        raise ValueError('No ledger or configuration found')
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        folder = Path(tmp)/'bundle'
        hashes = {}
        for name,src in sources.items():
            dest=folder/name
            dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            if name.endswith('.sqlite') and not restore:
                database_copy(src,dest)
            else:
                shutil.copyfile(src,dest)
                if name.endswith('.sqlite'):
                    validate_db(dest)
                else:
                    json.loads(dest.read_text())
            dest.chmod(0o600)
            hashes[name]=digest(dest)
            if restore and hashes[name]!=manifest['files'][name]:
                raise ValueError('Backup changed while copying')
        (folder/'manifest.json').write_text(json.dumps(dict(schema=1,files=hashes),indent=2))
        folder.chmod(0o700)
        folder.rename(destination)
    return dict(destination=str(destination),files=list(hashes),activated=False)
