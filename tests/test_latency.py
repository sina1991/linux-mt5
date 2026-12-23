"""Hot-path invariants. No absolute timing thresholds on shared CI runners."""
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

import test_chain
import test_coordinator
from linux_mt5.contracts import TradeError
from linux_mt5.units import latency
from linux_mt5.units.coordinator import Coordinator
from linux_mt5.units.data import Store
from linux_mt5.units.reservations import check_reservation
from linux_mt5.units.tracking import track


class StorageTests(unittest.TestCase):
    def test_existing_database_backfill_and_rollback(self):
        with tempfile.TemporaryDirectory() as home:
            db=sqlite3.connect(Path(home)/'simulator.sqlite')
            db.execute('CREATE TABLE states(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
            db.execute('PRAGMA user_version=1')
            db.executemany('INSERT INTO states VALUES(?,?)',[
                ('pair:'+str(i),json.dumps(dict(status='completed',prop='P'))) for i in range(500)])
            active=dict(request_id='pending',status='review',prop='P',personal='S')
            db.execute('INSERT INTO states VALUES(?,?)',('pair:pending',json.dumps(active)))
            db.commit()
            db.close()
            store=Store(home)
            try:
                self.assertEqual([active],list(store.active_pairs()))
                if 'INDEXED BY' in store.active_sql:
                    plan=store.db.execute('EXPLAIN QUERY PLAN '+store.active_sql).fetchone()
                    self.assertIn('unresolved_pairs',plan[-1])
                with self.assertRaises(TradeError):
                    check_reservation(store,'S','other')
                with self.assertRaises(RuntimeError),store.transaction():
                    store.set_state('pair:pending',dict(active,status='completed'))
                    self.assertEqual([],list(store.active_pairs()))
                    raise RuntimeError('interrupted')
                self.assertEqual([active],list(store.active_pairs()))
                for status in ('opening','paired','review','paper_open','future_status','completed','rejected'):
                    store.set_state('pair:pending',dict(active,status=status))
                    self.assertEqual(bool(list(store.active_pairs())),status not in ('completed','rejected'))
                self.assertEqual(501,store.db.execute('SELECT count(*) FROM states').fetchone()[0])
            finally:
                store.close()

    def test_pending_index_migration_and_release(self):
        with tempfile.TemporaryDirectory() as home:
            store = Store(home)
            store.db.execute('DROP INDEX IF EXISTS pending_chains')
            chain = dict(accounts=['P','S'],pending='held')
            store.set_state('chain:legacy',chain)
            store.close()
            store = Store(home)
            try:
                for sql in (store.pending_sql, "SELECT value FROM states WHERE key LIKE 'chain:%'"):
                    store.pending_sql = sql
                    store.set_state('chain:legacy',chain)
                    with self.assertRaises(TradeError):
                        check_reservation(store,'P','new')
                    check_reservation(store,'S','held')
                    check_reservation(store,'unrelated','new')
                    store.set_state('chain:legacy',dict(chain,pending=None))
                    check_reservation(store,'P','new')
            finally:
                store.close()

    def test_failure_does_not_leak_context(self):
        sample={}
        with self.assertRaises(TimeoutError):
            latency.measure(sample,latency.worker_call,lambda *a,**kw: self.fail_timeout(),[],1)
        self.assertIn('worker_wait',sample)
        self.assertNotIn('order_send',sample)
        latency.risk(latency.monotonic_ns())
        self.assertNotIn('risk',sample)

    def fail_timeout(self):
        raise TimeoutError()


class SimulatorTimingTests(unittest.TestCase):
    setUp=test_coordinator.CoordinatorTests.setUp
    tearDown=test_coordinator.CoordinatorTests.tearDown
    orders=test_coordinator.CoordinatorTests.orders

    def test_timings_persist_outside_replay_key(self):
        unit=Coordinator(self.store)
        with unit.lanes() as lanes:
            for i in range(3):
                key='timing'+str(i)
                orders=self.orders(key)
                pair=unit.run(key,orders,lanes=lanes)
                timing=pair['latency_ms']
                for field in ('preflight','reservation','lane_skew','prop_risk','personal_risk','initial_observation'):
                    self.assertGreaterEqual(timing[field],0)
                self.assertFalse(any('worker' in k for k in timing))
                self.assertNotIn('latency_ms',pair['payload'])
                self.assertTrue(unit.run(key,orders,lanes=lanes)['replayed'])
                closed=unit.reconcile(key,lanes=lanes,close=True)
                self.assertEqual('completed',closed['status'])
                metrics=track(self.home,pair_id=key)['pairs'][0]['latency_ms']
                self.assertIn('exit_personal_lane',metrics)
                self.assertEqual(metrics['reservation'],timing['reservation'])


class BridgeTimingTests(unittest.TestCase):
    setUp=test_chain.ChainTests.setUp
    step=test_chain.ChainTests.step
    switch=test_chain.ChainTests.switch

    def test_parallel_market_read_and_worker_durations(self):
        barrier=threading.Barrier(2,timeout=2)
        original=self.bridge.worker_factory
        class Measured(original):
            first=True
            def call(self,request,timeout=25):
                op=request[2]
                if self.first and op in ('bars_m1','probe'):
                    self.first=False
                    barrier.wait()
                result=super().call(request,timeout)
                if op=='bars_m1':
                    result.update(rates_ms=1,candle_validation_ms=.2)
                if op in ('open','close'):
                    result.update(tick_read_ms=.03,duration_ms=4,confirm_ms=2,worker_ms=7)
                return result
        for lane in self.lanes:
            lane.factory=Measured
        pair=self.step()
        timings=pair['latency_ms']
        self.assertEqual(2,len(self.sent))
        self.assertEqual(1,timings['rates'])
        self.assertEqual(.2,timings['candle_validation'])
        self.assertEqual(.03,timings['personal_tick_read'])
        self.assertEqual(4,timings['prop_order_send'])
        self.assertAlmostEqual(timings['worker_skew'],abs(timings['personal_worker_start']-timings['prop_worker_start']))
        for key in ('signal','market_and_probes','confirmation_age','prop_worker_wait','personal_risk'):
            self.assertGreaterEqual(timings[key],0)
        self.closed[0]=-120
        self.balances[0]-=120
        self.step()
        final=self.chain.unit.status(pair['request_id'])['latency_ms']
        self.assertEqual(4,final['exit_personal_order_send'])
        self.assertNotIn('exit_prop_order_send',final)

    def test_display_and_paper_have_no_execution_timings(self):
        self.switch(True,True)
        metrics=self.step()['latency_ms']
        self.assertIn('signal',metrics)
        self.assertFalse(any(key.startswith(('prop_','personal_')) for key in metrics))
        self.assertFalse(self.sent)

    def test_dry_run_measures_checks_without_creating_pair(self):
        preview=self.chain.step(self.lanes)
        self.assertIn('prop_risk',preview['latency_ms'])
        self.assertNotIn('prop_worker_wait',preview['latency_ms'])
        self.assertFalse(self.sent)
        self.assertIsNone(self.chain.state()['pending'])


class BenchmarkTests(unittest.TestCase):
    def test_summary_and_offline_aggregation(self):
        import sys
        directory = Path(__file__).resolve().parents[1]/'benchmarks'
        with patch.object(sys,'path',[str(directory),*sys.path]):
            from pair_latency import summary, run
            from ledger_latency import report
        self.assertEqual({'n':100,'p50':50,'p95':95,'p99':99,'max':100},summary(range(1,101)))
        for mode in ('cold','warm'):
            metrics=run(mode,2,1,raw=True)
            self.assertEqual(2,metrics['milliseconds']['prop_lane']['n'])
            self.assertEqual(2,len(metrics['samples_ms']['follower_reconcile']))
        with tempfile.TemporaryDirectory() as home:
            store=Store(home)
            store.set_state('pair:a',dict(protocol=2,payload={},chain={'run_id':'r'},status='paired',
                                         latency_ms={'signal':2},dispatch_ms=3))
            store.set_state('pair:b',dict(protocol=2,payload=dict(routing=['paper','display']),
                                         status='paper_open',latency_ms={'signal':7}))
            store.close()
            self.assertEqual(2,len(report(home)))
            data=report(home,'r')
            self.assertEqual(['broker/broker/paired'],list(data))
            self.assertEqual(2,data['broker/broker/paired']['milliseconds']['signal']['p99'])
