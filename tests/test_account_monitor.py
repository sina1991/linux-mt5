import contextlib
import io
import json
import signal
import unittest
from unittest.mock import patch
import test_bridge as fixtures
from linux_mt5.bridge.accounts import BrokerAccounts
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.monitor import Monitor
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError
from linux_mt5.units.accounts import Accounts
from linux_mt5.units.data import Store
from linux_mt5.units.mt5 import MT5


class Clock:
    def __init__(self):
        self.value = 1000.0
        self.sleeps = []
    def __call__(self):
        return self.value
    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.value += seconds


class MonitorTests(unittest.TestCase):
    def setUp(self):
        fixtures.BridgeTests.setUp(self)
        self.clock = Clock()
        self.instances, self.calls = [], []
        self.fail, self.bad_identity, self.bad_number = False, False, False
        self.mode = 2
        self.permission = True
        outer = self
        class MonitoringWorker:
            def __init__(self, command):
                self.command, self.closed = command, False
                outer.instances.append(self)
            def call(self, request, timeout=25):
                path, identity, operation, payload = request
                if operation == 'terminal_status':
                    return {'state':'observed','processes':[{'pid':123,'created':'123456','path':path}]}
                outer.calls.append((path, operation, identity.get('login')))
                if operation == 'exposure':
                    return {'state': 'exposure', 'positions': 0, 'orders': 0}
                if operation != 'probe':
                    raise AssertionError('Monitor must not submit trading operations')
                if outer.fail:
                    raise TimeoutError('test-only-secret must never be logged')
                return {'login': 'wrong' if outer.bad_identity else identity['login'], 'server': identity['server'],
                        'balance': 10000, 'equity': float('nan') if outer.bad_number else 9990,
                        'currency': 'EUR', 'trade_mode': outer.mode, 'connected': True,
                        'account_trading': outer.permission, 'expert_allowed': outer.permission,
                        'terminal_trading': outer.permission, 'python_api': True,
                        'password': 'test-only-secret'}
            def close(self):
                self.closed = True
        self.worker = MonitoringWorker
        self.factory = lambda *args: Bridge(*args, worker_factory=self.worker)
        self.monitors = []
        self.seed_terminal('T01', 'C:\\User\\terminal64.exe')

    def seed_terminal(self, name, path):
        from linux_mt5.bridge.terminals import Terminals
        b = self.factory(self.home, self.config)
        try:
            BrokerAccounts(b).register_terminal(name, path)
            terminals = Terminals(b)
            with b.terminal_lock('executor:'+path), b.terminal_lock(path):
                terminals.save(path, 'running', {'pid':123,'created':'123456','path':path}, 'start')
                terminals.set_desired(path, 'resume')
        finally:
            b.close()

    def tearDown(self):
        for monitor in self.monitors:
            monitor.close()
        fixtures.BridgeTests.tearDown(self)

    def monitor(self, **kwargs):
        monitor = Monitor(self.home, config=self.config, bridge_factory=self.factory,
                          clock=self.clock, monotonic=self.clock, sleep=self.clock.sleep, **kwargs)
        self.monitors.append(monitor)
        return monitor

    def edit(self, callback):
        bridge = self.factory(self.home, self.config)
        try:
            callback(BrokerAccounts(bridge))
        finally:
            bridge.close()

    def test_snapshot_contains_metrics_permissions_and_no_credentials(self):
        sample = self.monitor().poll('USER')[0]
        self.assertEqual('connected', sample['status'])
        self.assertEqual(9990, sample['data']['equity'])
        self.assertEqual('EUR', sample['data']['currency'])
        self.assertTrue(sample['data']['expert_allowed'])
        self.assertEqual(1000, sample['last_success_at'])
        self.assertFalse(sample['stale'])
        self.assertNotIn('password', json.dumps(sample))
        self.assertNotIn('test-only-secret', json.dumps(sample))
        self.assertEqual([('C:\\User\\terminal64.exe', 'probe', '123')], self.calls)

    def test_cache_survives_restart_and_last_does_not_connect(self):
        first = self.monitor()
        first.poll('USER')
        first.close()
        self.clock.sleep(5)
        second = self.monitor()
        before = len(self.calls)
        sample = second.last('USER')[0]
        self.assertTrue(sample['from_cache'])
        self.assertEqual(5, sample['age_seconds'])
        self.assertEqual(before, len(self.calls))
        self.clock.sleep(30)
        self.assertTrue(second.last('USER')[0]['stale'])

    def test_failure_retains_last_success_data_and_marks_it_stale(self):
        monitor = self.monitor()
        monitor.poll('USER')
        self.clock.sleep(10)
        self.fail = True
        result = monitor.poll('USER')[0]
        self.assertEqual('unavailable', result['status'])
        self.assertTrue(result['stale'])
        self.assertEqual(1000, result['last_success_at'])
        self.assertEqual(1010, result['checked_at'])
        self.assertEqual(9990, result['data']['equity'])
        self.assertEqual('BRIDGE_UNAVAILABLE', result['error']['code'])
        for row in monitor.store.db.execute('SELECT record FROM monitor_samples'):
            self.assertNotIn('test-only-secret', row[0])

    def test_exponential_backoff_caps_and_recovery_resets_failures(self):
        monitor = self.monitor(interval=10, max_backoff=40)
        self.fail = True
        for delay in (10, 20, 40, 40):
            result = monitor.poll('USER')[0]
            self.assertEqual(delay, result['next_delay'])
            self.clock.sleep(delay)
        self.fail = False
        result = monitor.poll('USER')[0]
        self.assertEqual('connected', result['status'])
        self.assertEqual(0, result['consecutive_failures'])
        self.assertEqual(10, result['next_delay'])

    def test_backoff_does_not_query_before_due(self):
        monitor = self.monitor()
        monitor.poll('USER')
        result = monitor.poll('USER')[0]
        self.assertFalse(result['polled'])
        self.assertTrue(result['from_cache'])
        self.assertEqual(1, len(self.calls))

    def test_idle_workers_are_reused_but_configuration_locks_are_released(self):
        monitor = self.monitor()
        monitor.poll('USER')
        self.edit(lambda accounts: accounts.add('SECOND', '456', 'AnyBroker', 'TEST_BRIDGE_PASSWORD', 'C:\\Second\\terminal64.exe'))
        self.seed_terminal('T02', 'C:\\Second\\terminal64.exe')
        self.clock.sleep(10)
        result = monitor.poll(all_accounts=True)
        self.assertEqual(['SECOND', 'USER'], [s['account_id'] for s in result])
        self.assertEqual(2, len(self.instances))
        self.assertFalse(self.instances[0].closed)
        monitor.close()
        self.assertTrue(all(w.closed for w in self.instances))

    def test_identity_change_invalidates_cached_balance_and_schedule(self):
        monitor = self.monitor()
        monitor.poll('USER')
        self.edit(lambda accounts: accounts.edit('USER', login='789'))
        sample = monitor.last('USER')[0]
        self.assertEqual('not_checked', sample['status'])
        self.assertIsNone(sample['data'])
        self.assertEqual('connected', monitor.poll('USER')[0]['status'])
        self.assertEqual('789', self.calls[-1][2])

    def test_credential_reference_change_invalidates_verification_cache(self):
        monitor = self.monitor()
        monitor.poll('USER')
        self.edit(lambda accounts: accounts.edit('USER', password_env='MISSING_NEW_PASSWORD'))
        self.assertIsNone(monitor.last('USER')[0]['data'])
        result = monitor.poll('USER')[0]
        self.assertEqual('CREDENTIAL_MISSING', result['error']['code'])
        self.assertIsNone(result['last_success_at'])

    def test_removed_account_is_not_resurrected_by_cached_observations(self):
        monitor = self.monitor()
        monitor.poll('USER')
        self.edit(lambda accounts: accounts.remove('USER'))
        self.assertEqual([], monitor.poll(all_accounts=True))
        self.assertTrue(self.instances[0].closed)
        with self.assertRaises(TradeError):
            monitor.last('USER')

    def test_unassigned_account_is_not_verified(self):
        monitor = self.monitor()
        self.edit(lambda accounts: accounts.unassign('USER'))
        result = monitor.poll('USER')[0]
        self.assertEqual('unavailable', result['status'])
        self.assertEqual('TERMINAL_NOT_ASSIGNED', result['error']['code'])
        self.assertIsNone(result['data'])

    def test_runtime_changes_close_worker_and_invalidate_cache(self):
        monitor = self.monitor()
        monitor.poll('USER')
        data = json.loads(self.config.read_text())
        data['command'] = ['different-windows-python']
        self.config.write_text(json.dumps(data))
        self.assertIsNone(monitor.last('USER')[0]['data'])
        monitor.poll('USER')
        self.assertTrue(self.instances[0].closed)
        self.assertEqual(1, len(self.instances))

    def test_all_account_types_and_disabled_trading_are_reported(self):
        monitor = self.monitor()
        self.permission = False
        for mode in (0, 1, 2):
            self.mode = mode
            result = monitor.poll('USER')[0]
            self.assertEqual('connected', result['status'])
            self.assertEqual(mode, result['data']['trade_mode'])
            self.assertFalse(result['data']['expert_allowed'])
            self.clock.sleep(10)

    def test_wrong_identity_or_nonfinite_metric_is_not_success(self):
        monitor = self.monitor()
        self.bad_identity = True
        result = monitor.poll('USER')[0]
        self.assertEqual('CONNECTION_UNVERIFIED', result['error']['code'])
        self.bad_identity, self.bad_number = False, True
        self.clock.sleep(10)
        result = monitor.poll('USER')[0]
        self.assertEqual('MONITOR_SAMPLE', result['error']['code'])
        json.dumps(result, allow_nan=False)
        self.assertIsNone(result['last_success_at'])

    def test_finite_stream_has_exact_cycle_count_and_cleans_up(self):
        output = []
        monitor = self.monitor()
        self.assertEqual(0, monitor.run('USER', count=3, emit=output.append))
        self.assertEqual([1, 2, 3], [line['cycle'] for line in output])
        self.assertEqual([10, 10], self.clock.sleeps)
        self.assertTrue(all(w.closed for w in self.instances))
        self.assertTrue(all(operation == 'probe' for _, operation, _ in self.calls))

    def test_interrupt_stops_stream_and_restores_signal_handler(self):
        output = []
        monitor = self.monitor()
        old = signal.getsignal(signal.SIGTERM)
        monitor.sleep = lambda seconds: (_ for _ in ()).throw(KeyboardInterrupt())
        self.assertEqual(130, monitor.run('USER', emit=output.append))
        self.assertEqual('account.monitor.stopped', output[-1]['event'])
        self.assertEqual(old, signal.getsignal(signal.SIGTERM))
        self.assertTrue(all(w.closed for w in self.instances))

    def test_sigterm_uses_cleanup_and_exit_143(self):
        output = []
        monitor = self.monitor()
        monitor.sleep = lambda _: signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
        self.assertEqual(143, monitor.run('USER', emit=output.append))
        self.assertEqual(signal.SIGTERM, output[-1]['signal'])
        self.assertTrue(all(w.closed for w in self.instances))

    def test_global_configuration_error_is_streamed_with_backoff(self):
        monitor = self.monitor(interval=10, max_backoff=20)
        def unavailable(*args):
            raise TradeError('CONFIG_BUSY', 'test-only-secret')
        monitor.bridge_factory = unavailable
        output = []
        self.assertEqual(3, monitor.run('USER', count=3, emit=output.append))
        self.assertEqual([10, 20], self.clock.sleeps)
        self.assertEqual('CONFIG_BUSY', output[0]['error']['code'])
        self.assertNotIn('test-only-secret', json.dumps(output))

    def test_cli_watch_emits_json_lines_and_last_uses_cache(self):
        def monitor_factory(*args, **kwargs):
            return Monitor(*args, **kwargs, clock=self.clock, monotonic=self.clock,
                           sleep=self.clock.sleep, bridge_factory=self.factory)
        args = ['--home', str(self.home), '--backend', 'mt5', '--bridge-config', str(self.config)]
        with patch('linux_mt5.bridge.monitor.Monitor', side_effect=monitor_factory):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = main(args + ['account', 'watch', 'USER', '--count', '2'])
            lines = [json.loads(line) for line in out.getvalue().splitlines()]
            self.assertEqual(0, code)
            self.assertEqual(2, len(lines))
            self.assertEqual('account.monitor', lines[0]['event'])
            before = len(self.calls)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(0, main(args + ['account', 'last', 'USER']))
            self.assertTrue(json.loads(out.getvalue())['data'][0]['from_cache'])
            self.assertEqual(before, len(self.calls))

    def test_invalid_cli_monitor_options_return_json_errors(self):
        for args in (['account', 'watch'], ['account', 'watch', 'USER', '--all'],
                     ['account', 'watch', 'USER', '--interval', 'nan'],
                     ['account', 'watch', 'USER', '--count', '-1'],
                     ['account', 'watch', 'USER', '--interval', '10', '--max-backoff', '1']):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(2, main(['--home', str(self.home)] + args))
            self.assertFalse(json.loads(out.getvalue())['ok'])

    def test_simulator_watch_has_explicit_simulated_data(self):
        sim_home = self.home/'simulator'
        store = Store(sim_home)
        try:
            mt5 = MT5(store)
            mt5.terminal('create', 'T01')
            mt5.terminal('start', 'T01')
            accounts = Accounts(store)
            accounts.add('PROP', '123', 'SIM')
            accounts.assign('PROP', 'T01')
        finally:
            store.close()
        monitor = Monitor(sim_home, backend='simulator', clock=self.clock, monotonic=self.clock)
        self.monitors.append(monitor)
        data = monitor.poll('PROP')[0]
        self.assertEqual('connected', data['status'])
        self.assertTrue(data['data']['simulated'])
        self.assertEqual('fixed_quote_no_mark_to_market', data['data']['equity_model'])

    def test_explicit_terminal_stop_is_respected_without_automatic_relaunch(self):
        from linux_mt5.bridge.terminals import Terminals
        monitor = self.monitor()
        monitor.poll('USER')
        before = len(self.calls)
        bridge = self.factory(self.home, self.config)
        try:
            terminals = Terminals(bridge)
            terminals.save('C:\\User\\terminal64.exe', 'stopped', action='stop')
        finally:
            bridge.close()
        result = monitor.poll('USER')[0]
        self.assertEqual('TERMINAL_STOPPED', result['error']['code'])
        self.assertEqual(before, len(self.calls))
        self.assertTrue(self.instances[0].closed)
        self.assertTrue(result['stale'])
        self.assertEqual(10000, result['data']['balance'])
        bridge = self.factory(self.home, self.config)
        try:
            Terminals(bridge).save('C:\\User\\terminal64.exe', 'running',
                {'pid': 123, 'created': '123456', 'path': 'C:\\User\\terminal64.exe'}, 'start')
        finally:
            bridge.close()
        self.assertEqual('connected', monitor.poll('USER')[0]['status'])
        self.assertEqual(before + 1, len(self.calls))

    def test_each_account_has_independent_retry_schedule(self):
        self.edit(lambda accounts: accounts.add('SECOND', '456', 'AnyBroker', 'TEST_BRIDGE_PASSWORD', 'C:\\Second\\terminal64.exe'))
        self.seed_terminal('T02', 'C:\\Second\\terminal64.exe')
        original_factory = self.factory
        def split_factory(*args):
            bridge = original_factory(*args)
            original = bridge.request
            def request(alias, operation, *more, **options):
                if alias == 'SECOND':
                    raise TradeError('BRIDGE_UNAVAILABLE', 'test-only-secret')
                return original(alias, operation, *more, **options)
            bridge.request = request
            return bridge
        monitor = self.monitor()
        monitor.bridge_factory = split_factory
        monitor.poll(all_accounts=True)
        self.clock.sleep(10)
        monitor.poll(all_accounts=True)
        self.clock.sleep(10)
        samples = {s['account_id']: s for s in monitor.poll(all_accounts=True)}
        self.assertFalse(samples['SECOND']['polled'])
        self.assertTrue(samples['USER']['polled'])
        self.assertEqual(3, len(self.calls))

    def test_stop_completed_between_scheduling_and_probe_is_not_undone(self):
        from contextlib import contextmanager
        from linux_mt5.bridge.terminals import Terminals
        original_factory = self.factory
        def stop_racing_factory(*args):
            bridge = original_factory(*args)
            original_lock = bridge.terminal_lock
            @contextmanager
            def lock(path):
                if path.startswith('executor:'):
                    Terminals(bridge).save('C:\\User\\terminal64.exe', 'stopped', action='stop')
                with original_lock(path):
                    yield
            bridge.terminal_lock = lock
            return bridge
        monitor = self.monitor()
        monitor.bridge_factory = stop_racing_factory
        result = monitor.poll('USER')[0]
        self.assertEqual('TERMINAL_STOPPED', result['error']['code'])
        self.assertEqual([], self.calls)

    def test_batch_freshness_is_recomputed_after_slow_account_checks(self):
        self.edit(lambda accounts: accounts.add('SECOND', '456', 'AnyBroker', 'TEST_BRIDGE_PASSWORD', 'C:\\Second\\terminal64.exe'))
        self.seed_terminal('T02', 'C:\\Second\\terminal64.exe')
        original_factory = self.factory
        def slow_factory(*args):
            bridge = original_factory(*args)
            original = bridge.request
            def request(alias, operation, *more, **options):
                if alias == 'USER':
                    self.clock.sleep(40)
                return original(alias, operation, *more, **options)
            bridge.request = request
            return bridge
        monitor = self.monitor()
        monitor.bridge_factory = slow_factory
        result = {sample['account_id']: sample for sample in monitor.poll(all_accounts=True)}
        self.assertEqual(40, result['SECOND']['age_seconds'])
        self.assertTrue(result['SECOND']['stale'])
        self.assertEqual(0, result['SECOND']['next_poll_in'])
        self.assertFalse(result['USER']['stale'])

    def test_clock_rollback_never_marks_old_data_fresh(self):
        monitor = self.monitor()
        monitor.poll('USER')
        self.clock.value -= 60
        sample = monitor.last('USER')[0]
        self.assertTrue(sample['clock_skew'])
        self.assertTrue(sample['stale'])

    def test_explicit_start_of_existing_unmanaged_process_blocks_monitoring(self):
        from linux_mt5.bridge.terminals import Terminals
        monitor = self.monitor()
        bridge = self.factory(self.home, self.config)
        try:
            terminals = Terminals(bridge)
            path = 'C:\\User\\terminal64.exe'
            terminals.save(path, 'stopped', action='stop')
            observed = {'status': 'running', 'managed': False,
                        'processes': [{'pid': 100, 'created': '12345', 'path': path}]}
            with patch.object(terminals, 'inspect', return_value=observed):
                terminals.start('T01')
            self.assertEqual('observed_running', terminals.record(path)['phase'])
        finally:
            bridge.close()
        self.assertEqual('TERMINAL_NOT_READY', monitor.poll('USER')[0]['error']['code'])

    def test_cached_last_reflects_explicit_stop_even_before_next_monitor_cycle(self):
        from linux_mt5.bridge.terminals import Terminals
        monitor = self.monitor()
        monitor.poll('USER')
        bridge = self.factory(self.home, self.config)
        try:
            Terminals(bridge).save('C:\\User\\terminal64.exe', 'stopped', action='stop')
        finally:
            bridge.close()
        before = len(self.calls)
        sample = monitor.last('USER')[0]
        self.assertEqual('paused', sample['status'])
        self.assertTrue(sample['stale'])
        self.assertEqual('TERMINAL_STOPPED', sample['error']['code'])
        self.assertEqual(before, len(self.calls))
        sample = monitor.poll('USER')[0]
        self.assertEqual('paused', sample['status'])
        self.assertEqual(0, sample['consecutive_failures'])
