import contextlib
from decimal import Decimal
import io
import json
import signal
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import test_broker_executor as fixtures
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.executor import BrokerExecutor
from linux_mt5.bridge.guard import Guard, GuardSignal
from linux_mt5.bridge.settings import terminal_key, runtime_identity
from linux_mt5.bridge.settings import Settings
from linux_mt5.bridge import worker
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError
from linux_mt5.units.risk import guard_limits, guard_decision


class GuardTests(unittest.TestCase):
    def setUp(self):
        fixtures.ExecutionTests.setUp(self)
        self.executor.entry(self.intent)
        self.pnl, self.swap = 0, 0
        self.status_failure, self.close_failure, self.skip, self.closed = False, False, False, False
        self.permission, self.ticket = True, 50
        self.instances, self.guards, self.sleeps = [], [], []
        original, outer = self.worker_factory, self
        class GuardWorker(original):
            def __init__(self, command):
                super().__init__(command)
                self.closed = False
                outer.instances.append(self)
            def call(self, request, timeout=25):
                operation = request[2]
                if operation == 'probe':
                    return {'login': '123', 'server': 'AnyBroker', 'connected': True, 'account_trading': outer.permission,
                            'expert_allowed': True, 'terminal_trading': True, 'python_api': True}
                if operation in ('status', 'close'):
                    outer.operations.append((operation, request[3]))
                    if operation == 'status':
                        if outer.status_failure:
                            raise TimeoutError('test-only-secret')
                        if outer.closed:
                            return {'state': 'closed'}
                        return {'state': 'open', 'ticket': outer.ticket, 'floating': outer.pnl, 'floating_swap': outer.swap}
                    if outer.close_failure:
                        raise TimeoutError('test-only-secret')
                    if outer.skip:
                        return {'state': 'guard_skipped', 'submitted': False}
                    outer.closed = True
                    return {'state': 'closed'}
                return super().call(request, timeout)
            def close(self):
                self.closed = True
        self.factory = lambda *args: Bridge(*args, worker_factory=GuardWorker)

    def tearDown(self):
        for guard in self.guards:
            guard.close()
        fixtures.ExecutionTests.tearDown(self)

    def guard(self, **kwargs):
        args = dict(loss_limit='65', profit_limit='15', bridge_factory=self.factory, sleep=self.sleeps.append)
        args.update(kwargs)
        guard = Guard(self.home, self.config, 'USER', **args)
        self.guards.append(guard)
        return guard

    def closes(self):
        return [payload for operation, payload in self.operations if operation == 'close']

    def test_loss_and_profit_thresholds_include_swap_and_are_inclusive(self):
        limits = guard_limits('65', '15')
        for pnl, reason in [('-65', 'loss_limit'), ('15', 'profit_limit'), ('0', None)]:
            self.assertEqual(reason, guard_decision(pnl, limits)['reason'])
        self.pnl, self.swap = -64, -1
        result = self.guard().poll()
        self.assertEqual('closed', result['status'])
        self.assertEqual('-65', result['pnl'])
        self.assertEqual(limits, self.closes()[0]['guard_limits'])

    def test_invalid_or_missing_limits_and_nonfinite_pnl_are_rejected(self):
        for value in ('0', '-1', 'NaN', 'Infinity'):
            with self.assertRaises((TradeError, ArithmeticError)):
                guard_limits(value)
        with self.assertRaises(TradeError):
            guard_limits()
        with self.assertRaises(TradeError):
            guard_decision('NaN', guard_limits('1'))
        self.assertTrue(guard_decision('15', guard_limits(profit_limit='15'))['close_required'])

    def test_fresh_observations_and_healthy_worker_reuse(self):
        guard = self.guard()
        self.assertEqual('watching', guard.poll()['status'])
        self.pnl = 15
        self.assertEqual('closed', guard.poll()['status'])
        self.assertEqual(1, len(self.instances))
        self.assertEqual(2, sum(op == 'status' for op, _ in self.operations))
        self.assertEqual(1, len(self.closes()))

    def test_dry_run_never_creates_close_receipts_or_retires_entries(self):
        self.pnl = 100
        guard = self.guard(dry_run=True)
        result = guard.poll()
        self.assertTrue(result['close_required'])
        self.assertFalse(result['submitted'])
        self.assertEqual([], self.closes())
        self.closed = True
        guard.poll()
        self.assertEqual(1, self.b.store.db.execute('SELECT count(*) FROM broker_jobs').fetchone()[0])
        self.assertEqual('filled', self.b.store.db.execute('SELECT state FROM broker_jobs').fetchone()[0])

    def test_confirmed_close_retires_entry_but_preserves_original_receipt(self):
        self.pnl = 15
        self.guard().poll()
        result = self.guard().poll()
        self.assertEqual('idle', result['status'])
        replay = self.executor.entry(self.intent)
        self.assertEqual('filled', replay['status'])
        self.assertTrue(replay['replayed'])
        self.assertEqual(1, len(self.closes()))

    def test_broker_closed_position_retires_without_close_request(self):
        self.closed = True
        self.assertFalse(self.guard().poll()['submitted'])
        self.assertEqual('idle', self.guard().poll()['status'])
        self.assertEqual([], self.closes())

    def test_existing_confirmed_close_receipt_retires_legacy_entry_index(self):
        self.executor.close('USER', '50', 'legacy-close')
        self.b.store.db.execute("UPDATE broker_jobs SET state='filled' WHERE id=?", (self.intent.request_id,))
        self.assertEqual('idle', self.guard().poll()['status'])
        self.assertFalse(any(op == 'status' for op, _ in self.operations))

    def test_permissions_can_recover_without_poisoning_close_ledger(self):
        self.pnl, self.permission = 15, False
        guard = self.guard()
        self.assertEqual('blocked', guard.poll()['status'])
        self.assertEqual([], self.closes())
        self.assertEqual(1, self.b.store.db.execute('SELECT count(*) FROM broker_jobs').fetchone()[0])
        self.permission = True
        self.assertEqual('closed', guard.poll()['status'])

    def test_wrong_ticket_does_not_close(self):
        self.pnl, self.ticket = 15, 999
        with self.assertRaises(TradeError) as error:
            self.guard().poll()
        self.assertEqual('GUARD_EVIDENCE', error.exception.code)
        self.assertEqual([], self.closes())

    def test_execution_lock_prevents_two_guards_from_closing_together(self):
        self.pnl = 15
        path = self.b.config['accounts']['USER']['terminal']
        with self.b.terminal_lock('executor:' + path):
            with self.assertRaises(TradeError) as error:
                self.guard().poll()
        self.assertEqual('TERMINAL_BUSY', error.exception.code)
        self.assertEqual([], self.closes())

    def test_configuration_lock_is_released_between_cycles(self):
        self.b.close()
        guard = self.guard()
        guard.poll()
        settings = Settings(self.config)
        try:
            with settings.edit() as data:
                data['risk_percent'] = '1'
        finally:
            settings.close()
        self.assertEqual('watching', guard.poll()['status'])

    def test_interrupted_close_stays_unresolved_after_restart(self):
        self.pnl = 15
        factory = self.factory
        def interrupted_factory(*args):
            bridge = factory(*args)
            original = bridge.worker_factory
            class InterruptedWorker(original):
                def call(self, request, timeout=25):
                    if request[2] == 'close':
                        raise KeyboardInterrupt()
                    return super().call(request, timeout)
            bridge.worker_factory = InterruptedWorker
            return bridge
        output = []
        self.assertEqual(130, self.guard(bridge_factory=interrupted_factory).run(emit=output.append))
        self.assertEqual('review', self.guard().poll()['status'])
        self.assertEqual([], self.closes())

    def test_confirmed_transport_receipt_recovers_after_domain_crash(self):
        self.pnl = 15
        guard = self.guard()
        with patch.object(BrokerExecutor, 'save', side_effect=KeyboardInterrupt):
            self.assertEqual(130, guard.run(emit=lambda _: None))
        row = self.b.store.db.execute("SELECT id,state,execution FROM broker_jobs WHERE id LIKE 'guard-%'").fetchone()
        self.assertEqual('unknown', row['state'])
        execution = json.loads(row['execution'])
        self.assertEqual(55, execution['position'])
        self.assertEqual('15', execution['guard_limits']['profit_limit'])
        self.assertEqual('review', self.guard().poll()['status'])
        # Reconciliation reads a confirmed lower receipt and never resends the close.
        fresh = self.factory(self.home, self.config)
        try:
            result = BrokerExecutor(fresh).reconcile(row['id'])
            self.assertEqual('closed', result['status'])
            self.assertFalse(result['resend'])
        finally:
            fresh.close()
        self.assertEqual('idle', self.guard().poll()['status'])
        self.assertEqual(1, len(self.closes()))

    def test_unknown_close_is_not_repeated_after_guard_restart(self):
        self.pnl, self.close_failure = 15, True
        self.assertEqual('review', self.guard().poll()['status'])
        self.close_failure = False
        result = self.guard().poll()
        self.assertEqual('review', result['status'])
        self.assertFalse(result['resend'])
        self.assertEqual(1, len(self.closes()))

    def test_known_not_sent_threshold_skip_can_be_checked_again(self):
        self.pnl, self.skip = 15, True
        guard = self.guard()
        self.assertEqual('skipped', guard.poll()['status'])
        self.skip = False
        self.assertEqual('closed', guard.poll()['status'])
        self.assertEqual(2, len(self.closes()))
        self.assertEqual(1, self.b.store.db.execute("SELECT count(*) FROM broker_jobs WHERE state='skipped'").fetchone()[0])

    def test_wrong_ticket_or_changed_assignment_never_closes(self):
        original = self.factory
        def altered(*args):
            bridge = original(*args)
            bridge.config['accounts']['USER']['server'] = 'Changed'
            return bridge
        with self.assertRaises(TradeError) as error:
            self.guard(bridge_factory=altered).poll()
        self.assertEqual('IDENTITY_CHANGED', error.exception.code)
        self.assertEqual([], self.closes())
        self.assertFalse(any(op == 'status' for op, _ in self.operations))

    def test_stopped_terminal_is_not_initialized_and_no_trade_sent(self):
        path = self.b.config['accounts']['USER']['terminal']
        self.b.store.db.execute('CREATE TABLE terminal_processes(path TEXT PRIMARY KEY,record TEXT NOT NULL)')
        record = {'runtime': runtime_identity(self.b.config, self.b.settings.path), 'phase': 'stopped', 'action': 'stop'}
        self.b.store.db.execute('INSERT INTO terminal_processes VALUES(?,?)', (terminal_key(path), json.dumps(record)))
        result = self.guard().poll()
        self.assertEqual('paused', result['status'])
        self.assertEqual([], self.instances)
        self.assertEqual([], self.closes())

    def test_read_failure_retries_without_closing_from_previous_sample(self):
        guard = self.guard()
        guard.poll()
        self.pnl, self.status_failure = 15, True
        output = []
        self.assertEqual(3, guard.run(count=3, emit=output.append))
        self.assertEqual([1, 2], self.sleeps)
        self.assertEqual([], self.closes())
        self.assertNotIn('test-only-secret', json.dumps(output))
        self.assertTrue(all(not sample['ok'] for sample in output))

    def test_review_stops_loop_without_another_close(self):
        self.pnl, self.close_failure = 15, True
        output = []
        self.assertEqual(3, self.guard().run(count=5, emit=output.append))
        self.assertEqual(1, len(output))
        self.assertEqual([], self.sleeps)

    def test_json_lines_count_and_cleanup(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(0, self.guard().run(count=2))
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([1, 2], [line['cycle'] for line in lines])
        self.assertTrue(all(line['event'] == 'risk.guard' for line in lines))
        self.assertTrue(self.instances[0].closed)

    def test_sigterm_cleanup_returns_143(self):
        def stop(_):
            raise GuardSignal(signal.SIGTERM)
        output = []
        self.assertEqual(143, self.guard(sleep=stop).run(emit=output.append))
        self.assertEqual('risk.guard.stopped', output[-1]['event'])
        self.assertTrue(self.instances[0].closed)

    def test_cli_routes_guard_and_preserves_legacy_evaluator(self):
        args = ['--home', str(self.home), '--backend', 'mt5', '--bridge-config', str(self.config)]
        with patch('linux_mt5.bridge.guard.Bridge', side_effect=self.factory), contextlib.redirect_stdout(io.StringIO()) as out:
            code = main(args + ['risk', 'guard-watch', '--account', 'USER', '--loss-limit', '65', '--profit-limit', '15', '--count', '1'])
        self.assertEqual(0, code, out.getvalue())
        self.assertEqual('watching', json.loads(out.getvalue())['data']['status'])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = main(['--home', str(self.home), 'risk', 'guard-watch', '--account', 'USER', '--loss-limit', '65', '--count', '1'])
        self.assertEqual(2, code)
        self.assertEqual('BACKEND_OPERATION_UNAVAILABLE', json.loads(out.getvalue())['error']['code'])


class WorkerGuardTests(unittest.TestCase):
    def test_threshold_is_rechecked_after_prepare_before_order_send(self):
        position = SimpleNamespace(ticket=50, profit=14, swap=0)
        mt = SimpleNamespace(order_send=lambda _: self.fail('Threshold recovered: order must not be sent'))
        payload = {'role': 'prop', 'emergency_close': True, 'guard_limits': {'profit_limit': '15'}}
        with patch.object(worker, 'account'), patch.object(worker, 'position', return_value=position), patch.object(worker, 'prepare', return_value={}):
            result = worker.execute(mt, {'diagnostics': True}, 'close', payload)
        self.assertEqual('guard_skipped', result['state'])
        self.assertFalse(result['submitted'])

    def test_worker_does_not_apply_entry_risk_to_close(self):
        position = SimpleNamespace(ticket=50, profit=15, swap=0)
        def sent(_):
            raise RuntimeError('order_send reached')
        mt = SimpleNamespace(order_send=sent)
        payload = {'role': 'prop', 'emergency_close': True, 'risk_percent': 0,
                   'guard_limits': {'profit_limit': '15'}}
        with patch.object(worker, 'account'), patch.object(worker, 'position', return_value=position), patch.object(worker, 'prepare', return_value={}):
            with self.assertRaisesRegex(RuntimeError, 'order_send reached'):
                worker.execute(mt, {'diagnostics': True}, 'close', payload)

    def test_read_status_permitted_with_trading_disabled_but_close_is_not(self):
        account = SimpleNamespace(login=123, server='AnyBroker')
        mt = SimpleNamespace(terminal_info=lambda: SimpleNamespace(connected=True, tradeapi_disabled=True), account_info=lambda: account)
        identity = {'login': '123', 'server': 'AnyBroker', 'diagnostics': True}
        with patch.object(worker, 'status', return_value={'state': 'open'}) as observed:
            self.assertEqual('open', worker.execute(mt, identity, 'status', {})['state'])
            observed.assert_called_once()
        with self.assertRaises(worker.ValidationError):
            worker.execute(mt, identity, 'close', {})
