import ast
import contextlib
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_CEILING, ROUND_DOWN
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError
from linux_mt5.units.data import Store
from linux_mt5.units.phase import Phase
from linux_mt5.units import phase_policy as policy
import test_bridge as bridge_fixtures
from linux_mt5.bridge.client import Bridge

FIXTURES = Path(__file__).parent/'fixtures'/'legacy'


def config(phase=1, profile='five-pairs', run_id='run-001'):
    return dict(schema_version='1.0', run_id=run_id, profile=profile, day='2026-12-23',
                base_balance='6000', personal_base='200', currency='USD', symbol='XAUUSD',
                prop={'volume':'0.8','minimum':'.01','step':'.01','maximum':'100','stop_cash':'120'},
                personal={'volume':{1:'.10',2:'.18',3:'.27'}[phase], 'minimum':'.01','step':'.01','maximum':'100'})


def snapshot(balance='6000', equity=None, personal='200', pnl=None, day_pnl='0', count=0, losses=0):
    return dict(prop_balance=balance, prop_equity=balance if equity is None else equity, personal_balance=personal,
                phase_pnl=str(Decimal(balance)-6000) if pnl is None else pnl, day_pnl=day_pnl, count=count, losses=losses)


def original_method(path, class_name, name, namespace):
    tree = ast.parse((FIXTURES/path).read_text())
    cls = next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name==class_name)
    method = next(node for node in cls.body if isinstance(node,ast.FunctionDef) and node.name==name)
    exec(compile(ast.Module(body=[method],type_ignores=[]),path,'exec'),namespace)
    return namespace[name]


class CalculatorTests(unittest.TestCase):
    def test_default_first_loss_and_phase_targets(self):
        for phase,target,personal in [(1,'6480.00','0.10'),(2,'6300.00','0.18'),(3,'6360.00','0.27')]:
            quote = policy.quote(policy.normalize(phase,config(phase)),snapshot())
            self.assertTrue(quote['entry_allowed'])
            self.assertEqual('120.00',quote['prop']['sl_cash'])
            self.assertEqual(target,quote['target_balance'])
            self.assertEqual(Decimal(personal),Decimal(quote['personal']['volume']))
            self.assertFalse(quote['broker_verified'])

    def test_after_loss_target_is_remaining_balance_gap(self):
        for phase,expected in [(1,'600.00'),(2,'420.00'),(3,'480.00')]:
            result = policy.quote(policy.normalize(phase,config(phase)),snapshot('5880',day_pnl='-120',count=1,losses=1))
            self.assertEqual(expected,result['prop']['tp_cash'])
            self.assertLessEqual(Decimal(result['prop']['sl_cash']),Decimal('117.60'))

    def test_custom_profit_target_preserves_legacy_positive_range(self):
        value=config();value['target_percent']='150'
        result=policy.quote(policy.normalize(1,value),snapshot())
        self.assertEqual('15000.00',result['target_balance'])
        self.assertTrue(result['entry_allowed'])

    def test_resize_matches_original_account_phase_method(self):
        namespace = dict(Decimal=Decimal,ROUND_CEILING=ROUND_CEILING,ROUND_DOWN=ROUND_DOWN,ROLES=('prop','personal'))
        size = original_method('account_phase.py','AccountPhase','size_entry',namespace)
        for phase in (2,3):
            for equity in ('6000','5880','5801','3215','1400','400'):
                cfg = policy.normalize(phase,config(phase,'legacy-selected'))
                state = dict(base=6000,quotes={'prop':{'balance':6000,'equity':float(equity)}},
                             sizing={'stop_cash':120,'prop':{'volume':.8,'minimum':.01,'step':.01},
                                     'personal':{'volume':float(cfg['personal']['volume']),'minimum':.01,'step':.01}},
                             settings={'prop':{},'personal':{}})
                result = policy.quote(cfg,snapshot(equity=equity))
                try:
                    size(None,phase,state)
                except ValueError:
                    self.assertFalse(result['entry_allowed']); continue
                self.assertTrue(result['entry_allowed'])
                self.assertEqual(Decimal(str(state['settings']['prop']['volume'])),Decimal(result['prop']['volume']))
                self.assertEqual(Decimal(str(state['settings']['personal']['volume'])),Decimal(result['personal']['volume']))
                self.assertEqual(Decimal(str(state['settings']['prop']['sl'])),Decimal(result['prop']['sl_cash']))

    def test_tp_and_personal_guard_match_original_broker_intent(self):
        import math
        namespace = dict(math=math,PERSONAL_GUARD_MARGIN=5,require=lambda value: value or (_ for _ in ()).throw(ValueError()))
        intent = original_method('broker.py','Direct','intent',namespace)
        for phase in (1,2,3):
            cfg = policy.normalize(phase,config(phase))
            result = policy.quote(cfg,snapshot('5880',day_pnl='-120',count=1,losses=1))
            state = dict(last=60,target=float(cfg['target_balance']),quotes={'prop':{'balance':5880},'personal':{'balance':200}},
                         settings={'prop':{'volume':float(result['prop']['volume']),'sl':float(result['prop']['sl_cash'])},
                                   'personal':{'volume':float(result['personal']['volume'])}})
            primary = intent(None,phase,state,'prop','BUY')
            follower = intent(None,phase,state,'personal','SELL')
            self.assertEqual(Decimal(str(primary['tp'])),Decimal(result['prop']['tp_cash']))
            self.assertEqual(Decimal(str(follower['guard_loss'])),Decimal(result['personal']['guard_loss']))

    def test_profile_difference_is_explicit(self):
        value = config(); del value['profile']
        with self.assertRaises(TradeError): policy.normalize(1,value)
        selected = policy.normalize(1,config(profile='legacy-selected'))
        five = policy.normalize(1,config())
        sample = snapshot('5880',day_pnl='-120',count=1,losses=1)
        self.assertEqual('ended',policy.quote(selected,sample)['status'])
        self.assertTrue(policy.quote(five,sample)['entry_allowed'])

    def test_limits_and_personal_exhaustion_are_inclusive(self):
        cfg = policy.normalize(1,config())
        cases = [(snapshot('6480'), 'passed'),(snapshot('5400',day_pnl='0'), 'failed'),
                 (snapshot('5700',day_pnl='-300'), 'failed'),(snapshot(personal='0'),'exhausted'),
                 (snapshot(count=5),'ended'),(snapshot(count=2,losses=2),'day_limit')]
        for observed,expected in cases:
            self.assertEqual(expected,policy.quote(cfg,observed)['status'])

    def test_projected_daily_and_total_loss_blocks_before_actual_breach(self):
        cfg = policy.normalize(1,config())
        self.assertEqual('PROJECTED_DAILY_LOSS',policy.quote(cfg,snapshot('5760',day_pnl='-240',count=2))['reason'])
        self.assertEqual('PROJECTED_TOTAL_LOSS',policy.quote(cfg,snapshot('5480',day_pnl='0',count=4))['reason'])
        self.assertTrue(policy.quote(cfg,snapshot(day_pnl='-180',count=3,losses=1))['entry_allowed'])

    def test_passed_payout_is_separated_from_cash(self):
        cfg = policy.normalize(3,config(3))
        result = policy.quote(cfg,snapshot('6360',personal='78.50'))
        self.assertEqual('-299.00',result['project_cash_net'])
        self.assertEqual('288.00',result['hypothetical_payout'])
        self.assertEqual('-11.00',result['project_net_with_hypothetical_payout'])

    def test_invalid_funds_grids_counters_and_precision_are_rejected(self):
        for key,value in [('base_balance','NaN'),('personal_base','0'),('daily_max_losses',True),('max_pairs',0)]:
            cfg=config(); cfg[key]=value
            with self.assertRaises((TradeError,ArithmeticError)): policy.normalize(1,cfg)
        cfg=config(); cfg['prop']['minimum']='.015'
        with self.assertRaises(TradeError): policy.normalize(1,cfg)
        cfg=policy.normalize(1,config())
        for observed in (snapshot(pnl='1'),snapshot(count=0,losses=1),snapshot(balance='6000.001')):
            with self.assertRaises(TradeError): policy.quote(cfg,observed)

    def test_low_equity_never_increases_volume_or_uses_minimum_over_budget(self):
        cfg=policy.normalize(1,config())
        for equity in ('6000','3000','500','10','0','-1'):
            result=policy.quote(cfg,snapshot(equity=equity))
            if result['entry_allowed']:
                self.assertLessEqual(Decimal(result['prop']['volume']),Decimal('.8'))
                self.assertLessEqual(Decimal(result['prop']['sl_cash']),Decimal(equity)*Decimal('.02'))
            else: self.assertNotIn('prop',result)

    def test_pure_cli_does_not_create_store_or_bridge(self):
        document={'config':config(),'snapshot':snapshot()}
        with patch('sys.stdin',io.StringIO(json.dumps(document))), patch('linux_mt5.cli.Store',side_effect=AssertionError('No store')), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(0,main(['--backend','mt5','phase','evaluate','1','--input','-']),out.getvalue())
        self.assertTrue(json.loads(out.getvalue())['data']['entry_allowed'])


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.home=Path(self.tmp.name)
        self.store=Store(self.home);self.phase=Phase(self.store)
    def tearDown(self): self.store.close();self.tmp.cleanup()
    def start(self,phase=1,**kwargs):
        self.phase.configure(phase,config(phase,**kwargs));return self.phase.change(phase,'start')
    def record(self,event='pair-1',prop='-120',personal='15',phase=1,day='2026-12-23'):
        return self.phase.record(phase,{'event_id':event,'day':day,'prop_net':prop,'personal_net':personal})

    def test_configure_replay_and_preview_respect_lifecycle(self):
        self.phase.configure(1,config())
        self.assertTrue(self.phase.configure(1,config())['replayed'])
        self.assertFalse(self.phase.preview(1,'6000')['entry_allowed'])
        self.phase.change(1,'start')
        self.assertTrue(self.phase.preview(1,'6000')['entry_allowed'])
        self.phase.change(1,'stop')
        self.assertFalse(self.phase.preview(1,'6000')['entry_allowed'])

    def test_record_replay_survives_restart_without_double_count(self):
        self.start(); first=self.record()
        self.store.close();self.store=Store(self.home);self.phase=Phase(self.store)
        second=self.record()
        self.assertTrue(second['replayed']);self.assertEqual(first['prop_balance'],second['prop_balance'])
        self.assertEqual(1,self.phase.status(1)['count'])
        with self.assertRaises(TradeError): self.record(prop='-119')

    def test_loss_then_dynamic_target_win_passes_each_phase(self):
        for i in (1,2,3):
            self.start(i)
            self.record(phase=i)
            preview=self.phase.preview(i,'5880')
            result=self.record('pair-2',preview['prop']['tp_cash'],'-100',phase=i)
            self.assertEqual('passed',result['status'])
            self.assertEqual(preview['target_balance'],result['prop_balance'])
            self.assertFalse(result['broker_verified'])
            self.phase.archive(i)

    def test_two_losses_wait_for_explicit_later_day(self):
        self.start();self.record();result=self.record('pair-2','-100','12')
        self.assertEqual('day_limit',result['status'])
        with self.assertRaises(TradeError): self.record('pair-3')
        with self.assertRaises(TradeError): self.phase.next_day(1,'2026-12-23')
        result=self.phase.next_day(1,'2026-12-24')
        self.assertEqual(2,result['count']);self.assertEqual(0,result['losses']);self.assertEqual('0.00',result['day_pnl'])
        self.record('pair-3','10','-1',day='2026-12-24')

    def test_five_pairs_stop_and_single_pair_profile_differs(self):
        self.start()
        for n in range(5): result=self.record(str(n),'0','0')
        self.assertEqual('ended',result['status']);self.phase.archive(1)
        self.start(profile='legacy-selected',run_id='run-002')
        self.assertEqual('ended',self.record()['status'])

    def test_daily_drawdown_and_personal_exhaustion_end_run(self):
        self.start()
        self.assertEqual('failed',self.record(prop='-300')['status'])
        self.phase.archive(1);self.start(run_id='run-002')
        self.assertEqual('exhausted',self.record(personal='-200')['status'])

    def test_positive_result_below_target_does_not_claim_pass(self):
        self.start()
        self.assertEqual('active',self.record(prop='10',personal='-1')['status'])

    def test_archive_preserves_history_and_forbids_reusing_run_id(self):
        self.start();self.phase.change(1,'stop');archived=self.phase.archive(1)
        self.assertEqual('setup',self.phase.status(1)['status'])
        self.assertEqual(archived,self.phase.history(1)[0])
        with self.assertRaises(TradeError): self.phase.configure(1,config())

    def test_configured_run_must_be_archived_before_another_is_active(self):
        self.start();self.phase.configure(2,config(2))
        self.phase.change(1,'stop')
        with self.assertRaises(TradeError): self.phase.change(2,'start')
        self.phase.archive(1);self.phase.change(2,'start')

    def test_no_trades_or_broker_state_are_written(self):
        self.start();self.record()
        self.assertEqual(0,self.store.db.execute('SELECT count(*) FROM positions').fetchone()[0])
        self.assertEqual(0,self.store.db.execute('SELECT count(*) FROM requests').fetchone()[0])
        self.assertIsNone(self.store.db.execute("SELECT 1 FROM sqlite_master WHERE name='broker_jobs'").fetchone())

    def test_composite_event_names_do_not_collide_across_runs(self):
        self.start(run_id='a:b');self.record('c','0','0')
        self.phase.change(1,'stop');self.phase.archive(1)
        self.start(run_id='a');result=self.record('b:c','0','0')
        self.assertNotIn('replayed',result);self.assertEqual('a',result['run_id'])

    def test_concurrent_record_replay_changes_balances_once(self):
        self.start()
        value={'event_id':'pair-1','day':'2026-12-23','prop_net':'-120','personal_net':'15'}
        def record():
            store=Store(self.home)
            try: return Phase(store).record(1,value)
            finally: store.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _: record(),range(2)))
        self.assertEqual(1,sum(result.get('replayed',False) for result in results))
        self.assertEqual('5880.00',self.phase.status(1)['prop_balance'])
        self.assertEqual(1,self.phase.status(1)['count'])

    def test_cli_independent_configure_record_preview_archive(self):
        path=self.home/'config.json';path.write_text(json.dumps(config()))
        event=self.home/'event.json';event.write_text(json.dumps({'event_id':'pair-1','day':'2026-12-23','prop_net':'-120','personal_net':'15'}))
        commands=[['configure','1','--input',str(path)],['start','1'],['record','1','--input',str(event)],
                  ['preview','1','--equity','5880'],['stop','1'],['archive','1'],['history','1']]
        for command in commands:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(0,main(['--home',str(self.home),'phase']+command),out.getvalue())
            self.assertTrue(json.loads(out.getvalue())['ok'])


class NativeMetadataTests(unittest.TestCase):
    def setUp(self): bridge_fixtures.BridgeTests.setUp(self)
    def tearDown(self): bridge_fixtures.BridgeTests.tearDown(self)

    def test_native_phase_book_never_calls_worker_or_changes_simulator_book(self):
        path=self.home/'phase.json';path.write_text(json.dumps(config()))
        factory=lambda *args: Bridge(*args,worker_factory=bridge_fixtures.FakeWorker)
        prefix=['--home',str(self.home),'--backend','mt5','--bridge-config',str(self.config),'phase']
        for args in (['configure','1','--input',str(path)],['start','1'],['preview','1','--equity','6000']):
            with patch('linux_mt5.bridge.client.Bridge',side_effect=factory),contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(0,main(prefix+args),out.getvalue())
        self.assertEqual([],bridge_fixtures.FakeWorker.calls)
        store=Store(self.home)
        try: self.assertEqual('setup',Phase(store).status(1)['status'])
        finally: store.close()
