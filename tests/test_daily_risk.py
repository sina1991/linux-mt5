import contextlib
from datetime import datetime, timezone
import io
import json
from types import SimpleNamespace as NS
import time
import unittest
from unittest.mock import patch
import test_broker_executor as fixtures
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.daily import DailyGate, daily_policy, day_window
from linux_mt5.bridge.daily_math import daily_decision, daily_observe
from linux_mt5.bridge.executor import BrokerExecutor
from linux_mt5.bridge import worker
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError


def observation(equity='10000', losses=0, flows='0', reference='10000', window=None):
    return dict(state='daily', reference_balance=reference, equity=equity, cash_flow=flows, losses=losses,
                window=window or {'start': 0, 'end': 86400, 'day': '1970-01-01'}, observed_at=100)


class DailyMathTests(unittest.TestCase):
    def test_exact_drawdown_and_count_limits(self):
        policy = daily_policy({'max_loss_percent': '5', 'max_losses': 2})
        self.assertTrue(daily_decision(policy, observation('9500.01', 1))['approved'])
        self.assertEqual(['max_loss_percent'], daily_decision(policy, observation('9500', 1))['reasons'])
        self.assertEqual(['max_losses'], daily_decision(policy, observation(losses=2))['reasons'])

    def test_funding_does_not_hide_loss_and_withdrawal_is_not_loss(self):
        policy = daily_policy({'max_loss_percent': '5'})
        self.assertFalse(daily_decision(policy, observation('10500', flows='1000'))['approved'])
        self.assertTrue(daily_decision(policy, observation('9000', flows='-1000'))['approved'])

    def test_invalid_limits_and_zone(self):
        for value in ({}, {'max_losses': True}, {'max_losses': 0}, {'max_loss_percent': 'NaN'},
                      {'max_loss_percent': '101'}, {'max_losses': 1, 'timezone': 'no/such'},
                      {'max_losses': 1, 'reset_hour': 24}):
            with self.assertRaises((TradeError, ValueError)):
                daily_policy(value)

    def test_loss_count_does_not_require_positive_percentage_reference(self):
        self.assertTrue(daily_decision({'max_losses': 2}, observation(reference='0'))['approved'])
        with self.assertRaises(ValueError):
            daily_decision({'max_loss_percent': '5'}, observation(reference='0'))

    def test_utc_boundary_is_half_open_and_custom_reset(self):
        policy = daily_policy({'max_losses': 2, 'reset_hour': 3})
        now = datetime(2026, 12, 23, 3, tzinfo=timezone.utc).timestamp()
        self.assertEqual('2026-12-22', day_window(policy, now-1)['day'])
        self.assertEqual(now, day_window(policy, now)['start'])

    def test_dst_days_have_23_or_25_hours(self):
        policy = daily_policy({'max_losses': 2, 'timezone': 'Europe/Berlin'})
        for date, hours in [('2026-03-29T12:00:00+00:00', 23), ('2026-10-25T12:00:00+00:00', 25)]:
            window = day_window(policy, datetime.fromisoformat(date).timestamp())
            self.assertEqual(hours*3600, window['end']-window['start'])

    def test_ambiguous_and_nonexistent_reset_hour(self):
        policy = daily_policy({'max_losses': 2, 'timezone': 'Europe/Berlin', 'reset_hour': 2})
        for date in ('2026-03-29T01:15:00+00:00', '2026-10-25T01:15:00+00:00'):
            now = datetime.fromisoformat(date).timestamp()
            window = day_window(policy, now)
            self.assertLessEqual(window['start'], now)
            self.assertGreater(window['end'], now)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.window = {'start': 100, 'end': 1000, 'day': 'test'}
        self.deals, self.histories, self.positions = [], {}, ()
        self.account = NS(balance=10000, equity=10000, credit=0)
        self.mt = NS(DEAL_TYPE_BUY=0, DEAL_TYPE_SELL=1, DEAL_TYPE_BALANCE=2,
                     DEAL_ENTRY_IN=0, DEAL_ENTRY_OUT=1, DEAL_ENTRY_OUT_BY=3,
                     account_info=lambda: self.account, positions_get=lambda: self.positions,
                     history_deals_get=self.history)
    def history(self, *args, **kwargs):
        return self.histories.get(kwargs['position']) if kwargs else tuple(self.deals)
    def deal(self, ticket, pid=1, entry=1, profit=0, timestamp=150000, **kwargs):
        return NS(ticket=ticket, position_id=pid, type=kwargs.pop('type', 0), entry=entry,
                  profit=profit, commission=kwargs.pop('commission', 0), swap=kwargs.pop('swap', 0),
                  fee=kwargs.pop('fee', 0), volume=kwargs.pop('volume', 1), time_msc=timestamp, **kwargs)
    def observe(self):
        with patch('time.time', return_value=200):
            return daily_observe(self.mt, self.window)
    def closed(self, pid=1, profit=-10):
        first = self.deal(pid*10, pid, 0, timestamp=50000, commission=-2)
        last = self.deal(pid*10+1, pid, profit=profit, swap=-1, fee=-1)
        self.deals.append(last)
        self.histories[pid] = [first, last]
    def test_overnight_closed_loss_counts_all_costs_once(self):
        self.closed(profit=1)
        result = self.observe()
        self.assertEqual(1, result['losses'])
        self.assertEqual('10001', result['reference_balance'])
    def test_deposits_reconstruct_start_balance(self):
        self.deals = [self.deal(1, type=2, profit=1000)]
        self.account.balance = self.account.equity = 11000
        result = self.observe()
        self.assertEqual('10000', result['reference_balance'])
        self.assertEqual('1000', result['cash_flow'])
    def test_partial_close_still_open_is_not_counted(self):
        self.closed()
        self.positions = (NS(identifier=1, volume=.5),)
        self.assertEqual(0, self.observe()['losses'])
    def test_multiple_partial_exit_deals_count_one_losing_position(self):
        self.closed()
        self.histories[1][1].volume = .5
        second = self.deal(12, volume=.5, profit=5, timestamp=160000)
        self.histories[1].append(second)
        self.deals.append(second)
        self.assertEqual(1, self.observe()['losses'])
    def test_missing_entry_history_blocks(self):
        self.closed()
        self.histories[1] = self.histories[1][1:]
        with self.assertRaises(ValueError): self.observe()
    def test_none_history_and_credit_and_unknown_deal_block(self):
        for mode in ('none', 'credit', 'unknown', 'reversal'):
            with self.subTest(mode=mode):
                self.account.credit = 1 if mode == 'credit' else 0
                self.deals = [self.deal(1, type=3)] if mode == 'unknown' else [self.deal(1, entry=2)] if mode == 'reversal' else []
                self.mt.history_deals_get = (lambda *a, **k: None) if mode == 'none' else self.history
                with self.assertRaises(ValueError): self.observe()
    def test_balance_change_during_snapshot_blocks(self):
        before = NS(balance=10000, equity=10000, credit=0)
        after = NS(balance=9900, equity=9900, credit=0)
        with patch.object(self.mt, 'account_info', side_effect=[before, after]), self.assertRaises(ValueError):
            self.observe()
    def test_duplicate_deal_and_position_change_block(self):
        self.closed()
        self.deals.append(self.deals[0])
        with self.assertRaises(ValueError): self.observe()
        self.deals.pop()
        with patch.object(self.mt, 'positions_get', side_effect=[(), (NS(identifier=4, volume=1),)]), self.assertRaises(ValueError):
            self.observe()
    def test_new_history_during_read_blocks_even_if_balance_is_unchanged(self):
        with patch.object(self.mt, 'history_deals_get', side_effect=[[], [self.deal(1, type=2, profit=0)]]), self.assertRaises(ValueError):
            self.observe()


class GateTests(unittest.TestCase):
    def setUp(self):
        fixtures.ExecutionTests.setUp(self)
        self.policy = daily_policy({'max_loss_percent': '5', 'max_losses': 2})
        self.b.config['accounts']['USER']['daily_rules'] = self.policy
        self.equity_daily, self.losses = '10000', 0
        self.reference, self.final_breach, self.read_fail = '10000', False, False
        original, outer = self.worker_factory, self
        class DailyWorker(original):
            def call(self, request, timeout=25):
                if request[2] == 'risk_day':
                    if outer.read_fail: return {'failure': 'DAILY_HISTORY'}
                    return observation(outer.equity_daily, outer.losses, reference=outer.reference, window=request[3]['window'])
                if request[2] == 'open' and outer.final_breach:
                    report = observation('9400', window=request[3]['daily_gate']['window'])
                    return {'state': 'daily_blocked', 'submitted': False, 'daily_report': daily_decision(outer.policy, report)}
                return super().call(request, timeout)
        self.b.worker_factory = DailyWorker
    def tearDown(self):
        fixtures.ExecutionTests.tearDown(self)
    def test_entry_checks_day_and_passes_gate_to_worker(self):
        self.executor.entry(self.intent)
        execution = next(p for op, p in self.operations if op == 'open')
        self.assertEqual(self.policy, execution['daily_gate']['policy'])
        self.assertEqual('10000', execution['daily_gate']['reference_balance'])
    def test_losing_positions_block_direct_entry_without_send(self):
        self.losses = 2
        with self.assertRaises(TradeError) as error: self.executor.entry(self.intent)
        self.assertEqual('DAILY_LIMIT', error.exception.code)
        self.assertEqual(0, self.sent)
        self.assertEqual('rejected', self.b.store.db.execute('SELECT state FROM broker_jobs').fetchone()[0])
    def test_latch_survives_new_gate_and_equity_recovery(self):
        self.equity_daily = '9500'
        self.assertFalse(DailyGate(self.b).check('USER')['approved'])
        self.equity_daily = '11000'
        self.assertFalse(DailyGate(self.b).check('USER')['approved'])
        key = DailyGate(self.b).check('USER')['window']
        with patch('linux_mt5.bridge.daily.day_window', return_value=dict(key, start=key['end'], end=key['end']+86400)):
            self.assertTrue(DailyGate(self.b).check('USER')['approved'])
    def test_dry_run_writes_no_reference_or_latch_or_receipt(self):
        self.equity_daily = '9500'
        with self.assertRaises(TradeError): self.executor.entry(self.intent, dry_run=True)
        self.assertEqual(0, self.b.store.db.execute('SELECT count(*) FROM states').fetchone()[0])
        self.assertEqual(0, self.b.store.db.execute('SELECT count(*) FROM broker_jobs').fetchone()[0])
    def test_missing_history_blocks_and_reference_drift_is_detected(self):
        DailyGate(self.b).check('USER')
        self.reference = '10001'
        with self.assertRaises(TradeError): DailyGate(self.b).check('USER')
        self.reference, self.read_fail = '10000', True
        with self.assertRaises(TradeError): self.executor.entry(self.intent)
        self.assertEqual(0, self.sent)
    def test_sl_cannot_exceed_remaining_daily_budget(self):
        self.equity_daily = '9501'
        with self.assertRaises(TradeError) as error: self.executor.entry(self.intent)
        self.assertEqual('DAILY_RISK_BUDGET', error.exception.code)
        self.assertEqual(0, self.sent)
        self.equity_daily = '9600'
        self.assertTrue(DailyGate(self.b).check('USER')['approved'])
    def test_latch_survives_database_and_bridge_reopen(self):
        self.equity_daily = '9500'
        DailyGate(self.b).check('USER')
        factory = self.b.worker_factory
        self.b.close()
        config = json.loads(self.config.read_text())
        config['accounts']['USER']['daily_rules'] = self.policy
        self.config.write_text(json.dumps(config))
        self.b = Bridge(self.home, self.config, worker_factory=factory)
        self.equity_daily = '10000'
        self.assertFalse(DailyGate(self.b).check('USER')['approved'])
    def test_final_worker_rejection_is_known_no_send_and_latches(self):
        self.final_breach = True
        result = self.executor.entry(self.intent)
        self.assertEqual('rejected', result['status'])
        self.assertFalse(result['submitted'])
        self.final_breach = False
        self.assertFalse(DailyGate(self.b).check('USER')['approved'])
        self.assertTrue(self.executor.entry(self.intent)['replayed'])
    def test_daily_limit_never_blocks_manual_close(self):
        self.executor.entry(self.intent)
        self.losses, self.equity_daily = 2, '9000'
        self.assertEqual('closed', self.executor.close('USER', '50', 'exit')['status'])
    def test_known_daily_rejection_recovers_after_domain_crash(self):
        self.final_breach = True
        with patch.object(self.executor, 'save', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.executor.entry(self.intent)
        self.assertEqual('unknown', self.b.store.db.execute('SELECT state FROM broker_jobs').fetchone()[0])
        self.assertEqual('rejected', self.executor.reconcile(self.intent.request_id)['status'])
        self.assertFalse(DailyGate(self.b).check('USER')['approved'])
    def test_cli_set_show_clear_never_calls_broker(self):
        self.b.close()
        args = ['--home', str(self.home), '--backend', 'mt5', '--bridge-config', str(self.config), 'risk', 'daily']
        for action in (['set', '--max-loss-percent', '5', '--max-losses', '2'], ['show'], ['clear']):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(0, main(args+action+['--account', 'USER']), out.getvalue())
            result = json.loads(out.getvalue())['data']
            self.assertEqual(action[0] != 'clear', result['enabled'])
        self.assertEqual([], self.operations)


class FinalGateTests(unittest.TestCase):
    def test_injected_payload_has_standalone_daily_functions(self):
        from linux_mt5.bridge.transport import TerminalWorker
        namespace = {'__name__': 'mt5_persistent'}
        exec(compile(TerminalWorker([]).source, 'injected_worker', 'exec'), namespace)
        observe, decide, _ = namespace['daily_functions']()
        self.assertIs(observe, namespace['daily_observe'])
        self.assertTrue(decide({'max_losses': 2}, observation())['approved'])

    def test_allowed_entry_reaches_order_send_after_refresh(self):
        def send(_): raise RuntimeError('order_send reached')
        mt = NS(order_send=send)
        funds = NS(balance=10000, equity=10000)
        payload = {'deadline': time.time()+90, 'balance': 10000, 'risk_percent': 2,
                   'daily_gate': {'policy': {'max_loss_percent': '5'}, 'window': {'start': 0, 'end': 1000000000000}, 'reference_balance': '10000'}}
        def prepare(*args, **kwargs):
            kwargs['report']['estimated_loss'] = 50
            return {}
        functions = (lambda *a: observation(), daily_decision, lambda v: __import__('decimal').Decimal(str(v)))
        with patch.object(worker, 'account', return_value=funds), patch.object(worker, 'empty'), patch.object(worker, 'prepare', side_effect=prepare) as checks, patch.object(worker, 'daily_functions', return_value=functions):
            with self.assertRaisesRegex(RuntimeError, 'order_send reached'):
                worker.execute(mt, {'diagnostics': True}, 'open', payload)
        self.assertEqual(2, checks.call_count)

    def test_slow_history_cannot_submit_expired_entry(self):
        mt = NS(order_send=lambda _: self.fail('Expired entry must not send'))
        funds = NS(balance=10000, equity=10000)
        payload = {'deadline': 150, 'balance': 10000,
                   'daily_gate': {'policy': {'max_losses': 2}, 'window': {'start': 0, 'end': 1000000000000}, 'reference_balance': '10000'}}
        def prepare(*args, **kwargs):
            kwargs['report']['estimated_loss'] = 50
            return {}
        functions = (lambda *a: observation(), daily_decision, lambda v: __import__('decimal').Decimal(str(v)))
        with patch.object(worker, 'account', return_value=funds), patch.object(worker, 'empty'), patch.object(worker, 'prepare', side_effect=prepare) as checks, patch.object(worker, 'daily_functions', return_value=functions), patch('time.time', side_effect=[100, 200]):
            result = worker.execute(mt, {'diagnostics': True}, 'open', payload)
        self.assertEqual(2, checks.call_count)
        self.assertFalse(result['submitted'])
        self.assertEqual('DAILY_RECHECK_FAILED', result['daily_error'])

    def test_worker_rechecks_remaining_sl_budget(self):
        mt = NS(order_send=lambda _: self.fail('Remaining budget is insufficient'))
        funds = NS(balance=10000, equity=9510)
        payload = {'deadline': time.time()+90, 'balance': 10000,
                   'daily_gate': {'policy': {'max_loss_percent': '5'}, 'window': {'start': 0, 'end': 1000000000000}, 'reference_balance': '10000'}}
        def prepare(*args, **kwargs):
            kwargs['report']['estimated_loss'] = 50
            return {}
        functions = (lambda *a: observation('9510'), daily_decision, lambda v: __import__('decimal').Decimal(str(v)))
        with patch.object(worker, 'account', return_value=funds), patch.object(worker, 'empty'), patch.object(worker, 'prepare', side_effect=prepare), patch.object(worker, 'daily_functions', return_value=functions):
            result = worker.execute(mt, {'diagnostics': True}, 'open', payload)
        self.assertEqual('DAILY_RISK_BUDGET', result['daily_error'])
        self.assertFalse(result['submitted'])

    def test_recheck_blocks_after_prepare_without_order_send(self):
        policy = daily_policy({'max_loss_percent': '5'})
        gate = {'policy': policy, 'window': {'start': 0, 'end': 1000000000000}, 'reference_balance': '10000'}
        mt = NS(order_send=lambda _: self.fail('Daily breach must not submit'))
        funds = NS(balance=10000, equity=10000)
        payload = {'deadline': time.time()+90, 'balance': 10000, 'daily_gate': gate}
        functions = (lambda *a: observation('9500'), daily_decision, lambda v: __import__('decimal').Decimal(str(v)))
        with patch.object(worker, 'account', return_value=funds), patch.object(worker, 'empty'), patch.object(worker, 'prepare', return_value={'estimated_loss': 50}), patch.object(worker, 'daily_functions', return_value=functions):
            result = worker.execute(mt, {'diagnostics': True}, 'open', payload)
        self.assertEqual('daily_blocked', result['state'])
        self.assertFalse(result['submitted'])
    def test_history_failure_before_send_is_known_rejection(self):
        gate = {'policy': {'max_losses': 2}, 'window': {'start': 0, 'end': 1000000000000}, 'reference_balance': '10000'}
        mt = NS(order_send=lambda _: self.fail('No history: must not send'))
        funds = NS(balance=10000)
        payload = {'deadline': time.time()+90, 'balance': 10000, 'daily_gate': gate}
        def unavailable(*args): raise ValueError('history unavailable')
        with patch.object(worker, 'account', return_value=funds), patch.object(worker, 'empty'), patch.object(worker, 'prepare', return_value={}), patch.object(worker, 'daily_functions', return_value=(unavailable, None, None)):
            result = worker.execute(mt, {'diagnostics': True}, 'open', payload)
        self.assertEqual('DAILY_RECHECK_FAILED', result['daily_error'])
        self.assertFalse(result['submitted'])
