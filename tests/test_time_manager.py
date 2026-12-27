"""Deterministic time policy and real Bridge gates with fake broker observations."""
import contextlib
import io
import json
import os
from pathlib import Path
import statistics
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.clock_observation import ClockObservation
from linux_mt5.bridge.time_manager import TimeManager
from linux_mt5.bridge.time_policy import tm_profile, tm_offset, tm_epoch, tm_tick, tm_thresholds, tm_samples
from linux_mt5.bridge.terminals import Terminals
from linux_mt5.bridge import worker
from linux_mt5.bridge.daily import day_window
from linux_mt5.units.legacy_m1 import trading_session
from linux_mt5.units.chain_policy import news_blocked
from linux_mt5.contracts import OrderIntent, TradeError
from linux_mt5.cli import main

UTC = 1798027200.0


class TimePolicyTests(unittest.TestCase):
    def test_offsets_and_legacy_migration(self):
        for offset in (0,120,180,-180,30,45,-45,-840,840):
            with self.subTest(offset=offset):
                profile = tm_profile({'tick_offset_minutes':offset})
                raw = int(UTC+offset*60)
                result = tm_tick(raw,raw*1000,UTC,profile,tm_thresholds())
                self.assertEqual('valid',result['validation_status'])
                self.assertEqual(UTC,result['normalized_utc'])
                self.assertEqual(offset,profile['offset_minutes'])
        legacy = tm_profile({})
        self.assertIsNone(legacy['offset_minutes'])
        self.assertEqual(0,legacy['effective_offset_minutes'])
        self.assertEqual(120,legacy['initial_candidate_minutes'])
        self.assertEqual(0,tm_profile({'tick_offset_minutes':0})['offset_minutes'])
        for bad in (-841,841,True,1.5,'120',None):
            with self.assertRaises(ValueError):
                tm_offset(bad)

    def test_no_double_normalization_or_unit_confusion(self):
        self.assertEqual(UTC,tm_epoch(int(UTC)*1000,'ms','utc_epoch'))
        self.assertEqual(UTC,tm_epoch(UTC+7200,'s','broker_shifted',120))
        with self.assertRaisesRegex(ValueError,'TIME_DOUBLE_NORMALIZATION'):
            tm_epoch(UTC,'s','normalized_utc',120)
        for v,unit in [(int(UTC)*1000,'s'),(int(UTC),'ms'),(None,'s')]:
            with self.assertRaises(ValueError):
                tm_epoch(v,unit,'utc_epoch')

    def test_stale_future_missing_invalid_and_wrong_offset(self):
        p = tm_profile({'tick_offset_minutes':120})
        for raw,ms,reason in [(int(UTC+7200-60),int(UTC+7200-60)*1000,'TICK_STALE'),
                              (int(UTC+7200+10),int(UTC+7200+10)*1000,'TICK_FUTURE'),
                              (None,None,'TIMESTAMP_MISSING'),
                              (int(UTC+7200),int(UTC+7201)*1000,'TIMESTAMP_UNIT_INVALID'),
                              (int(UTC),int(UTC)*1000,'TICK_STALE')]:
            self.assertEqual(reason,tm_tick(raw,ms,UTC,p,tm_thresholds())['blocking_reason'])

    def test_seasonal_suggestion_requires_advancing_evidence(self):
        p = tm_profile({'tick_offset_minutes':120})
        samples = []
        for i in (0,5,10):
            raw = int(UTC+i+180*60)
            samples.append(dict(tm_tick(raw,raw*1000,UTC+i,p,tm_thresholds()),mono=i))
        self.assertEqual('insufficient',tm_samples(samples[:1],tm_thresholds())['validation_status'])
        self.assertEqual('insufficient',tm_samples([samples[0]]*3,tm_thresholds())['validation_status'])
        result = tm_samples(samples,tm_thresholds())
        self.assertEqual('mismatch',result['validation_status'])
        self.assertEqual(180,result['suggested_offset'])
        self.assertTrue(result['seasonal_change_possible'])
        self.assertEqual(120,p['effective_offset_minutes'])

    def test_calendar_boundaries_and_manual_multi_deal_timestamps(self):
        window = day_window({'timezone':'UTC','reset_hour':0},UTC)
        self.assertEqual(window['end'],day_window({'timezone':'UTC','reset_hour':0},window['end'])['start'])
        session = trading_session(UTC)
        self.assertFalse(trading_session(session['closes'])['active'])
        spec = dict(news_utc=[UTC+3600],news_valid_until=UTC+86400)
        self.assertTrue(news_blocked(spec,UTC,3600))
        intent = OrderIntent('time-order','PROP','XAUUSD','buy','.1','10','20','cash',UTC+60)
        intent.validate(now=UTC+59)
        with self.assertRaises(TradeError):
            intent.validate(now=UTC+60)
        stamps = [int((UTC+i+7200)*1000) for i in (0,1,3)]
        self.assertEqual([int((UTC+i)*1000) for i in (0,1,3)],
                         [worker.manual_epoch_ms(s,120) for s in stamps])


class TimeManagerTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.home/'bridge.json'
        self.config.write_text(json.dumps(dict(command=['fake'],risk_percent=2,
            terminals={r:{'path':'C:\\'+r+'\\terminal64.exe'} for r in ('PROP','PERSONAL')},
            accounts={r:dict(login=str(i+1),server='test',terminal='C:\\'+r+'\\terminal64.exe',
                             password_env='TIME_TEST_PASSWORD',tick_offset_minutes=offset)
                      for i,(r,offset) in enumerate((('PROP',120),('PERSONAL',0)))})))
        self.enterContext(patch.dict(os.environ,TIME_TEST_PASSWORD='fixture'))
        self.wall,self.mono,self.boot = UTC,100.0,'boot-1'
        self.offsets = {'PROP':120,'PERSONAL':0}
        self.operations = []
        outer = self
        class Worker:
            def __init__(self,command): pass
            def close(self): pass
            def call(self,request,timeout=25):
                path,identity,op,payload = request
                role = 'PERSONAL' if 'PERSONAL' in path else 'PROP'
                outer.operations.append((role,op))
                if op=='terminal_status':
                    return dict(state='observed',processes=[dict(pid=1,created='100',path=path)])
                if op=='time_tick':
                    raw = int(outer.wall+outer.offsets[role]*60)
                    return dict(state='time_tick',time=raw,time_msc=raw*1000)
                if op=='open':
                    outer.assertTrue(identity['time_guard_required'])
                    outer.assertIn('profile',identity['time_guard'])
                    return {'state':'filled'}
                if op=='positions':
                    outer.assertNotIn('time_guard',identity)
                    return {'state':'positions','positions':[]}
                if op=='close':
                    outer.assertNotIn('time_guard',identity)
                    return {'state':'closed'}
                raise AssertionError(op)
        self.b = Bridge(self.home,self.config,worker_factory=Worker)
        self.addCleanup(self.b.close)
        self.clock = ClockObservation(lambda:self.wall,lambda:self.mono,lambda:self.boot)
        self.manager = TimeManager(self.b,self.clock)
        self.enterContext(patch('linux_mt5.bridge.time_manager.ClockObservation',return_value=self.clock))
        self.enterContext(patch('linux_mt5.bridge.terminals.boot_identity',side_effect=lambda:self.boot))
        self.terminals = Terminals(self.b)
        for role in ('PROP','PERSONAL'):
            path = self.terminals.path(role)
            with self.b.terminal_lock('executor:'+path), self.b.terminal_lock(path):
                self.terminals.save(path,'running',dict(pid=1,created='100',path=path),'start')
                self.terminals.set_desired(path, 'resume')

    def advance(self,seconds):
        self.wall+=seconds
        self.mono+=seconds

    def attest(self):
        return self.manager.attest(self.wall,.1,'independent fixture UTC')

    def validate_roles(self,*roles):
        for i in range(3):
            for role in roles:
                self.manager.validate(role)
            if i<2:self.advance(5)

    def test_unknown_clock_and_raw_diagnostics_requires_samples_but_allows_close(self):
        self.assertEqual('unknown',self.manager.status()['clock_health'])
        report = self.manager.validate('PROP')
        self.assertEqual('valid',report['observation']['validation_status'])
        self.assertEqual(UTC,report['normalized_utc_timestamp'])
        self.assertEqual('unknown',report['clock_health'])
        with self.assertRaisesRegex(TradeError,'Validate fresh advancing ticks'):
            self.b.request('PROP','open',{'symbol':'XAUUSD'},request_id='missing')
        self.assertNotIn(('PROP','open'),self.operations)
        self.assertEqual('closed',self.b.request('PROP','close',{},request_id='protective-exit')['state'])

    def test_reconciliation_without_attestation_or_ticks_keeps_unknown_reserved(self):
        from linux_mt5.bridge.executor import BrokerExecutor
        executor = BrokerExecutor(self.b)
        request_id = 'uncertain-entry'
        payload = json.dumps(dict(action='entry',identity=executor.identity('PROP')))
        executor.reserve(request_id,'PROP',payload)
        result = executor.reconcile(request_id)
        self.assertEqual('unknown',result['status'])
        self.assertFalse(result['resend'])
        self.assertEqual([('PROP','positions')],self.operations)

    def test_clock_health_steps_staleness_and_reboot(self):
        self.assertEqual('healthy',self.attest()['clock_health'])
        self.wall -= 3
        self.assertEqual('unsafe',self.manager.status()['clock_health'])
        self.wall += 3
        self.assertEqual('unsafe',self.manager.status()['clock_health'])
        self.attest()
        self.wall += 3
        self.assertEqual('unsafe',self.manager.status()['clock_health'])
        self.attest()
        self.advance(301)
        self.assertEqual('stale',self.manager.status()['clock_health'])
        self.attest()
        self.boot='boot-2'
        self.assertEqual('unknown',self.manager.status()['clock_health'])
        self.assertEqual('degraded',self.manager.attest(self.wall,1.0,'low precision reference')['clock_health'])
        self.assertEqual('unsafe',self.manager.attest(self.wall-10,.1,'bad reference')['clock_health'])

    def test_independent_offsets_entry_guard_no_network_and_replay(self):
        self.validate_roles('PROP','PERSONAL')
        self.assertIsNone(self.b.store.state('time:clock:v1'))
        self.assertEqual('validated',self.manager.show('PROP')['validation_status'])
        self.assertEqual('validated',self.manager.show('PERSONAL')['validation_status'])
        with patch('socket.create_connection',side_effect=AssertionError('network forbidden')):
            self.assertEqual('filled',self.b.request('PROP','open',{'symbol':'XAUUSD'},request_id='entry')['state'])
        self.advance(301)
        self.assertTrue(self.b.request('PROP','open',{'symbol':'XAUUSD'},request_id='entry')['replayed'])
        self.assertEqual(1,self.operations.count(('PROP','open')))

    def test_legacy_samples_and_attestation_are_optional(self):
        self.attest()
        self.validate_roles('PROP')
        entry, profile = self.manager.account('PROP')
        key = self.manager.key('PROP','XAUUSD',entry,profile)
        with self.b.store.transaction():
            self.b.store.set_state(key.replace(':v2:', ':v1:'), self.b.store.state(key))
            self.b.store.set_state(key, [])
        self.assertEqual('OFFSET_UNVERIFIED', self.manager.show('PROP')['entry_blocking_reason'])
        self.validate_roles('PROP')
        self.manager.attest(self.wall-30,.1,'optional diagnostic')
        self.assertEqual('unsafe', self.manager.status()['clock_health'])
        self.manager.entry_guard('PROP','XAUUSD')

    def test_offset_samples_require_current_boot_and_continuous_wall_clock(self):
        self.validate_roles('PROP')
        self.wall += 5
        with self.assertRaisesRegex(TradeError, 'Validate fresh advancing ticks'):
            self.manager.entry_guard('PROP','XAUUSD')
        self.wall -= 5
        self.boot = 'boot-2'
        with self.assertRaisesRegex(TradeError, 'Validate fresh advancing ticks'):
            self.manager.entry_guard('PROP','XAUUSD')

    def test_offset_changes_one_account_and_preserves_zero(self):
        self.validate_roles('PROP','PERSONAL')
        self.manager.offset('PROP',180)
        self.assertEqual(180,self.manager.show('PROP')['offset_minutes'])
        self.assertEqual('insufficient',self.manager.show('PROP')['validation_status'])
        self.assertEqual('validated',self.manager.show('PERSONAL')['validation_status'])
        self.assertEqual(0,self.manager.show('PERSONAL')['offset_minutes'])
        self.assertEqual(120,self.manager.show('PROP')['manual_history_offset_minutes'])
        self.manager.offset('PROP',120)
        self.assertEqual('insufficient',self.manager.show('PROP')['validation_status'])
        self.assertFalse(any(op in ('open','close') for _,op in self.operations))

    def test_suggest_never_mutates_config_and_stale_sample_blocks(self):
        self.validate_roles('PROP')
        self.offsets['PROP']=180
        for i in range(3):
            self.advance(5)
            self.manager.validate('PROP')
        result = self.manager.suggest('PROP')
        self.assertEqual(180,result['suggested_offset'])
        self.assertEqual(120,result['offset_minutes'])
        self.assertFalse(result['automatic_change'])
        with self.assertRaises(TradeError):
            self.manager.entry_guard('PROP','XAUUSD')
        self.assertEqual(120,json.loads(self.config.read_text())['accounts']['PROP']['tick_offset_minutes'])

    def test_daily_history_requires_separate_confirmed_convention(self):
        with self.b.settings.edit() as data:
            data['accounts']['PROP']['daily_rules']={'max_loss_percent':'5'}
        self.b.config=self.b.settings.data
        self.validate_roles('PROP')
        self.assertEqual('HISTORY_TIME_UNVERIFIED',self.manager.show('PROP')['entry_blocking_reason'])
        with self.assertRaises(TradeError) as error:
            self.manager.entry_guard('PROP','XAUUSD')
        self.assertEqual('HISTORY_TIME_UNVERIFIED',error.exception.code)
        self.manager.offset('PROP',120,history_source='utc_epoch',manual_history_offset=0)
        self.advance(1)
        self.validate_roles('PROP')
        self.assertEqual('utc_epoch',self.manager.show('PROP')['history_source'])
        self.assertEqual(0,self.manager.show('PROP')['manual_history_offset_minutes'])
        self.manager.entry_guard('PROP','XAUUSD')

    def test_executor_missing_samples_does_not_reserve_or_probe(self):
        from linux_mt5.bridge.executor import BrokerExecutor
        executor=BrokerExecutor(self.b)
        intent=OrderIntent('blocked','PROP','XAUUSD','buy','.1','10','20','cash',time.time()+60)
        with self.assertRaises(TradeError) as error:
            executor.entry(intent)
        self.assertEqual('OFFSET_UNVERIFIED',error.exception.code)
        self.assertEqual(0,self.b.store.db.execute('SELECT count(*) FROM broker_jobs').fetchone()[0])
        self.assertEqual([],self.operations)

    def test_unvalidated_symbol_and_expired_offset_block(self):
        self.validate_roles('PROP')
        with self.assertRaises(TradeError):
            self.manager.entry_guard('PROP','EURUSD')
        self.advance(181)
        with self.assertRaises(TradeError):
            self.manager.entry_guard('PROP','XAUUSD')

    def test_cli_status_and_offset_are_read_only_to_broker(self):
        self.b.close()
        prefix = ['--backend','mt5','--home',str(self.home),'--bridge-config',str(self.config),'time']
        for args in (['status'],['show','PROP'],['offset','PROP','45'],['suggest','PROP']):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(0,main(prefix+args),out.getvalue())
                self.assertTrue(json.loads(out.getvalue())['ok'])
        self.assertEqual([],self.operations)

    def test_offline_gate_cost(self):
        self.validate_roles('PROP')
        samples=[]
        for _ in range(500):
            start=time.perf_counter_ns()
            self.manager.entry_guard('PROP','XAUUSD')
            samples.append((time.perf_counter_ns()-start)/1000)
        samples.sort()
        print('TIME_GATE_BENCH '+json.dumps(dict(samples=500,median_us=statistics.median(samples),p95_us=samples[474])),flush=True)


class WorkerTimeTests(unittest.TestCase):
    def test_worker_rechecks_final_tick_and_clock_before_send(self):
        profile = tm_profile({'tick_offset_minutes':120})
        guard = dict(profile=profile,thresholds=tm_thresholds(),issued_utc=UTC,expires_utc=UTC+20)
        tick=SimpleNamespace(time=int(UTC+7200),time_msc=int(UTC+7200)*1000)
        mt=SimpleNamespace(symbol_info_tick=lambda _:tick)
        with patch.object(worker.time,'time',return_value=UTC),patch.object(worker.time,'monotonic',return_value=100):
            self.assertIsNone(worker.time_guard_check(mt,'XAUUSD',guard,(UTC,100)))
            tick.time-=60;tick.time_msc-=60000
            self.assertEqual('TICK_STALE',worker.time_guard_check(mt,'XAUUSD',guard,(UTC,100)))
        with patch.object(worker.time,'time',return_value=UTC+10),patch.object(worker.time,'monotonic',return_value=100):
            self.assertEqual('CLOCK_DISCONTINUITY_OR_EXPIRED',worker.time_guard_check(mt,'XAUUSD',guard,(UTC,100)))

    def test_worker_wire_missing_guard_does_not_initialize(self):
        import sys
        mt=Mock()
        req=['C:\\PROP\\terminal64.exe',{'diagnostics':True},'open',{}]
        stdin=SimpleNamespace(buffer=io.BytesIO((json.dumps(req)+'\n').encode()))
        with patch.dict(sys.modules,MetaTrader5=mt),patch.object(worker.sys,'stdin',stdin),contextlib.redirect_stdout(io.StringIO()) as out:
            worker.serve()
        self.assertEqual('time_blocked',json.loads(out.getvalue())['state'])
        mt.initialize.assert_not_called()
        mt.order_send.assert_not_called()

    def test_worker_missing_guard_never_sends(self):
        mt=Mock()
        result=worker.execute(mt,{'time_guard_required':True},'open',{})
        self.assertEqual('time_blocked',result['state'])
        self.assertFalse(result['submitted'])
        mt.order_send.assert_not_called()

    def test_final_guard_known_no_send(self):
        guard = dict(profile=tm_profile({'tick_offset_minutes':0}),thresholds=tm_thresholds(),issued_utc=UTC,expires_utc=UTC+30)
        mt=Mock()
        payload=dict(symbol='XAUUSD',deadline=UTC+30,balance=100)
        with patch.object(worker.time,'time',return_value=UTC),patch.object(worker,'account',return_value=SimpleNamespace(balance=100)),patch.object(worker,'empty'),patch.object(worker,'prepare',return_value={}),patch.object(worker,'time_guard_check',side_effect=[None,'TICK_FUTURE']):
            result=worker.execute(mt,{'time_guard_required':True,'time_guard':guard},'open',payload)
        self.assertEqual('time_blocked',result['state'])
        self.assertFalse(result['submitted'])
        mt.order_send.assert_not_called()
