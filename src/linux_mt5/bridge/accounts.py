"""Broker account metadata and exclusive assignment managed through CLI."""
import json
import ntpath
import re
import time
from ..contracts import identifier, require
from .settings import terminal_key
from .evidence import time_rejected, rejected


class BrokerAccounts:
    def __init__(self, bridge):
        self.bridge = bridge

    def get(self, alias):
        entry = self.bridge.config['accounts'].get(alias)
        require(entry is not None, 'ACCOUNT_NOT_FOUND', 'Unknown configured account.')
        return dict(entry, account_id=alias)

    def list(self):
        return [self.get(alias) for alias in sorted(self.bridge.config['accounts'])]

    def _exists(self, table):
        return self.bridge.store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()

    def idle(self, alias):
        entry = self.get(alias)
        store = self.bridge.store
        from ..units.reservations import check_reservation
        check_reservation(store, alias, None)
        if self._exists('broker_jobs'):
            require(not store.db.execute("SELECT 1 FROM broker_jobs WHERE account=? AND state IN ('unknown','review')", (alias,)).fetchone(),
                    'ACCOUNT_UNRESOLVED', 'Resolve uncertain execution before changing the account.')
        for row in store.db.execute('SELECT id,payload,result FROM broker_requests'):
            payload, result = json.loads(row['payload']), json.loads(row['result'])
            if payload['account_id'] == alias:
                resolved = store.state('resolved-transport:'+row['id'])=={k:row[k] for k in ('payload','result')}
                require(result.get('state') in ('filled', 'closed') or time_rejected(result)
                        or rejected(result) or resolved, 'ACCOUNT_UNRESOLVED', 'An uncertain transport operation remains.')
        if entry.get('terminal') is not None:
            result = self.bridge.request(alias, 'exposure')
            require(result.get('state') == 'exposure' and type(result.get('positions')) is int
                    and type(result.get('orders')) is int, 'EXPOSURE_UNVERIFIED', 'Cannot verify account exposure.')
            require(result['positions'] == 0 and result['orders'] == 0, 'ACCOUNT_BUSY', 'Account has positions or pending orders.')

    def _commit(self, kind, alias, change):
        with self.bridge.settings.edit() as data:
            change(data)
        self.bridge.config = self.bridge.settings.data
        with self.bridge.store.transaction():
            self.bridge.store.event(kind, {('terminal_id' if '.terminal.' in kind else 'account_id'): alias})

    def resolve_terminal(self, value, data=None):
        data = self.bridge.config if data is None else data
        terminal = data.get('terminals', {}).get(value)
        path = terminal['path'] if terminal else value
        terminal_key(path)
        return ntpath.normpath(path)

    def add(self, alias, login, server, password_env, terminal=None):
        identifier(alias)
        require(isinstance(login, str) and login.isdigit(), 'INVALID_LOGIN', 'Login must contain digits.')
        require(isinstance(server, str) and bool(server.strip()), 'INVALID_SERVER', 'Provide the Broker server.')
        require(isinstance(password_env, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', password_env),
                'CREDENTIAL_REFERENCE', 'Provide --password-env with an environment variable name.')
        def change(data):
            require(alias not in data['accounts'], 'ACCOUNT_EXISTS', 'Alias already registered.')
            path = self.resolve_terminal(terminal, data) if terminal else None
            data['accounts'][alias] = {'login': str(int(login)), 'server': server, 'password_env': password_env, 'terminal': path}
        self._commit('broker.account.added', alias, change)
        return self.get(alias)

    def dry_run(self, alias, mode):
        require(mode in ('show','on','off'), 'CLI_USAGE', 'Choose show, on or off.')
        entry = self.get(alias)
        if mode != 'show' and entry.get('dry_run', False) != (mode=='on'):
            def change(data):
                from ..units.reservations import check_reservation
                check_reservation(self.bridge.store, alias, None)
                if self._exists('broker_jobs'):
                    require(not self.bridge.store.db.execute(
                        "SELECT 1 FROM broker_jobs WHERE account=? AND state IN ('unknown','review','filled')",
                        (alias,)).fetchone(), 'ACCOUNT_BUSY', 'Reconcile managed orders before switching mode.')
                data['accounts'][alias]['dry_run'] = mode=='on'
            self._commit('broker.account.dry_run.'+mode,alias,change)
        return dict(account_id=alias, dry_run=self.get(alias).get('dry_run',False), submitted=False)

    def remove(self, alias):
        def change(data):
            self.idle(alias)
            del data['accounts'][alias]
        self._commit('broker.account.removed', alias, change)
        return {'account_id': alias, 'status': 'removed'}

    def assign(self, alias, terminal):
        def change(data):
            self.get(alias)
            path = self.resolve_terminal(terminal, data)
            for other, entry in data['accounts'].items():
                require(other == alias or entry.get('terminal') is None or terminal_key(entry['terminal']) != terminal_key(path),
                        'TERMINAL_ASSIGNED', 'Terminal belongs to another account.')
            current = self.get(alias).get('terminal')
            if current is not None and terminal_key(current) == terminal_key(path):
                return
            self.idle(alias)
            data['accounts'][alias]['terminal'] = path
        self._commit('broker.account.assigned', alias, change)
        return self.get(alias)

    def unassign(self, alias):
        def change(data):
            self.idle(alias)
            data['accounts'][alias]['terminal'] = None
        self._commit('broker.account.unassigned', alias, change)
        return self.get(alias)

    def edit(self, alias, login=None, server=None, password_env=None):
        require(any(x is not None for x in (login, server, password_env)), 'CLI_USAGE', 'Provide metadata to edit.')
        def change(data):
            self.get(alias)
            if login is not None or server is not None:
                self.idle(alias)
            else:
                from ..units.reservations import check_reservation
                check_reservation(self.bridge.store,alias,None)
            if login is not None:
                require(login.isdigit(), 'INVALID_LOGIN', 'Login must contain digits.')
                data['accounts'][alias]['login'] = str(int(login))
            if server is not None:
                require(bool(server.strip()), 'INVALID_SERVER', 'Server cannot be empty.')
                data['accounts'][alias]['server'] = server
            if password_env is not None:
                data['accounts'][alias]['password_env'] = password_env
        self._commit('broker.account.edited', alias, change)
        return self.get(alias)

    def status(self, alias, *, record_event=True, expected_process=None):
        entry = self.get(alias)
        if entry.get('terminal') is None:
            return entry | {'connected': False, 'verified': False, 'reason': 'TERMINAL_NOT_ASSIGNED'}
        options = {} if expected_process is None else {'expected_process': expected_process}
        observed = self.bridge.request(alias, 'probe', **options)
        require('failure' not in observed and observed.get('connected') is True
                and str(observed.get('login')) == str(entry['login']) and observed.get('server') == entry['server'],
                'CONNECTION_UNVERIFIED', 'Broker did not verify this account identity.')
        result = entry | observed | {'account_id': alias, 'verified': True, 'checked_at': time.time()}
        if record_event:
            with self.bridge.store.transaction():
                self.bridge.store.event('broker.account.checked', {'account_id': alias, 'checked_at': result['checked_at']})
        return result

    def terminals(self):
        registry = dict(self.bridge.config.get('terminals', {}))
        result = [{'terminal_id': name, 'path': entry['path'], 'accounts': [a['account_id'] for a in self.list()
                   if a.get('terminal') is not None and terminal_key(a['terminal']) == terminal_key(entry['path'])]}
                  for name, entry in sorted(registry.items())]
        registered = {terminal_key(entry['path']) for entry in registry.values()}
        for account in self.list():
            if account.get('terminal') is not None and terminal_key(account['terminal']) not in registered:
                result.append({'terminal_id': None, 'path': account['terminal'], 'accounts': [account['account_id']]})
        return result

    def register_terminal(self, terminal_id, path):
        identifier(terminal_id)
        terminal_key(path)
        def change(data):
            terminals = data.setdefault('terminals', {})
            require(terminal_id not in terminals, 'TERMINAL_EXISTS', 'Terminal ID exists.')
            terminals[terminal_id] = {'path': ntpath.normpath(path)}
        self._commit('broker.terminal.registered', terminal_id, change)
        return {'terminal_id': terminal_id, 'path': ntpath.normpath(path), 'status': 'registered', 'installation_performed': False}

    def remove_terminal(self, terminal_id):
        def change(data):
            entry = data.get('terminals', {}).get(terminal_id)
            require(entry is not None, 'TERMINAL_NOT_FOUND', 'Unknown Terminal ID.')
            if self._exists('terminal_processes'):
                record = self.bridge.store.db.execute('SELECT record FROM terminal_processes WHERE path=?', (terminal_key(entry['path']),)).fetchone()
                require(record is None or json.loads(record[0]).get('phase') == 'stopped',
                        'TERMINAL_MANAGED', 'Stop the managed process or reset verified stale ownership before unregistering it.')
            require(all(a.get('terminal') is None or terminal_key(a['terminal']) != terminal_key(entry['path']) for a in data['accounts'].values()),
                    'TERMINAL_ASSIGNED', 'Unassign the Terminal before removing its registration.')
            del data['terminals'][terminal_id]
        self._commit('broker.terminal.unregistered', terminal_id, change)
        return {'terminal_id': terminal_id, 'status': 'unregistered', 'files_deleted': False}
