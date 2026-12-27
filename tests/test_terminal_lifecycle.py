import contextlib
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import test_bridge as fixtures
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.terminals import Terminals
from linux_mt5.bridge.windows_process import same_process, terminal_lifecycle
from linux_mt5.bridge import worker
from linux_mt5.bridge.executor import BrokerExecutor
from linux_mt5.bridge.accounts import BrokerAccounts
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError


class FakeProcesses:
    def __init__(self):
        self.processes = []
        self.starts = 0
        self.stops = []
        self.pending = False

    def find(self, path):
        return [dict(p) for p in self.processes]

    def start(self, path):
        self.starts += 1
        process = {'pid': 100 + self.starts, 'created': str(1000 + self.starts), 'path': path}
        self.processes = [process]
        return dict(process)

    def stop(self, expected, force, timeout):
        if self.processes and not same_process(self.processes[0], expected):
            raise ValueError('PROCESS_IDENTITY_MISMATCH')
        self.stops.append((dict(expected), force))
        if self.pending and not force:
            return False
        self.processes = []
        return True


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        fixtures.BridgeTests.setUp(self)
        self.api = FakeProcesses()
        self.exposure = {'state': 'exposure', 'positions': 0, 'orders': 0}
        self.fail_start_before = False
        self.fail_start_after = False
        self.operations = []
        outer = self
        class LifecycleWorker:
            def __init__(self, command):
                pass
            def call(self, request, timeout=25):
                path, identity, operation, payload = request
                outer.operations.append(operation)
                if operation in ('exposure', 'terminal_exposure'):
                    return outer.exposure
                if operation == 'terminal_start' and outer.fail_start_before:
                    raise TimeoutError()
                result = terminal_lifecycle(operation, path, payload, api=outer.api)
                if operation == 'terminal_start' and outer.fail_start_after:
                    raise TimeoutError()
                return result
            def close(self):
                pass
        self.factory = LifecycleWorker
        self.b = Bridge(self.home, self.config, worker_factory=self.factory)
        BrokerAccounts(self.b).register_terminal('T01', 'C:\\User\\terminal64.exe')
        self.terminals = Terminals(self.b)

    def tearDown(self):
        self.b.close()
        fixtures.BridgeTests.tearDown(self)

    def assert_code(self, code, function):
        with self.assertRaises(TradeError) as error:
            function()
        self.assertEqual(code, error.exception.code)

    def test_start_is_idempotent_and_status_tracks_owned_windows_identity(self):
        first = self.terminals.start('T01')
        self.assertEqual('running', first['status'])
        self.assertTrue(first['managed'])
        self.assertFalse(first['broker_connection_checked'])
        self.assertTrue(self.terminals.start('T01')['already_running'])
        self.assertEqual(1, self.api.starts)
        self.assertEqual(101, self.terminals.status('T01')['processes'][0]['pid'])

    def test_systemd_restart_resumes_boot_scoped_shutdown_hold(self):
        self.terminals.start('T01')
        stopped = self.terminals.stop('T01', mode='shutdown')
        self.assertEqual('stopped', stopped['status'])
        self.assertEqual('shutdown', stopped['desired']['hold_reason'])
        restarted = self.terminals.start('T01', require_managed=True, systemd_restart=True)
        self.assertEqual('running', restarted['status'])
        self.assertTrue(restarted['managed'])
        self.assertIsNone(restarted['desired']['hold_reason'])
        self.assertEqual(2, self.api.starts)

    def test_systemd_restart_cannot_override_persistent_manual_stop(self):
        self.terminals.start('T01')
        stopped = self.terminals.stop('T01', mode='persistent')
        self.assertEqual('stopped', stopped['status'])
        self.assertFalse(stopped['desired']['desired_running'])
        self.assert_code('TERMINAL_STOPPED',
                         lambda: self.terminals.start('T01', require_managed=True, systemd_restart=True))
        self.assert_code('TERMINAL_STOPPED', lambda: self.terminals.restart('T01'))
        self.assertEqual(1, self.api.starts)

    def test_ownership_survives_cli_process_restart(self):
        self.terminals.start('T01')
        self.b.close()
        self.b = Bridge(self.home, self.config, worker_factory=self.factory)
        self.terminals = Terminals(self.b)
        self.assertTrue(self.terminals.status('T01')['managed'])
        self.assertEqual('stopped', self.terminals.stop('T01')['status'])

    def test_existing_process_requires_explicit_adoption(self):
        self.api.processes = [{'pid': 44, 'created': '12345', 'path': 'C:\\User\\terminal64.exe'}]
        self.assertFalse(self.terminals.status('T01')['managed'])
        self.assertFalse(self.terminals.start('T01')['managed'])
        self.assert_code('TERMINAL_UNMANAGED', lambda: self.terminals.stop('T01', force=True))
        self.assertTrue(self.terminals.adopt('T01')['managed'])
        self.assertEqual('stopped', self.terminals.stop('T01')['status'])
        self.assertEqual(0, self.api.starts)

    def test_reused_pid_or_changed_executable_is_never_stopped(self):
        self.terminals.start('T01')
        self.api.processes[0]['created'] = '999999'
        self.assert_code('TERMINAL_UNMANAGED', lambda: self.terminals.stop('T01', force=True))
        self.assertEqual([], self.api.stops)
        with self.assertRaises(ValueError):
            terminal_lifecycle('terminal_stop', 'C:\\User\\terminal64.exe',
                {'expected': {'pid': 101, 'created': '1001', 'path': 'C:\\Other\\terminal64.exe'}}, api=self.api)
        self.assertEqual([], self.api.stops)

    def test_pending_stop_prevents_restart_and_force_is_explicit(self):
        self.terminals.start('T01')
        self.api.pending = True
        self.assert_code('TERMINAL_STOP_PENDING', lambda: self.terminals.restart('T01'))
        self.assertEqual(1, self.api.starts)
        result = self.terminals.restart('T01', force=True)
        self.assertEqual('running', result['status'])
        self.assertEqual(2, self.api.starts)
        self.assertTrue(self.api.stops[-1][1])

    def test_positions_or_orders_block_default_stop(self):
        self.terminals.start('T01')
        for positions, orders in ((1, 0), (0, 1)):
            self.exposure = {'state': 'exposure', 'positions': positions, 'orders': orders}
            self.assert_code('ACCOUNT_BUSY', lambda: self.terminals.stop('T01'))
        self.assertEqual([], self.api.stops)

    def test_explicit_exposure_override_does_not_close_positions(self):
        self.terminals.start('T01')
        self.exposure = {'state': 'exposure', 'positions': 1, 'orders': 0}
        result = self.terminals.stop('T01', skip_exposure=True)
        self.assertEqual('stopped', result['status'])
        self.assertTrue(result['exposure_check_skipped'])
        self.assertEqual(1, self.exposure['positions'])
        self.assertNotIn('close', self.operations)

    def test_unknown_trade_operation_still_blocks_exposure_override(self):
        self.terminals.start('T01')
        BrokerExecutor(self.b)
        self.b.store.db.execute('INSERT INTO broker_jobs VALUES(?,?,?,?,?,?)', ('unknown', 'USER', '{}', '{}', 'unknown', '{}'))
        self.assert_code('ACCOUNT_UNRESOLVED', lambda: self.terminals.stop('T01', skip_exposure=True, force=True))
        self.assertEqual([], self.api.stops)

    def test_unknown_start_is_not_replayed_and_can_be_explicitly_adopted(self):
        self.fail_start_after = True
        self.assert_code('TERMINAL_CONTROL_UNCONFIRMED', lambda: self.terminals.start('T01'))
        self.assertEqual(1, self.api.starts)
        self.fail_start_after = False
        self.assertFalse(self.terminals.start('T01')['managed'])
        self.assertTrue(self.terminals.adopt('T01')['managed'])
        self.assertEqual(1, self.api.starts)

    def test_unknown_empty_start_requires_explicit_reset(self):
        self.fail_start_before = True
        self.assert_code('TERMINAL_CONTROL_UNCONFIRMED', lambda: self.terminals.start('T01'))
        self.fail_start_before = False
        self.assertEqual('unknown', self.terminals.status('T01')['status'])
        self.assert_code('TERMINAL_START_UNCONFIRMED', lambda: self.terminals.start('T01'))
        self.assertEqual('stopped', self.terminals.reset('T01')['status'])
        self.assertTrue(self.terminals.start('T01')['managed'])
        self.assert_code('TERMINAL_RUNNING', lambda: self.terminals.reset('T01'))

    def test_unassigned_terminal_uses_existing_session_exposure_query(self):
        BrokerAccounts(self.b).unassign('USER')
        self.terminals.start('T01')
        self.assertEqual('stopped', self.terminals.stop('T01')['status'])
        self.assertIn('terminal_exposure', self.operations)

    def test_runtime_changes_require_explicit_re_adoption(self):
        self.terminals.start('T01')
        with patch.dict('os.environ', WINEPREFIX=str(self.home/'another-prefix')):
            other_runtime = Terminals(self.b)
            self.assertFalse(other_runtime.status('T01')['managed'])
            self.assert_code('TERMINAL_UNMANAGED', lambda: other_runtime.stop('T01'))

    def test_execution_lock_prevents_concurrent_lifecycle_operation(self):
        other = Bridge(self.home, self.config, worker_factory=self.factory)
        try:
            with self.b.terminal_lock('executor:C:\\User\\terminal64.exe'):
                self.assert_code('TERMINAL_BUSY', lambda: Terminals(other).start('T01'))
            self.assertEqual(0, self.api.starts)
        finally:
            other.close()

    def test_duplicate_matching_processes_are_not_implicitly_selected(self):
        self.api.processes = [{'pid': p, 'created': str(p), 'path': 'C:\\User\\terminal64.exe'} for p in (1, 2)]
        self.assertEqual('ambiguous', self.terminals.status('T01')['status'])
        self.assert_code('DUPLICATE_TERMINAL', lambda: self.terminals.start('T01'))
        self.assert_code('PROCESS_IDENTITY_UNVERIFIED', lambda: self.terminals.adopt('T01'))
        self.assertEqual([], self.api.stops)

    def test_cli_routes_start_status_restart_stop(self):
        self.b.close()
        def factory(*args):
            return Bridge(*args, worker_factory=self.factory)
        prefix = ['--backend', 'mt5', '--home', str(self.home), '--bridge-config', str(self.config)]
        with patch('linux_mt5.bridge.client.Bridge', side_effect=factory):
            for operation, status in (('start', 'running'), ('status', 'running'), ('restart', 'running'), ('stop', 'stopped')):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code = main(prefix + ['mt5', 'terminal', operation, 'T01'])
                self.assertEqual(0, code, out.getvalue())
                self.assertEqual(status, json.loads(out.getvalue())['data']['status'])

    def test_worker_process_operations_do_not_import_or_initialize_mt5(self):
        req = ['C:\\User\\terminal64.exe', {}, 'terminal_status', {}]
        stdin = SimpleNamespace(buffer=io.BytesIO((json.dumps(req)+'\n').encode()))
        with patch.object(worker, 'process_control', return_value={'state': 'observed', 'processes': []}) as handler:
            with patch.object(worker.sys, 'stdin', stdin), contextlib.redirect_stdout(io.StringIO()) as out:
                worker.serve()
        handler.assert_called_once()
        self.assertEqual([], json.loads(out.getvalue())['processes'])

    def test_running_managed_terminal_cannot_be_unregistered(self):
        BrokerAccounts(self.b).unassign('USER')
        self.terminals.start('T01')
        self.assert_code('TERMINAL_MANAGED', lambda: BrokerAccounts(self.b).remove_terminal('T01'))
        self.terminals.stop('T01')
        self.assertFalse(BrokerAccounts(self.b).remove_terminal('T01')['files_deleted'])


class StartupReceiptTests(unittest.TestCase):
    def settle(self, samples, membership):
        from linux_mt5.bridge.windows_process import settle_launch

        elapsed = [0.0]
        def sleep(seconds):
            elapsed[0] += seconds
        return settle_launch("terminal", lambda _: samples(elapsed[0]), membership,
                             clock=lambda: elapsed[0], sleep=sleep)

    def test_registered_launch_child_can_replace_initial_process_before_receipt(self):
        initial = {'pid': 996, 'created': '10', 'path': 'terminal'}
        replacement = {'pid': 1012, 'created': '20', 'path': 'terminal'}
        observed = self.settle(lambda now: [initial if now < 4.75 else replacement],
                               lambda process: process in (initial, replacement))
        self.assertEqual(observed, replacement)

    def test_process_outside_launch_job_cannot_receive_receipt(self):
        outsider = {'pid': 1012, 'created': '20', 'path': 'terminal'}
        with self.assertRaisesRegex(ValueError, 'TERMINAL_START_UNCONFIRMED'):
            self.settle(lambda _: [outsider], lambda _: False)

    def test_process_that_exits_during_membership_check_restarts_observation(self):
        initial = {'pid': 996, 'created': '10', 'path': 'terminal'}
        replacement = {'pid': 1012, 'created': '20', 'path': 'terminal'}
        observed = self.settle(lambda now: [initial if now < .5 else replacement],
                               lambda process: True if process == replacement else None)
        self.assertEqual(observed, replacement)

    def test_duplicate_inventory_fails_closed_even_if_both_are_job_members(self):
        processes = [{'pid': pid, 'created': str(pid), 'path': 'terminal'} for pid in (1, 2)]
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_TERMINAL'):
            self.settle(lambda _: processes, lambda _: True)

    def test_short_overlap_of_proven_launch_members_can_settle(self):
        initial = {'pid': 996, 'created': '10', 'path': 'terminal'}
        replacement = {'pid': 1012, 'created': '20', 'path': 'terminal'}
        observed = self.settle(lambda now: [initial, replacement] if now < 1 else [replacement],
                               lambda _: True)
        self.assertEqual(observed, replacement)
