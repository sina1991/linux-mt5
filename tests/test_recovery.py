"""Offline faults, real SQLite commits, disjoint personal and prop lanes."""
from dataclasses import replace
import time
import unittest
from unittest.mock import Mock, patch

import test_chain
import test_coordinator
import test_broker_executor
from linux_mt5.contracts import TradeError
from linux_mt5.units import emergency, recovery, pair_supervisor
from linux_mt5.units.coordinator import Coordinator
from linux_mt5.units.data import Store
from linux_mt5.units.personal import PersonalController
from linux_mt5.units.tracking import track


class RecoveryTests(unittest.TestCase):
    setUp = test_coordinator.CoordinatorTests.setUp
    tearDown = test_coordinator.CoordinatorTests.tearDown
    orders = test_coordinator.CoordinatorTests.orders

    def test_isolated_personal_port(self):
        lane = Mock()
        order = self.orders()[1]
        control = PersonalController(lane,order,'new-pair','broker')
        control.entry(False)
        lane.call.assert_called_once_with('entry',order,'new-pair',False,'none')
        control.observe()
        lane.call.assert_called_with('observe',order)
        with self.assertRaises(TradeError):
            control.exit(dict(status='unknown',ticket=3))
        control.exit(dict(status='filled',ticket=3))
        lane.call.assert_called_with('exit',order,3,'new-pair:personal:exit')
        with self.assertRaises(TradeError):
            PersonalController(lane,self.orders()[0],'new-pair','broker')

    def test_display_has_no_terminal_capability(self):
        lane = Mock()
        control = PersonalController(lane,self.orders()[1],'new-pair','display')
        for operation in (lambda:control.entry(False),control.observe,
                          lambda:control.exit(dict(ticket=1,status='filled'))):
            with self.assertRaises(TradeError):
                operation()
        self.assertEqual('monitor_only',pair_supervisor.notice(control.order,dict(status='filled'),time.time(),closing=True)['action'])
        lane.call.assert_not_called()

    def test_six_windows_restart_and_no_resend(self):
        clock = Mock(return_value=100)
        with patch.object(recovery,'BOOT','same'),patch.object(recovery,'time',clock):
            clock.monotonic.return_value=100
            unit = Coordinator(self.store)
            result=unit.run('new-pair',self.orders(),faults=('timeout','none'))
            self.assertEqual('review',result['status'])
            fresh = Store(self.home)
            self.addCleanup(fresh.close)
            for age in range(5,31,5):
                clock.monotonic.return_value=100+age
                pair=Coordinator(fresh).reconcile('new-pair')
                self.assertEqual('review',pair['status'])
                self.assertEqual(int(age<30),len(self.mt5.positions()))
            checks=track(self.home,timeline=True)['pairs'][0]['recovery']
            self.assertEqual([5,10,15,20,25,30],[x['due'] for x in checks if x['outcome']=='observed'])
            self.assertEqual(3,fresh.db.execute('SELECT COUNT(*) FROM requests').fetchone()[0])
            self.assertTrue(unit.run('new-pair',self.orders(),faults=('timeout','none'))['replayed'])

    def test_blocked_read_records_missed_checks(self):
        state={'started_at':time.time()}
        with patch.object(recovery,'elapsed',return_value=28):
            recovery.record(state,5,['unknown'])
            self.assertEqual(0,recovery.delay(dict(state,status='review'),60))
            recovery.record(state,28,['filled'])
        self.assertEqual(['observed','missed','missed','missed','observed'],
                         [x['outcome'] for x in state['recovery']['checks']])

    def test_stop_persists_and_drain_only_targets_v2(self):
        unit=Coordinator(self.store)
        unit.run('new-pair',self.orders())
        stop=emergency.change(self.store,'halt','network')
        fresh=Store(self.home)
        self.addCleanup(fresh.close)
        self.assertEqual(stop,emergency.status(fresh))
        self.assertEqual('paired',Coordinator(fresh).reconcile('new-pair')['status'])
        with self.assertRaises(TradeError):
            emergency.change(fresh,'resume','unsafe',stop['generation'])
        drain=emergency.change(fresh,'drain','exit',stop['generation'])
        self.assertEqual('v2_drained',Coordinator(fresh).drain(drain)['status'])
        self.assertFalse(self.mt5.positions())
        with self.assertRaises(TradeError):
            emergency.change(fresh,'resume','stale',stop['generation'])
        with self.assertRaisesRegex(TradeError,'Emergency stop'):
            self.mt5.execute(self.intent)
        with self.assertRaisesRegex(TradeError,'Emergency stop'):
            unit.run('another',self.orders('another'))
        self.assertFalse(emergency.change(fresh,'resume','checked',drain['generation'])['halted'])
        self.mt5.execute(self.intent)
        stop=emergency.change(fresh,'halt','again')
        unit.drain(emergency.change(fresh,'drain','v2',stop['generation']))
        self.assertEqual(1,len(self.mt5.positions()))

    def test_crash_after_dispatch_before_pair_receipts(self):
        unit=Coordinator(self.store)
        with patch.object(unit,'save',side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            unit.run('new-pair',self.orders())
        self.assertEqual('opening',unit.status('new-pair')['status'])
        self.assertEqual('paired',Coordinator(self.store).reconcile('new-pair')['status'])
        self.assertEqual(2,len(self.mt5.positions()))

    def test_crash_at_reservation_rolls_back(self):
        with self.assertRaises(KeyboardInterrupt):
            Coordinator(self.store).run('new-pair',self.orders(),on_reserve=Mock(side_effect=KeyboardInterrupt))
        self.assertFalse(self.mt5.positions())
        self.assertIsNone(self.store.state('pair:new-pair'))

    def test_partial_and_lost_response_both_directions(self):
        for i,fault in enumerate(('partial','lost-response')):
            for j in (0,1):
                key=f'p{i}{j}'
                faults=['none','none']
                faults[j]=fault
                unit=Coordinator(self.store)
                pair=unit.run(key,self.orders(key),faults=tuple(faults))
                self.assertEqual('paired' if i else 'completed',pair['status'])
                unit.reconcile(key,close=True)
                self.assertFalse(self.mt5.positions())


class ChainStopTests(unittest.TestCase):
    setUp = test_chain.ChainTests.setUp
    switch = test_chain.ChainTests.switch
    step = test_chain.ChainTests.step

    def test_personal_display_never_touched_on_drain(self):
        self.switch(False,True)
        self.step()
        store=self.bridge.store
        emergency.change(store,'halt','manual')
        stop=emergency.change(store,'drain','manual',1)
        self.assertEqual('v2_drained',self.chain.unit.drain(stop)['status'])
        self.assertFalse(any(i==1 for i,op in self.operations))
        self.assertEqual({0:15},self.closed)
        self.assertEqual(1,self.step()['count'])
        self.assertEqual('ENTRY_HALTED',self.step()['reason'])

    def test_settlement_interrupted_then_committed_once(self):
        pair=self.step()
        self.closed[0]=-125
        self.balances[0]-=125
        store=self.bridge.store
        with patch.object(store,'event',side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            self.step()
        self.assertEqual(pair['request_id'],self.chain.state()['pending'])
        self.assertEqual(1,self.step()['count'])
        self.step()
        self.assertEqual(1,self.chain.state()['count'])
        self.assertEqual(2,len(self.sent))


class TransportTests(unittest.TestCase):
    setUp = test_broker_executor.ExecutionTests.setUp
    tearDown = test_broker_executor.ExecutionTests.tearDown

    def simulate(self, fault):
        outer=self
        class FaultWorker(self.worker_factory):
            def call(self,request,timeout=25):
                op=request[2]
                if op=='open':
                    outer.sent+=1
                    if isinstance(fault,Exception):
                        raise fault
                    if fault=='reject':
                        return dict(state='rejected',code=10006,deal=0,order_id=0,volume=0)
                    return dict(state='partial' if fault=='partial' else 'unconfirmed',
                                deal=4,order_id=7,volume=0.05 if fault=='partial' else 0.1,
                                stop_price=100,target_price=200)
                if op=='recover_acknowledged':
                    if not outer.ready:
                        return dict(state='waiting')
                    return dict(state='open',ticket=9,position=10,evidence='exact_entry_deal',
                                deal=4,order_id=7,volume=request[3]['volume'],stop_price=100,
                                target_price=201 if fault=='mismatch' else 200)
                if op=='status':
                    return dict(state='open',ticket=9)
                return super().call(request,timeout)
        self.ready=False
        self.b.worker_factory=FaultWorker

    def test_definitive_rejection(self):
        self.simulate('reject')
        self.assertEqual('rejected',self.executor.entry(self.intent)['status'])
        self.assertEqual('rejected',self.executor.reconcile(self.intent.request_id)['status'])
        self.assertEqual(1,self.sent)

    def test_worker_disconnect_no_retry(self):
        for i,error in enumerate((TimeoutError(),ConnectionResetError(),BrokenPipeError(),EOFError())):
            with self.subTest(error=type(error).__name__):
                self.simulate(error)
                # Isolate accounts by ledger, not by erasing the prior reservation.
                from linux_mt5.bridge.client import Bridge
                from linux_mt5.bridge.executor import BrokerExecutor
                with self.subTest(directory=i):
                    bridge=Bridge(self.home/str(i),self.config,worker_factory=self.b.worker_factory)
                    self.addCleanup(bridge.close)
                    unit=BrokerExecutor(bridge)
                    self.assertEqual('review',unit.entry(self.intent)['status'])
                    self.assertEqual('review',unit.reconcile(self.intent.request_id)['status'])
                    self.assertTrue(unit.entry(self.intent)['replayed'])
                    with self.assertRaises(TradeError):
                        unit.entry(replace(self.intent,request_id='other'))
                    self.assertEqual(i+1,self.sent)

    def test_partial_exact_deal_closes_only_filled_volume(self):
        self.simulate('partial')
        self.assertEqual('review',self.executor.entry(self.intent)['status'])
        self.ready=True
        receipt=self.executor.reconcile(self.intent.request_id)['receipt']
        self.assertTrue(receipt['partial_fill'])
        self.executor.close('USER',9,'partial-exit')
        self.assertEqual(.05,next(data['volume'] for op,data in self.operations if op=='close'))
        self.assertEqual(1,self.sent)

    def test_delay_requires_positive_evidence(self):
        self.simulate('delay')
        self.executor.entry(self.intent)
        self.assertEqual('review',self.executor.reconcile(self.intent.request_id)['status'])
        self.ready=True
        self.assertEqual('filled',self.executor.reconcile(self.intent.request_id)['status'])
        self.assertTrue(self.executor.entry(self.intent)['replayed'])
        self.assertEqual(1,self.sent)

    def test_unrelated_protection_keeps_reservation(self):
        self.simulate('mismatch')
        self.executor.entry(self.intent)
        self.ready=True
        self.assertEqual('review',self.executor.reconcile(self.intent.request_id)['status'])
        with self.assertRaises(TradeError):
            self.executor.close('USER',9,'exit')

    def test_mismatched_lower_receipt_ignored(self):
        self.simulate('delay')
        self.executor.entry(self.intent)
        self.b.store.db.execute("UPDATE broker_requests SET payload='{}'")
        with self.assertRaises(TradeError):
            self.executor.reconcile(self.intent.request_id)
        self.assertEqual(1,self.sent)

    def test_stop_between_preflight_and_transport(self):
        original=self.b.request
        def stop(account,op,*args,**kw):
            if op=='open':
                emergency.change(self.b.store,'halt','race')
            return original(account,op,*args,**kw)
        with patch.object(self.b,'request',side_effect=stop),self.assertRaises(TradeError):
            self.executor.entry(self.intent)
        self.assertEqual(0,self.sent)
        self.assertEqual('rejected',self.executor.reconcile(self.intent.request_id)['status'])

    def test_lost_exit_resolved_by_position_history(self):
        class LostExit(self.worker_factory):
            def call(self,request,timeout=25):
                if request[2]=='close':
                    outer.operations.append(('close',request[3]))
                    raise TimeoutError()
                return super().call(request,timeout)
        outer=self
        self.b.worker_factory=LostExit
        self.executor.entry(self.intent)
        self.assertEqual('review',self.executor.close('USER',50,'exit')['status'])
        self.assertEqual('closed',self.executor.reconcile('exit')['status'])
        self.assertTrue(self.executor.close('USER',50,'exit')['replayed'])
        self.assertEqual(1,sum(op=='close' for op,data in self.operations))
