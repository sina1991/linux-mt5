import contextlib
import ast
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
from http.client import HTTPException
import importlib.util
import io
import json
import math
from pathlib import Path
import random
import time
from threading import RLock
from types import SimpleNamespace, MethodType
import unittest
from unittest.mock import patch
import test_broker_executor as fixtures
import test_platform as simulator_fixtures
from linux_mt5.bridge.client import Bridge
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError
from linux_mt5.units import legacy_m1
from linux_mt5.units.legacy_signals import generate, validate_source
from linux_mt5.units.strategy_engine import StrategyEngine, StrategyRunner

FIXTURES = Path(__file__).parent/'fixtures'/'legacy'
NOW = datetime(2026, 12, 23, 12, 0, 5, tzinfo=timezone.utc).timestamp()
END = int(NOW//60)*60


def load(name):
    spec = importlib.util.spec_from_file_location('reference_'+name, FIXTURES/(name+'.py'))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def rows(algorithm='immediate', bull=True, now=NOW):
    prices = [(2000,2001,1999,2000.5), (2000,2005,1999,2004), (2004,2006,2003,2005)]
    if algorithm == 'spike': prices = [prices[1]]
    end = int(now//60)*60
    result = []
    for i, (opened, high, low, closed) in enumerate(prices):
        if not bull: opened, high, low, closed = 4000-opened, 4000-low, 4000-high, 4000-closed
        result.append(dict(openTime=datetime.fromtimestamp(end-60*(len(prices)-i), timezone.utc).isoformat(),
                           isOpen=False, open=opened, high=high, low=low, close=closed))
    return result


def specification(algorithm='immediate', bull=True, now=NOW):
    return dict(schema_version='1.0', strategy=algorithm, scope='phase1-run-001', symbol='XAUUSD',
                armed_at=int(now//60)*60-60, bars=rows(algorithm, bull, now),
                order=dict(account_id='USER', symbol='XAUUSD', volume='.10', sl='50', tp='100', unit='cash'))


class ParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original, cls.feeds, cls.policy = load('immediate'), load('feeds'), load('phase_policy')

    def test_exact_fixtures_match_pinned_git_blobs(self):
        manifest = json.loads((FIXTURES/'manifest.json').read_text())
        for path, digest in manifest['files'].items():
            raw = (FIXTURES/Path(path).name).read_bytes()
            self.assertEqual(digest, hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest())

    def test_detector_and_signal_match_for_bull_and_bear(self):
        for algorithm in ('immediate', 'spike'):
            for bull in (True, False):
                raw = rows(algorithm, bull)
                original = self.original.build(raw, NOW, algorithm)
                current = legacy_m1.build(raw, NOW, algorithm)
                self.assertEqual(original, current)
                self.assertEqual(self.feeds.signal(original, NOW, algorithm), legacy_m1.signal(current, NOW, algorithm))
                self.assertEqual(END, legacy_m1.signal(current, NOW, algorithm)[0])

    def test_seeded_random_ohlc_batches_match_reference(self):
        rng = random.Random(343)
        for algorithm in ('immediate', 'spike'):
            for _ in range(250):
                raw = rows('immediate')
                for bar in raw:
                    low = rng.randint(198000,202000)/100
                    height = rng.randint(0,1000)/100
                    bar.update(low=low, high=low+height, open=low+height*rng.random(), close=low+height*rng.random())
                rng.shuffle(raw)
                expected = self.original.build(raw, NOW, algorithm)
                actual = legacy_m1.build(raw, NOW, algorithm)
                self.assertEqual(expected, actual)
                self.assertEqual(self.feeds.signal(expected, NOW, algorithm), legacy_m1.signal(actual, NOW, algorithm))

    def test_pending_and_malformed_batches_match_legacy_codes(self):
        cases = [[], rows()[:-1], rows()+rows()[-1:], rows()+[dict(rows()[-1], isOpen=True)], 'bad', rows()*11]
        for field, value in [('isOpen', 1), ('open', True), ('high', 'NaN'), ('low', 0), ('openTime', 'bad')]:
            case = rows(); case[0][field] = value; cases.append(case)
        for case in cases:
            def outcome(module):
                try: return module.build(case, NOW)
                except ValueError as exc: return type(exc).__name__, str(exc)
            self.assertEqual(outcome(self.original), outcome(legacy_m1))

    def test_signal_freshness_is_half_open_one_minute(self):
        chart = self.original.build(rows(), NOW)
        for now in (END-0.01, END, END+59.999, END+60):
            self.assertEqual(self.feeds.signal(chart, now), legacy_m1.signal(chart, now))
        self.assertIsNone(legacy_m1.signal(chart, END+60))

    def test_session_matches_reference_across_dst_and_weekends(self):
        for day in ('2026-03-09', '2026-03-30', '2026-10-26', '2026-11-02', '2026-12-26'):
            for hour in (7, 8, 12, 21, 22, 23):
                stamp = datetime.fromisoformat(day+f'T{hour:02}:00:00+00:00').timestamp()
                self.assertEqual(self.policy.trading_session(stamp), legacy_m1.trading_session(stamp))
                window = legacy_m1.trading_session(stamp)
                for boundary in (window['opens'], window['closes']):
                    for delta in (-.001, 0, .001):
                        self.assertEqual(self.policy.trading_session(boundary+delta), legacy_m1.trading_session(boundary+delta))

    def legacy_order_sides(self, algorithm, bull):
        # Execute the pinned broker methods against a no-I/O harness, preserving
        # both step() signal inversion and enter() role inversion from the source.
        namespace = dict(time=time, math=math, ThreadPoolExecutor=ThreadPoolExecutor,
                         OPPOSITE={'BUY':'SELL','SELL':'BUY'}, ROLES=('prop','personal'), feeds=self.feeds,
                         FeedRejected=self.original.FeedRejected, FeedPending=self.original.FeedPending,
                         HTTPException=HTTPException, require=lambda value: value or (_ for _ in ()).throw(ValueError()))
        tree = ast.parse((FIXTURES/'broker.py').read_text())
        direct = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'Direct')
        methods = [node for node in direct.body if isinstance(node, ast.FunctionDef) and node.name in ('step', 'enter')]
        self.assertEqual({'step','enter'}, {node.name for node in methods})
        exec(compile(ast.Module(body=methods,type_ignores=[]), 'legacy_broker_methods', 'exec'), namespace)
        state = dict(status='armed', quotes={'prop':{'balance':10000},'personal':{'balance':200}},
                     accounts={'prop': {}, 'personal': {}},
                     base=10000, personal_base=200, pnl=0, personal_pnl=0, day_pnl=0,
                     last=0, armed_at=END-60, count=0, losses=0, entry_strategy=algorithm,
                     settings={'prop':{'sl':50}}, pair={})
        orders = {}
        def intent(i, s, role, side):
            return dict(id=role, side=side, volume=.1, deadline=NOW+60)
        def order(i, s, role, operation, payload):
            self.assertEqual('open', operation)
            orders[role] = payload['side']
            return dict(payload, state='filled', position=1, order_id=2, deal=3, stop_price=4, target_price=5)
        harness = SimpleNamespace(lock={1:RLock()}, load=lambda _: state, refresh=lambda *a: True, save=lambda *a: None,
                                  clock=lambda: NOW, retry_feed=False, size_entry=lambda *a: None,
                                  continues_next_session=lambda _: False,
                                  entry_chart=lambda *a: self.original.build(rows(algorithm,bull), NOW, algorithm),
                                  intent=intent, transport=lambda *a: {'state':'ready'}, request=lambda *a: {'state':'open'},
                                  order=order, monitor=lambda *a: None,
                                  halt=lambda *a: self.fail('Unexpected legacy halt'))
        harness.enter = MethodType(namespace['enter'], harness)
        namespace['step'](harness, 1)
        self.assertEqual('paired', state['status'])
        return orders

    def test_prop_direction_matches_actual_legacy_broker_methods(self):
        for algorithm in ('immediate', 'spike'):
            for bull in (True, False):
                sides = self.legacy_order_sides(algorithm, bull)
                current = generate(specification(algorithm,bull), now=NOW)['request']
                self.assertEqual(sides['prop'].lower(), current['order']['side'])
                self.assertNotEqual(sides['prop'], sides['personal'])


class GeneratorTests(unittest.TestCase):
    def test_actionable_source_has_fixed_expiry_and_stable_id(self):
        first = generate(specification(), now=NOW)
        second = generate(specification(), now=NOW+10)
        self.assertEqual(first['request'], second['request'])
        self.assertEqual(END+60, first['request']['order']['expires_at'])
        self.assertEqual('sell', first['request']['order']['side'])
        self.assertEqual(first['request']['source'], first['plan']['source'])
        self.assertFalse(first['submitted'])

    def test_pair_plan_is_opposite_and_keeps_source(self):
        spec = specification('spike'); spec['personal_account'] = 'PERSONAL'
        result = generate(spec, now=NOW)
        self.assertEqual('two-sides', result['request']['strategy'])
        self.assertEqual(['buy','sell'], [order['side'] for order in result['plan']['orders']])

    def test_unclosed_current_candle_does_not_change_fingerprint(self):
        spec = specification()
        first = generate(spec, now=NOW)['request']
        spec['bars'].append(dict(rows()[0], openTime=datetime.fromtimestamp(END,timezone.utc).isoformat(), isOpen=True))
        self.assertEqual(first, generate(spec, now=NOW)['request'])

    def test_no_pattern_stale_snapshot_and_pre_arm_signal_do_not_enter(self):
        spec = specification(); spec['bars'][2]['low'] = 1999
        self.assertEqual('NO_SIGNAL', generate(spec,now=NOW)['reason'])
        self.assertEqual('waiting', generate(specification(),now=NOW+60)['status'])
        spec = specification(); spec['armed_at'] = END
        self.assertEqual('SIGNAL_BEFORE_ARM', generate(spec,now=NOW)['reason'])

    def test_closed_session_and_weekend_do_not_enter(self):
        for date in ('2026-12-23T23:00:05+00:00','2026-12-26T12:00:05+00:00'):
            now = datetime.fromisoformat(date).timestamp()
            self.assertEqual('SESSION_CLOSED', generate(specification(now=now),now=now)['reason'])

    def test_source_time_side_hash_and_identity_cannot_be_changed(self):
        request = generate(specification(),now=NOW)['request']
        changes = [('confirmed_at', END+60), ('market_hash','bad'), ('direction','bear'), ('scope','other')]
        for key, value in changes:
            altered = deepcopy(request); altered['source'][key] = value
            with self.assertRaises(TradeError): StrategyEngine().evaluate(altered,now=NOW)
        for key, value in [('side','buy'), ('expires_at',END+120)]:
            altered = deepcopy(request); altered['order'][key] = value
            with self.assertRaises(TradeError): StrategyEngine().evaluate(altered,now=NOW)

    def test_future_research_clock_cannot_authorize_current_dispatch(self):
        future = NOW+86400
        request = generate(specification(now=future),now=future)['request']
        with self.assertRaises(TradeError) as error: validate_source(request,now=NOW)
        self.assertEqual('SIGNAL_EXPIRED', error.exception.code)

    def test_unknown_symbol_and_order_fields_are_rejected(self):
        spec = specification(); spec['symbol'] = 'EURUSD'
        with self.assertRaises(TradeError): generate(spec,now=NOW)
        spec = specification(); spec['order']['side'] = 'buy'
        with self.assertRaises(TradeError): generate(spec,now=NOW)

    def test_generate_cli_is_independent_of_store_and_bridge(self):
        with patch('sys.stdin',io.StringIO(json.dumps(specification()))), patch('linux_mt5.cli.Store',side_effect=AssertionError('No store')), contextlib.redirect_stdout(io.StringIO()) as out:
            code = main(['--backend','mt5','strategy','generate','--input','-','--now',str(NOW)])
        self.assertEqual(0,code,out.getvalue())
        self.assertEqual('signal',json.loads(out.getvalue())['data']['status'])


class GeneratedBrokerTests(unittest.TestCase):
    def setUp(self):
        fixtures.ExecutionTests.setUp(self)
        self.runner = StrategyRunner(self.b.store,bridge=self.b)
    def tearDown(self): fixtures.ExecutionTests.tearDown(self)

    def test_generated_entry_uses_broker_risk_and_replays_once(self):
        request = generate(specification(),now=NOW)['request']
        with patch('time.time',return_value=NOW):
            self.assertEqual('filled',self.runner.run(request)['status'])
            self.assertTrue(self.runner.run(request)['replayed'])
        with patch('time.time',return_value=NOW+120):
            self.assertTrue(self.runner.run(request)['replayed'])
        self.assertEqual(1,self.sent)
        execution = next(payload for operation,payload in self.operations if operation=='open')
        self.assertEqual('SELL',execution['side'])
        self.assertEqual('XAUUSD',execution['symbol'])

    def test_generated_entry_cannot_bypass_daily_rules(self):
        request = generate(specification(),now=NOW)['request']
        with patch('time.time',return_value=NOW), patch('linux_mt5.bridge.daily.DailyGate.check',return_value={'approved':False}), self.assertRaises(TradeError):
            self.runner.run(request)
        self.assertEqual(0,self.sent)

    def test_revised_closed_candle_conflicts_without_new_order(self):
        spec = specification()
        first = generate(spec,now=NOW)['request']
        with patch('time.time',return_value=NOW): self.runner.run(first)
        spec['bars'][2]['close'] += .1
        revised = generate(spec,now=NOW)['request']
        self.assertEqual(first['signal_id'],revised['signal_id'])
        with patch('time.time',return_value=NOW), self.assertRaises(TradeError): self.runner.run(revised)
        self.assertEqual(1,self.sent)

    def test_future_generated_signal_is_rejected_before_receipt(self):
        future = NOW+86400
        request = generate(specification(now=future),now=future)['request']
        with patch('time.time',return_value=NOW), self.assertRaises(TradeError): self.runner.run(request)
        self.assertEqual(0,self.b.store.db.execute('SELECT count(*) FROM strategy_runs').fetchone()[0])
        self.assertEqual(0,self.sent)

    def test_native_pair_is_not_silently_dispatched(self):
        spec = specification(); spec['personal_account'] = 'PERSONAL'
        request = generate(spec,now=NOW)['request']
        with patch('time.time',return_value=NOW), self.assertRaises(TradeError) as error: self.runner.run(request)
        self.assertEqual('BACKEND_OPERATION_UNAVAILABLE',error.exception.code)
        self.assertEqual([],self.operations)

    def test_run_generated_cli_has_no_historical_clock_override(self):
        args = ['--home',str(self.home),'--backend','mt5','--bridge-config',str(self.config)]
        factory = lambda *a: Bridge(*a,worker_factory=self.worker_factory)
        with patch('linux_mt5.bridge.client.Bridge',side_effect=factory), patch('time.time',return_value=NOW), patch('sys.stdin',io.StringIO(json.dumps(specification()))), contextlib.redirect_stdout(io.StringIO()) as out:
            code = main(args+['strategy','run-generated','--input','-'])
        self.assertEqual(0,code,out.getvalue())
        self.assertEqual(1,self.sent)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(2,main(args+['strategy','run-generated','--input','-','--now',str(NOW)]))

    def test_waiting_run_generated_does_not_contact_broker(self):
        spec = specification(); spec['armed_at'] = END
        args = ['--home',str(self.home),'--backend','mt5','--bridge-config',str(self.config)]
        factory = lambda *a: Bridge(*a,worker_factory=self.worker_factory)
        with patch('linux_mt5.bridge.client.Bridge',side_effect=factory), patch('time.time',return_value=NOW), patch('sys.stdin',io.StringIO(json.dumps(spec))), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(0,main(args+['strategy','run-generated','--input','-']),out.getvalue())
        self.assertEqual('hold',json.loads(out.getvalue())['data']['status'])
        self.assertEqual([],self.operations)


class SimulatorBoundaryTests(unittest.TestCase):
    def setUp(self): simulator_fixtures.PlatformTest.setUp(self)
    def tearDown(self): simulator_fixtures.PlatformTest.tearDown(self)

    def test_gold_signal_does_not_silently_change_simulator_symbol_model(self):
        spec = specification(); spec['order']['account_id'] = 'PROP'
        request = generate(spec,now=NOW)['request']
        with patch('time.time',return_value=NOW), self.assertRaises(TradeError) as error:
            StrategyRunner(self.store).run(request)
        self.assertEqual('UNSUPPORTED_SYMBOL',error.exception.code)
        self.assertEqual([],self.mt5.positions())
