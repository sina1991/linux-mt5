"""Terminal lifecycle coordinated with execution locks and persisted Windows identity."""
import os
import json
from ..contracts import TradeError, require
from ..units.data import encode
from ..units.reservations import check_reservation
from .accounts import BrokerAccounts
from .settings import terminal_key, runtime_identity
from .startup import boot_identity, coordinated_lock, lifecycle_status, startup_wait
from .windows_process import same_process
from .evidence import time_rejected
from .desired_state import read_desired, change_desired
from .terminal_policy import denied


class Terminals:
    def __init__(self, bridge):
        self.bridge, self.store = bridge, bridge.store
        self.accounts = BrokerAccounts(bridge)
        self.store.db.execute('CREATE TABLE IF NOT EXISTS terminal_processes(path TEXT PRIMARY KEY, record TEXT NOT NULL)')
        self.boot = boot_identity()
        self.uid = os.geteuid()
        self.runtime = runtime_identity(bridge.config, bridge.settings.path)

    def path(self, terminal_id):
        entry = self.bridge.config.get('terminals', {}).get(terminal_id)
        require(entry is not None, 'TERMINAL_NOT_FOUND', 'Register this installed Terminal path first.')
        return entry['path']

    def record(self, path):
        row = self.store.db.execute('SELECT record FROM terminal_processes WHERE path=?', (terminal_key(path),)).fetchone()
        return json.loads(row[0]) if row else {}

    def desired(self, path):
        return read_desired(self.store, path, self.record(path), self.boot)

    def set_desired(self, path, action, **options):
        # Caller holds executor and transport locks for this path.
        return change_desired(self.store, path, self.record(path), self.boot, action, **options)

    def configure(self, terminal_id, switch, value):
        path = self.path(terminal_id)
        with coordinated_lock(self.bridge, path):
            if switch == 'enabled' and value is False:
                state = self.inspect(terminal_id, path)
                require(state['status'] == 'stopped' and self.record(path).get('phase') not in
                        ('starting', 'unknown', 'stopping', 'stop_pending'),
                        'TERMINAL_DISABLE_REQUIRES_STOP', 'Stop safely before disabling.')
                self.local_idle(path)
            desired = self.set_desired(path, 'configure', switch=switch, value=value)
            return dict(terminal_id=terminal_id, desired=desired, process_changed=False,
                        broker_connection_checked=False)

    def save(self, path, phase, identity=None, action=None):
        record = {'runtime': self.runtime, 'boot_id': self.boot, 'runtime_uid': self.uid,
                  'phase': phase, 'identity': identity or {}, 'action': action}
        with self.store.transaction():
            self.store.db.execute('INSERT INTO terminal_processes VALUES(?,?) ON CONFLICT(path) DO UPDATE SET record=excluded.record',
                                  (terminal_key(path), encode(record)))
        return record

    def call(self, path, operation, payload=None):
        result = self.bridge.terminal_request(path, operation, payload)
        require('failure' not in result, 'TERMINAL_CONTROL', 'Worker failed to verify process control: ' + str(result.get('failure', '')))
        return result

    def inspect(self, terminal_id, path):
        result = self.call(path, 'terminal_status')
        processes = result.get('processes')
        require(result.get('state') == 'observed' and isinstance(processes, list), 'PROCESS_INVENTORY_UNVERIFIED', 'Invalid process inventory.')
        for process in processes:
            require(isinstance(process, dict) and type(process.get('pid')) is int and process['pid'] > 0
                    and isinstance(process.get('created'), str) and process['created'].isdigit()
                    and terminal_key(process.get('path')) == terminal_key(path), 'PROCESS_IDENTITY_UNVERIFIED', 'Invalid process identity.')
        record = self.record(path)
        owned = (record.get('runtime') == self.runtime and self.boot is not None
                 and record.get('boot_id') == self.boot and record.get('runtime_uid') == self.uid
                 and len(processes) == 1 and same_process(processes[0], record.get('identity', {})))
        status = 'ambiguous' if len(processes) > 1 else 'running' if processes else 'stopped'
        if not processes and record.get('phase') in ('starting', 'unknown') and record.get('action') == 'start':
            status = 'unknown'
        return {'terminal_id': terminal_id, 'path': path, 'status': status, 'managed': bool(owned),
                'processes': processes, 'last_operation': record.get('phase'), 'broker_connection_checked': False,
                'lifecycle_status': lifecycle_status(record, processes, self.runtime, self.boot, self.uid, owned),
                'boot_id': self.boot, 'record_boot_id': record.get('boot_id'),
                'runtime_matches': record.get('runtime') == self.runtime and record.get('runtime_uid') == self.uid,
                'binary_exists': result.get('binary_exists'), 'desired': self.desired(path)}

    def status(self, terminal_id):
        path = self.path(terminal_id)
        with self.bridge.terminal_lock('executor:' + path), self.bridge.terminal_lock(path):
            return self.inspect(terminal_id, path)

    def event(self, operation, terminal_id):
        with self.store.transaction():
            self.store.event('terminal.' + operation, {'terminal_id': terminal_id})

    def start_locked(self, terminal_id, path, *, require_managed=False, purpose='explicit', systemd_restart=False):
        reason = denied(self.desired(path), self.boot, purpose)
        if purpose == 'autostart' and reason in ('TERMINAL_DISABLED', 'TERMINAL_NOT_READY',
                                                  'TERMINAL_STOPPED', 'TERMINAL_AUTOSTART_DISABLED'):
            return dict(terminal_id=terminal_id, status='skipped', stop_reason=reason,
                        desired=self.desired(path), broker_connection_checked=False)
        require(reason is None, reason or 'TERMINAL_POLICY_INVALID', 'Desired state does not authorize startup.')
        record = self.record(path)
        desired = self.desired(path)
        if (systemd_restart and purpose == 'explicit' and record.get('phase') == 'stopped'
                and record.get('action') == 'stop' and not desired['desired_running']
                and desired.get('hold_reason') is None):
            require(False, 'TERMINAL_STOPPED',
                    'A persistent manual stop requires an explicit ownership reset before restart.')
        if purpose != 'explicit':
            require(record.get('runtime') == self.runtime and record.get('runtime_uid') == self.uid,
                    'TERMINAL_IDENTITY_UNVERIFIED', 'Automatic start requires a known lifecycle runtime.')
            require_managed = True
        state = self.inspect(terminal_id, path)
        require(state['status'] != 'ambiguous', 'DUPLICATE_TERMINAL', 'Multiple Terminal processes match this path.')
        if state['status'] == 'running':
            uncertain = record.get('phase') in ('starting', 'unknown', 'stopping', 'stop_pending')
            if uncertain:
                require(not require_managed, 'TERMINAL_START_UNCONFIRMED', 'Review the unresolved lifecycle receipt.')
                return state | {'already_running': True}
            require(not require_managed or state['managed'], 'TERMINAL_UNMANAGED', 'Explicitly adopt the verified process first.')
            # Never erase a stale or uncertain creation receipt or silently adopt.
            if state['managed'] or record.get('phase') in (None, 'stopped', 'observed_running'):
                self.save(path, 'running' if state['managed'] else 'observed_running',
                          state['processes'][0] if state['managed'] else None, 'start')
            observed = self.inspect(terminal_id, path)
            if purpose == 'explicit' and observed['managed']:
                observed['desired'] = self.set_desired(path, 'resume')
            return observed | {'already_running': True}
        require(state['status'] != 'unknown' and record.get('phase') not in ('starting', 'unknown', 'stopping', 'stop_pending'),
                'TERMINAL_START_UNCONFIRMED', 'Inspect status, then explicitly reset ownership if no process is present.')
        require(state.get('binary_exists') is not False, 'TERMINAL_BINARY_NOT_FOUND', 'Registered executable is missing.')
        require(self.boot is not None, 'BOOT_ID_UNAVAILABLE', 'Cannot record a verified boot identity.')
        self.save(path, 'starting', action='start')
        try:
            response = self.call(path, 'terminal_start')
            processes = response.get('processes', [])
            require(response.get('created') is True and response.get('state') == 'running' and isinstance(processes, list) and len(processes) == 1,
                    'TERMINAL_START_UNCONFIRMED', 'No exclusive process creation receipt. Inspect and adopt explicitly if necessary.')
            identity = processes[0]
            require(type(identity.get('pid')) is int and identity['pid'] > 0 and isinstance(identity.get('created'), str)
                    and identity['created'].isdigit() and terminal_key(identity.get('path')) == terminal_key(path),
                    'PROCESS_IDENTITY_UNVERIFIED', 'Invalid process creation receipt.')
        except BaseException:
            self.save(path, 'unknown', action='start')
            raise
        self.save(path, 'running', identity, 'start')
        self.event('started', terminal_id)
        observed = self.inspect(terminal_id, path)
        require(not require_managed or observed['managed'], 'TERMINAL_START_UNCONFIRMED', 'Creation receipt no longer matches process inventory.')
        if observed['managed'] and purpose == 'explicit':
            observed['desired'] = self.set_desired(path, 'resume')
        return observed

    def start(self, terminal_id, *, require_managed=False, autostart=False, systemd_restart=False):
        path = self.path(terminal_id)
        with coordinated_lock(self.bridge, path, startup_wait()):
            return self.start_locked(terminal_id, path, require_managed=require_managed or autostart or systemd_restart,
                                     purpose='autostart' if autostart else 'explicit',
                                     systemd_restart=systemd_restart)

    def adopt(self, terminal_id):
        path = self.path(terminal_id)
        with self.bridge.terminal_lock('executor:' + path), self.bridge.terminal_lock(path):
            require(self.boot is not None, 'BOOT_ID_UNAVAILABLE', 'Cannot record a verified boot identity.')
            state = self.inspect(terminal_id, path)
            require(state['status'] == 'running' and len(state['processes']) == 1,
                    'PROCESS_IDENTITY_UNVERIFIED', 'Adopt requires exactly one observed process matching the registered path.')
            self.save(path, 'running', state['processes'][0], 'adopt')
            self.event('adopted', terminal_id)
            return self.inspect(terminal_id, path)

    def reset(self, terminal_id):
        path = self.path(terminal_id)
        with self.bridge.terminal_lock('executor:' + path), self.bridge.terminal_lock(path):
            state = self.inspect(terminal_id, path)
            require(not state['processes'], 'TERMINAL_RUNNING', 'Reset requires an empty verified process inventory.')
            self.local_idle(path)
            self.set_desired(path, 'persistent')
            self.save(path, 'stopped', action='reset')
            self.event('ownership_reset', terminal_id)
            return self.inspect(terminal_id, path)

    def assigned(self, path):
        return [a['account_id'] for a in self.accounts.list()
                if a.get('terminal') is not None and terminal_key(a['terminal']) == terminal_key(path)]

    def local_idle(self, path):
        # No broker attachment when a process is absent. Reservations and uncertain
        # operations cannot be bypassed even by an explicit remote-exposure override.
        for alias in self.assigned(path):
            check_reservation(self.store, alias, None)
            if self.accounts._exists('broker_jobs'):
                require(not self.store.db.execute("SELECT 1 FROM broker_jobs WHERE account=? AND state IN ('unknown','review')", (alias,)).fetchone(),
                        'ACCOUNT_UNRESOLVED', 'Resolve uncertain execution first.')
            for row in self.store.db.execute('SELECT payload,result FROM broker_requests'):
                if json.loads(row['payload'])['account_id'] == alias:
                    result = json.loads(row['result'])
                    require(result.get('state') in ('filled', 'closed') or time_rejected(result),
                            'ACCOUNT_UNRESOLVED', 'Resolve uncertain transport operations first.')

    def idle(self, path, skip_exposure):
        assigned = self.assigned(path)
        if skip_exposure:
            self.local_idle(path)
            return
        for alias in assigned:
            self.accounts.idle(alias)
        if not assigned:
            result = self.call(path, 'terminal_exposure')
            require(result.get('state') == 'exposure' and type(result.get('positions')) is int and type(result.get('orders')) is int,
                    'EXPOSURE_UNVERIFIED', 'Cannot verify Terminal exposure.')
            require(result['positions'] == result['orders'] == 0, 'ACCOUNT_BUSY', 'Terminal has positions or pending orders.')

    def stop_locked(self, terminal_id, path, force, skip_exposure, mode='persistent'):
        require(mode in ('persistent', 'temporary', 'shutdown', 'restart'),
                'TERMINAL_POLICY_INVALID', 'Invalid stop mode.')
        state = self.inspect(terminal_id, path)
        record = self.record(path)
        action = 'stop' if mode == 'persistent' else mode
        if state['status'] == 'stopped':
            require(record.get('phase') not in ('starting', 'unknown', 'stopping', 'stop_pending'),
                    'TERMINAL_STOP_UNCONFIRMED', 'Review the unresolved receipt; do not overwrite it.')
            self.local_idle(path)
            if mode != 'persistent' and record.get('phase') == 'stopped' and record.get('action') == 'stop' and not self.desired(path)['desired_running']:
                # A subsequent service shutdown is not a new operator decision.
                return dict(state, already_stopped=True)
            desired = self.set_desired(path, mode)
            self.save(path, 'stopped', action=action)
            return dict(state, desired=desired, last_operation='stopped', already_stopped=True,
                        lifecycle_status='manually_stopped' if not desired['desired_running'] else 'missing')
        require(state['status'] == 'running' and state['managed'], 'TERMINAL_UNMANAGED', 'Only a positively identified managed process can be stopped.')
        require(record.get('phase') not in ('starting', 'unknown'), 'TERMINAL_STOP_UNCONFIRMED',
                'Review the unresolved receipt; do not overwrite it.')
        self.idle(path, skip_exposure)
        # Persist intent only after exposure checks, before any process-stop dispatch.
        desired = self.set_desired(path, mode)
        identity = state['processes'][0]
        self.save(path, 'stopping', identity, action)
        try:
            result = self.call(path, 'terminal_stop', {'expected': identity, 'force': force, 'timeout': 5})
            require(result.get('state') in ('stopped', 'stop_pending'), 'TERMINAL_STOP_UNCONFIRMED', 'No confirmed process-stop result.')
        except BaseException:
            self.save(path, 'unknown', identity, action)
            raise
        observed = self.inspect(terminal_id, path)
        if observed['status'] == 'stopped':
            self.save(path, 'stopped', identity, action)
            self.event('stopped', terminal_id)
            return observed | {'desired': desired, 'last_operation': 'stopped', 'exposure_check_skipped': skip_exposure,
                               'lifecycle_status': 'manually_stopped' if not desired['desired_running'] else 'missing'}
        self.save(path, 'stop_pending', identity, action)
        return observed | {'status': 'stop_pending', 'desired': desired, 'last_operation': 'stop_pending', 'exposure_check_skipped': skip_exposure}

    def stop(self, terminal_id, *, force=False, skip_exposure=False, mode='persistent'):
        path = self.path(terminal_id)
        with coordinated_lock(self.bridge, path):
            return self.stop_locked(terminal_id, path, force, skip_exposure, mode)

    def restart(self, terminal_id, *, force=False, skip_exposure=False):
        path = self.path(terminal_id)
        with self.bridge.terminal_lock('executor:' + path), self.bridge.terminal_lock(path):
            record = self.record(path)
            desired = self.desired(path)
            if (record.get('phase') == 'stopped' and record.get('action') == 'stop'
                    and not desired['desired_running'] and desired.get('hold_reason') is None):
                require(False, 'TERMINAL_STOPPED',
                        'A persistent manual stop blocks restart until an explicit ownership reset.')
            reason = denied(desired, self.boot, 'explicit')
            require(reason is None, reason or 'TERMINAL_POLICY_INVALID', 'Desired state does not authorize restart.')
            stopped = self.stop_locked(terminal_id, path, force, skip_exposure, 'restart')
            require(stopped['status'] == 'stopped', 'TERMINAL_STOP_PENDING', 'Restart waits for confirmed process exit.')
            return self.start_locked(terminal_id, path)
