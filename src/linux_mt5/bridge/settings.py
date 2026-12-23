"""Locked, atomic metadata configuration. Password values never belong here."""
from contextlib import contextmanager
from copy import deepcopy
import fcntl
import hashlib
import json
import ntpath
import os
from pathlib import Path
import re
import tempfile
from ..contracts import TradeError, identifier, require, positive
from ..units.data import encode


def terminal_key(value):
    require(isinstance(value, str) and ntpath.isabs(value) and ntpath.basename(value).lower() == 'terminal64.exe',
            'TERMINAL_PATH', 'Provide an absolute Windows path to terminal64.exe.')
    return ntpath.normcase(ntpath.normpath(value))


def runtime_identity(config, config_path):
    prefix = str(Path(os.environ.get('WINEPREFIX', str(Path.home() / '.wine'))).resolve())
    return hashlib.sha256(encode([config['command'], str(config_path), prefix]).encode()).hexdigest()


def validate(data):
    require(isinstance(data, dict) and isinstance(data.get('accounts'), dict)
            and isinstance(data.get('command'), list) and data['command']
            and all(isinstance(v, str) and v for v in data['command']), 'BRIDGE_CONFIG', 'Invalid bridge configuration.')
    assigned, identities, paths = set(), set(), set()
    require(isinstance(data.get('terminals', {}), dict), 'BRIDGE_CONFIG', 'Invalid terminal registry.')
    for name, value in data.get('terminals', {}).items():
        identifier(name)
        key = terminal_key(value['path'])
        require(key not in paths, 'TERMINAL_EXISTS', 'Terminal path already registered.')
        paths.add(key)
    for alias, value in data['accounts'].items():
        identifier(alias)
        require(isinstance(value, dict) and str(value.get('login', '')).isdigit()
                and isinstance(value.get('server'), str) and value['server']
                and isinstance(value.get('password_env'), str)
                and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', value['password_env']), 'BRIDGE_CONFIG', 'Invalid account metadata.')
        identity = (int(value['login']), value['server'])
        require(identity not in identities, 'ACCOUNT_EXISTS', 'Account identity is already registered.')
        identities.add(identity)
        require(type(value.get('dry_run', False)) is bool, 'BRIDGE_CONFIG', 'dry_run must be boolean.')
        if "daily_rules" in value:
            from .daily import daily_policy
            daily_policy(value["daily_rules"])
        if value.get('terminal') is not None:
            key = terminal_key(value['terminal'])
            require(key not in assigned, 'TERMINAL_ASSIGNED', 'Terminal already assigned to another account.')
            assigned.add(key)
    from .time_policy import tm_thresholds, tm_profile
    tm_thresholds(data.get('clock_policy'))
    for value in data['accounts'].values():
        tm_profile(value)
        require(type(value.get('time_revision',0)) is int and value.get('time_revision',0)>=0,
                'TIME_PROFILE_INVALID','Invalid time configuration revision.')
    if 'risk_percent' in data:
        require(positive(data['risk_percent'], 'risk_percent') <= 100, 'RISK_POLICY', 'risk_percent must be <=100.')
    return data


def initialize(path, command, risk_percent=None):
    data = {'command': command, 'accounts': {}, 'terminals': {}}
    if risk_percent is not None:
        data['risk_percent'] = str(positive(risk_percent, 'risk_percent'))
    validate(data)
    path = Path(path).absolute()
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, path)  # Atomic no-overwrite publication of the complete file.
        except FileExistsError:
            raise TradeError('CONFIG_EXISTS', 'Configuration already exists.') from None
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        os.unlink(temporary)
    return {'status': 'initialized', 'config': str(path)}


class Settings:
    def __init__(self, path):
        self.path = Path(path).resolve(strict=True)
        self.lock = (self.path.parent / (self.path.name + '.lock')).open('a')
        try:
            fcntl.flock(self.lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            self.data = validate(json.loads(self.path.read_text()))
        except BlockingIOError:
            self.close()
            raise TradeError('CONFIG_BUSY', 'Configuration is being edited by another process.') from None
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.lock is not None:
            self.lock.close()
            self.lock = None

    @contextmanager
    def edit(self):
        require(self.lock is not None, 'CONFIG_CLOSED', 'Reopen the configuration.')
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.close()
            raise TradeError('CONFIG_BUSY', 'Another process is using this configuration. Retry after it completes.') from None
        temporary = None
        try:
            require(json.loads(self.path.read_text()) == self.data, 'CONFIG_CHANGED', 'Configuration changed externally. Reopen it.')
            candidate = deepcopy(self.data)
            yield candidate
            validate(candidate)
            descriptor, temporary = tempfile.mkstemp(prefix=self.path.name + '.', dir=self.path.parent)
            with os.fdopen(descriptor, 'w') as stream:
                stream.write(json.dumps(candidate, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            temporary = None
            directory = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
            self.data = candidate
        finally:
            if temporary is not None:
                os.unlink(temporary)
            fcntl.flock(self.lock, fcntl.LOCK_SH)
