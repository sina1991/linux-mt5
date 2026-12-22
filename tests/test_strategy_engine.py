import contextlib
from dataclasses import replace
import io
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
import test_platform as simulator_fixtures
import test_broker_executor as broker_fixtures
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.executor import BrokerExecutor
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError
from linux_mt5.units.strategy_engine import StrategyEngine, StrategyRunner, manual_orders, read_request, strict_json
from linux_mt5.units.data import Store
from linux_mt5.units.mt5 import MT5


def request(account='PROP', symbol='EURUSD', strategy='manual-entry', signal='signal-001'):
    value = {'schema_version': '1.0', 'strategy': strategy, 'strategy_version': '1.0',
             'signal_id': signal, 'action': 'entry',
             'order': {'account_id': account, 'symbol': symbol, 'side': 'buy', 'volume': '.10',
                       'sl': '50', 'tp': '100', 'unit': 'cash', 'expires_at': time.time()+90}}
    if strategy == 'two-sides': value['personal_account'] = 'PERSONAL'
    return value


class PlanTests(unittest.TestCase):
    def test_manual_plan_is_typed_and_does_not_execute(self):
        plan = StrategyEngine().evaluate(request(symbol='XAUUSD.a'))
        self.assertEqual('XAUUSD.a', plan.orders[0].symbol)
        self.assertFalse(plan.payload()['execution'])
        self.assertEqual('single', plan.mode)
        self.assertTrue(plan.request_id.startswith('st-'))

    def test_pair_plan_matches_opposite_existing_pair_contract(self):
        plan = StrategyEngine().evaluate(request(strategy='two-sides'))
        self.assertEqual(['buy', 'sell'], [order.side for order in plan.orders])
        self.assertEqual(['PROP', 'PERSONAL'], [order.account_id for order in plan.orders])
        self.assertEqual(plan.request_id+':prop', plan.orders[0].request_id)
        self.assertEqual(plan.request_id+':personal', plan.orders[1].request_id)

    def test_hold_has_no_orders(self):
        value = request(); del value['order']; value['action'] = 'hold'
        self.assertEqual((), StrategyEngine().evaluate(value).orders)

    def test_expired_signal_is_not_a_new_plan_but_can_be_parsed_for_receipt(self):
        value = request(); value['order']['expires_at'] = 1
        with self.assertRaises(TradeError) as error: StrategyEngine().evaluate(value)
        self.assertEqual('EXPIRED', error.exception.code)
        self.assertEqual(1, StrategyEngine().evaluate(value, check_expiry=False).orders[0].expires_at)

    def test_strict_schema_rejects_credential_and_unknown_fields(self):
        for path in ('root', 'order'):
            value = request()
            (value if path == 'root' else value['order'])['password'] = 'test-secret'
            with self.assertRaises(TradeError) as error: StrategyEngine().evaluate(value)
            self.assertNotIn('test-secret', error.exception.message)

    def test_invalid_signal_versions_and_order_values_are_rejected(self):
        for field, value in [('schema_version', '2.0'), ('strategy_version', '2.0'), ('action', 'buy'), ('signal_id', 'bad signal')]:
            data = request(); data[field] = value
            with self.assertRaises(TradeError): StrategyEngine().evaluate(data)
        for field, value in [('expires_at', True), ('volume', 'NaN'), ('volume', 0.1), ('side', 'hold')]:
            data = request(); data['order'][field] = value
            with self.assertRaises(TradeError): StrategyEngine().evaluate(data)

    def test_pair_rejects_same_account_and_price_brackets(self):
        data = request(strategy='two-sides'); data['personal_account'] = 'PROP'
        with self.assertRaises(TradeError): StrategyEngine().evaluate(data)
        data['personal_account'] = 'PERSONAL'; data['order']['unit'] = 'price'
        with self.assertRaises(TradeError): StrategyEngine().evaluate(data)

    def test_registry_supports_trusted_python_provider_and_rejects_replacement(self):
        engine = StrategyEngine()
        engine.register('custom-entry', '2.0', 'single', manual_orders)
        value = request(strategy='custom-entry'); value['strategy_version'] = '2.0'
        self.assertEqual('custom-entry', engine.evaluate(value).strategy)
        with self.assertRaises(TradeError): engine.register('custom-entry', '2.0', 'single', manual_orders)
        engine.register('bad-entry', '1.0', 'single', lambda *args: [])
        with self.assertRaises(TradeError): engine.evaluate(request(strategy='bad-entry'))

    def test_duplicate_keys_nonfinite_and_oversized_input_are_rejected(self):
        for text in ('{"action":"entry","action":"hold"}', '{"x":NaN}'):
            with self.assertRaises(TradeError): strict_json(text)
        with patch('sys.stdin', io.StringIO(' '*65537)), self.assertRaises(TradeError): read_request('-')
        with self.assertRaises(TradeError): strict_json('['*2000+'0'+']'*2000)

    def test_cli_evaluate_and_list_work_without_store_or_broker(self):
        value = request()
        with patch('sys.stdin', io.StringIO(json.dumps(value))), patch('linux_mt5.cli.Store', side_effect=AssertionError('No store needed')), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(0, main(['--backend', 'mt5', 'strategy', 'evaluate', '--input', '-']))
        self.assertEqual('planned', json.loads(out.getvalue())['data']['status'])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(0, main(['strategy', 'list']))
        self.assertEqual(2, len(json.loads(out.getvalue())['data']))


class SimulatorRunnerTests(unittest.TestCase):
    def setUp(self):
        simulator_fixtures.PlatformTest.setUp(self)
        self.runner, self.value = StrategyRunner(self.store), request()
    def tearDown(self): simulator_fixtures.PlatformTest.tearDown(self)

    def test_single_signal_routes_through_simulator_risk(self):
        self.value['order']['sl'] = '500'
        with self.assertRaises(TradeError): self.runner.run(self.value)
        self.assertEqual([], self.mt5.positions())
        self.assertEqual('review', self.runner.status('manual-entry', '1.0', 'signal-001')['status'])

    def test_replay_survives_restart_and_elapsed_expiry(self):
        first = self.runner.run(self.value)
        self.store.close(); self.store = Store(self.home)
        self.runner = StrategyRunner(self.store)
        with patch('time.time', return_value=self.value['order']['expires_at']+1):
            second = self.runner.run(self.value)
        self.assertTrue(second['replayed'])
        self.assertEqual(first['execution']['ticket'], second['execution']['ticket'])
        self.assertEqual(1, len(MT5(self.store).positions()))

    def test_signal_conflict_prevents_different_intent(self):
        self.runner.run(self.value)
        self.value['order']['tp'] = '90'
        with self.assertRaises(TradeError) as error: self.runner.run(self.value)
        self.assertEqual('REQUEST_CONFLICT', error.exception.code)

    def test_dry_run_writes_no_signal_receipt_request_or_event(self):
        before = len(self.store.events())
        self.assertEqual('validated', self.runner.run(self.value, dry_run=True)['status'])
        self.assertEqual(0, self.store.db.execute('SELECT count(*) FROM strategy_runs').fetchone()[0])
        self.assertEqual(0, self.store.db.execute('SELECT count(*) FROM requests').fetchone()[0])
        self.assertEqual(before, len(self.store.events()))

    def test_hold_never_invokes_execution(self):
        del self.value['order']; self.value['action'] = 'hold'
        with patch.object(MT5, 'execute', side_effect=AssertionError('hold must not execute')):
            self.assertEqual('hold', self.runner.run(self.value)['status'])
            self.assertFalse(self.runner.reconcile('manual-entry', '1.0', 'signal-001')['resend'])

    def test_unknown_signal_is_not_resent_and_reconcile_does_not_infer_fill(self):
        self.assertEqual('review', self.runner.run(self.value, fault='lost-response')['status'])
        self.assertTrue(self.runner.run(self.value, fault='lost-response')['replayed'])
        result = self.runner.reconcile('manual-entry', '1.0', 'signal-001')
        self.assertEqual('review', result['status'])
        self.assertFalse(result['resend'])
        self.assertIsNotNone(result['evidence']['position'])

    def test_simulator_pair_uses_existing_coordinator(self):
        result = self.runner.run(request(strategy='two-sides'))
        self.assertEqual('paired', result['status'])
        self.assertEqual({'buy', 'sell'}, {row['side'] for row in self.mt5.positions()})
        evidence = self.runner.reconcile('two-sides', '1.0', 'signal-001')
        self.assertEqual('paired', evidence['status'])
        self.assertFalse(evidence['resend'])

    def test_interruption_after_lower_fill_needs_explicit_reconcile(self):
        original = self.mt5.execute
        def interrupted(intent, **kwargs):
            original(intent, **kwargs)
            raise KeyboardInterrupt()
        with patch.object(MT5, 'execute', side_effect=interrupted), self.assertRaises(KeyboardInterrupt): self.runner.run(self.value)
        self.assertEqual('review', self.runner.run(self.value)['status'])
        self.assertEqual('filled', self.runner.reconcile('manual-entry', '1.0', 'signal-001')['status'])
        self.assertEqual(1, len(self.mt5.positions()))

    def test_interruption_before_lower_reservation_is_not_resent(self):
        with patch.object(MT5, 'execute', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.runner.run(self.value)
        self.assertEqual('review', self.runner.run(self.value)['status'])
        result = self.runner.reconcile('manual-entry', '1.0', 'signal-001')
        self.assertEqual('REQUEST_NOT_FOUND', result['evidence']['error']['code'])
        self.assertFalse(result['resend'])
        self.assertEqual([], self.mt5.positions())

    def test_reconcile_cannot_adopt_another_simulator_intent_with_same_id(self):
        with patch.object(MT5, 'execute', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.runner.run(self.value)
        order = self.runner.engine.evaluate(self.value).orders[0]
        self.mt5.execute(replace(order, tp='110'))
        with self.assertRaises(TradeError) as error: self.runner.reconcile('manual-entry', '1.0', 'signal-001')
        self.assertEqual('REQUEST_CONFLICT', error.exception.code)

    def test_new_expired_input_never_reserves(self):
        self.value['order']['expires_at'] = 1
        with self.assertRaises(TradeError): self.runner.run(self.value)
        self.assertEqual(0, self.store.db.execute('SELECT count(*) FROM strategy_runs').fetchone()[0])

    def test_cli_file_and_status_paths(self):
        path = self.home/'signal.json'; path.write_text(json.dumps(self.value))
        for args in (['run', '--input', str(path)], ['status', '--signal-id', 'signal-001'], ['reconcile', '--signal-id', 'signal-001']):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(0, main(['--home', str(self.home), 'strategy']+args), out.getvalue())
            self.assertEqual('filled', json.loads(out.getvalue())['data']['status'])

    def test_strategy_builder_is_called_once_per_new_dispatch(self):
        engine, calls = StrategyEngine(), []
        def build(value, key):
            calls.append(key)
            return manual_orders(value, key)
        engine.register('counted', '1.0', 'single', build)
        value = request(strategy='counted')
        self.assertEqual('filled', StrategyRunner(self.store, engine=engine).run(value)['status'])
        self.assertEqual(1, len(calls))

    def test_concurrent_cli_processes_submit_one_order(self):
        path = self.home/'signal.json'; path.write_text(json.dumps(self.value))
        command = [sys.executable, str(Path(__file__).resolve().parents[1]/'trade'), '--home', str(self.home),
                   'strategy', 'run', '--input', str(path)]
        processes = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
        for process in processes:
            output, error = process.communicate(timeout=10)
            self.assertIn(process.returncode, (0, 3), error+output)
            self.assertIn(json.loads(output)['data']['status'], ('filled', 'review'))
        self.assertEqual(1, self.store.db.execute('SELECT count(*) FROM requests').fetchone()[0])
        self.assertEqual(1, len(self.mt5.positions()))

    def test_cli_malformed_input_is_a_json_error(self):
        with patch('sys.stdin', io.StringIO('{"password":"test-secret",')), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(2, main(['strategy', 'evaluate', '--input', '-']))
        self.assertEqual('STRATEGY_INPUT', json.loads(out.getvalue())['error']['code'])
        self.assertNotIn('test-secret', out.getvalue())


class BrokerRunnerTests(unittest.TestCase):
    def setUp(self):
        broker_fixtures.ExecutionTests.setUp(self)
        self.value = request(account='USER', symbol='GBPJPY')
        self.runner = StrategyRunner(self.b.store, bridge=self.b)
    def tearDown(self): broker_fixtures.ExecutionTests.tearDown(self)

    def test_native_entry_uses_existing_broker_executor_and_receipts(self):
        self.assertEqual('filled', self.runner.run(self.value)['status'])
        self.assertTrue(self.runner.run(self.value)['replayed'])
        self.assertEqual(1, self.sent)
        self.assertTrue(any(op == 'check' for op, _ in self.operations))

    def test_broker_risk_rejection_prevents_strategy_send(self):
        self.equity = 1000
        with self.assertRaises(TradeError): self.runner.run(self.value)
        self.assertEqual(0, self.sent)

    def test_daily_rule_is_not_bypassed_by_strategy(self):
        self.b.config['accounts']['USER']['daily_rules'] = {'max_losses': 2}
        with patch('linux_mt5.bridge.daily.DailyGate.check', return_value={'approved': False}), self.assertRaises(TradeError) as error:
            self.runner.run(self.value)
        self.assertEqual('DAILY_LIMIT', error.exception.code)
        self.assertEqual(0, self.sent)

    def test_native_pair_rejected_before_broker_or_signal_reservation(self):
        value = request(account='USER', symbol='GBPJPY', strategy='two-sides')
        with self.assertRaises(TradeError) as error: self.runner.run(value)
        self.assertEqual('BACKEND_OPERATION_UNAVAILABLE', error.exception.code)
        self.assertEqual([], self.operations)
        self.assertEqual(0, self.b.store.db.execute('SELECT count(*) FROM strategy_runs').fetchone()[0])

    def test_broker_timeout_and_restart_do_not_resend(self):
        self.fail_open = True
        self.assertEqual('review', self.runner.run(self.value)['status'])
        self.runner = StrategyRunner(self.b.store, bridge=self.b)
        self.assertEqual('review', self.runner.run(self.value)['status'])
        self.assertEqual(1, self.sent)

    def test_identity_change_cannot_replay_or_reconcile_other_account(self):
        self.runner.run(self.value)
        self.b.config['accounts']['USER']['server'] = 'Changed'
        with self.assertRaises(TradeError): self.runner.run(self.value)
        with self.assertRaises(TradeError): self.runner.reconcile('manual-entry', '1.0', 'signal-001')
        self.assertEqual(1, self.sent)

    def test_explicit_reconcile_recovers_after_strategy_process_crash(self):
        original = self.executor.entry
        def interrupted(intent, **kwargs):
            original(intent, **kwargs)
            raise KeyboardInterrupt()
        with patch.object(BrokerExecutor, 'entry', side_effect=interrupted), self.assertRaises(KeyboardInterrupt): self.runner.run(self.value)
        self.assertEqual('review', self.runner.run(self.value)['status'])
        self.assertEqual('filled', self.runner.reconcile('manual-entry', '1.0', 'signal-001')['status'])
        self.assertEqual(1, self.sent)

    def test_reconcile_cannot_adopt_another_broker_intent_with_same_id(self):
        with patch.object(BrokerExecutor, 'entry', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.runner.run(self.value)
        order = self.runner.engine.evaluate(self.value).orders[0]
        self.executor.entry(replace(order, tp='110'))
        operations = len(self.operations)
        with self.assertRaises(TradeError) as error: self.runner.reconcile('manual-entry', '1.0', 'signal-001')
        self.assertEqual('REQUEST_CONFLICT', error.exception.code)
        self.assertEqual(operations, len(self.operations))

    def test_native_dry_run_has_no_strategy_or_broker_receipts(self):
        self.assertEqual('validated', self.runner.run(self.value, dry_run=True)['status'])
        self.assertEqual(0, self.b.store.db.execute('SELECT count(*) FROM strategy_runs').fetchone()[0])
        self.assertEqual(0, self.b.store.db.execute('SELECT count(*) FROM broker_jobs').fetchone()[0])

    def test_cli_native_strategy_routes_to_bridge(self):
        path = self.home/'signal.json'; path.write_text(json.dumps(self.value))
        args = ['--home', str(self.home), '--backend', 'mt5', '--bridge-config', str(self.config)]
        factory = lambda *a: Bridge(*a, worker_factory=self.worker_factory)
        with patch('linux_mt5.bridge.client.Bridge', side_effect=factory), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(0, main(args+['strategy', 'run', '--input', str(path)]), out.getvalue())
        self.assertEqual('filled', json.loads(out.getvalue())['data']['status'])
        self.assertEqual(1, self.sent)
