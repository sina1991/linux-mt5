"""Dedicated SQLite storage for synthetic replay, isolated from trading ledgers."""
import json
import sqlite3
from pathlib import Path
from contextlib import contextmanager
from ..contracts import identifier, require

APPLICATION_ID = 0x4c4d5336


@contextmanager
def database(home, simulation_id, create=False, write=False):
    identifier(simulation_id)
    root = Path(home).expanduser().resolve()/'simulations-v1'
    if create:
        root.mkdir(mode=0o700,parents=True,exist_ok=True)
    require(not root.is_symlink(), 'SIMULATION_STORAGE', 'Simulation directory cannot be a symlink.')
    path = root/(simulation_id+'.sqlite3')
    require(not path.is_symlink(), 'SIMULATION_STORAGE', 'Simulation file cannot be a symlink.')
    mode = 'rwc' if create else 'rw' if write else 'ro'
    db = sqlite3.connect(path.as_uri()+'?mode='+mode, uri=True, timeout=15, isolation_level=None)
    try:
        if write:
            db.execute('BEGIN IMMEDIATE')
        app = db.execute('PRAGMA application_id').fetchone()[0]
        if create and app==0:
            require(not db.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchone(),
                    'SIMULATION_STORAGE','Refusing to use another database.')
            db.execute('PRAGMA application_id='+str(APPLICATION_ID))
            db.execute('CREATE TABLE replay (id INTEGER PRIMARY KEY CHECK(id=1), scenario TEXT NOT NULL, state TEXT NOT NULL)')
        else:
            require(app==APPLICATION_ID, 'SIMULATION_STORAGE','Not a simulation database.')
        yield db
        if write:
            db.commit()
    except BaseException:
        if write:
            db.rollback()
        raise
    finally:
        db.close()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',',':'), allow_nan=False)


def create_run(home, simulation_id, scenario, state):
    with database(home,simulation_id,create=True,write=True) as db:
        old = db.execute('SELECT scenario,state FROM replay WHERE id=1').fetchone()
        if old:
            require(old[0]==encode(scenario),'REQUEST_CONFLICT','Simulation ID already has another scenario.')
            return json.loads(old[1])
        db.execute('INSERT INTO replay VALUES (1,?,?)',(encode(scenario),encode(state)))
    return state


def read_run(db):
    row = db.execute('SELECT scenario,state FROM replay WHERE id=1').fetchone()
    require(row is not None, 'SIMULATION_MISSING','Simulation does not exist.')
    return json.loads(row[0]),json.loads(row[1])


def save_run(db, state):
    db.execute('UPDATE replay SET state=? WHERE id=1',(encode(state),))
