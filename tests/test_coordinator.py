from dataclasses import replace
import test_platform as fixtures
import unittest
from linux_mt5.units.coordinator import Coordinator
from linux_mt5.units.pair import Pair
from linux_mt5.contracts import TradeError


class CoordinatorTests(unittest.TestCase):
    setUp = fixtures.PlatformTest.setUp
    tearDown = fixtures.PlatformTest.tearDown
    # Reuse the fixture, without changing the existing version 1 contract.
    def orders(self, key='new-pair'):
        return [replace(self.intent, request_id=key+':prop'),
                replace(self.intent, request_id=key+':personal', account_id='PERSONAL',
                        side='sell', sl='10', tp='20', volume='.02')]

    def test_v2_independent_and_replay(self):
        unit = Coordinator(self.store)
        orders = self.orders()
        result = unit.run('new-pair', orders)
        self.assertEqual('paired', result['status'])
        self.assertEqual('0.02', self.mt5.positions('PERSONAL')[0]['volume'])
        self.assertTrue(unit.run('new-pair', orders)['replayed'])
        self.assertEqual('completed', unit.reconcile('new-pair', close=True)['status'])
        self.assertEqual([], self.mt5.positions())

    def test_v2_compensates_either_rejection(self):
        for i, faults in enumerate((('reject','none'),('none','reject'))):
            key = 'reject'+str(i)
            unit = Coordinator(self.store)
            result = unit.run(key, self.orders(key), faults=faults)
            self.assertEqual('completed', result['status'])
            self.assertEqual([], self.mt5.positions())

    def test_v2_unknown_reserved_then_compensated(self):
        unit = Coordinator(self.store)
        result = unit.run('new-pair',self.orders(),faults=('none','timeout'))
        self.assertEqual('review',result['status'])
        result['started_at'] -= 31
        unit.save(result)
        self.assertEqual('review',unit.reconcile('new-pair')['status'])
        self.assertEqual([],self.mt5.positions())
        with self.assertRaises(TradeError):
            self.accounts.unassign('PERSONAL')

    def test_v2_follower_close(self):
        unit = Coordinator(self.store)
        unit.run('new-pair',self.orders())
        self.mt5.close_position('PROP','SIM:new-pair:prop','external-close')
        self.assertEqual('completed',unit.reconcile('new-pair')['status'])
        self.assertEqual([],self.mt5.positions())

    def test_v2_dry_run_no_reservation(self):
        unit = Coordinator(self.store)
        self.assertEqual('validated',unit.run('new-pair',self.orders(),dry_run=True)['status'])
        self.assertIsNone(self.store.state('pair:new-pair'))
        self.assertEqual([],self.mt5.positions())

    def test_v1_dry_run_does_not_change_opening(self):
        unit = Pair(self.store)
        state = unit.run(self.intent,'PERSONAL')
        state['status']='opening'
        self.store.set_state('pair:'+self.intent.request_id,state)
        self.assertEqual('opening',unit.run(self.intent,'PERSONAL',dry_run=True)['status'])
        self.assertEqual('opening',unit.status(self.intent.request_id)['status'])

class BrokerCoordinatorTests(unittest.TestCase):
    def test_parallel_fake_broker_and_follower_exit(self):
        import json
        import os
        import tempfile
        import threading
        import time
        from pathlib import Path
        from unittest.mock import patch
        from linux_mt5.bridge.client import Bridge
        from linux_mt5.contracts import OrderIntent
        barrier = threading.Barrier(2, timeout=3)
        closed = set()
        opened = []
        class Worker:
            def __init__(self, command): pass
            def close(self): pass
            def call(self, request, timeout=25):
                terminal, identity, op, payload = request
                if op == 'probe':
                    return {'balance': 10000, 'equity': 10000}
                if op == 'check':
                    return {'state':'ready','estimated_loss':50}
                if op == 'open':
                    barrier.wait()
                    opened.append(terminal)
                    return {'state':'filled','ticket':50,'position':55,'order_id':44,
                            'stop_price':180,'target_price':185}
                if op == 'positions':
                    return {'state':'positions','positions':[]}
                if op == 'status':
                    return {'state':'closed','net':1} if terminal in closed else {'state':'open','ticket':50}
                if op == 'close':
                    closed.add(terminal)
                    return {'state':'closed'}
                raise AssertionError(op)
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {'TEST_PAIR_PASSWORD':'fake'}), patch('linux_mt5.bridge.time_manager.TimeManager.entry_guard',return_value={'fixture':'parallel fake broker'}):
            config = Path(home)/'config.json'
            terminals = [r'C:\prop\terminal64.exe',r'C:\personal\terminal64.exe']
            config.write_text(json.dumps({'command':['fake'],'risk_percent':2,'accounts':{
                role:{'login':str(i+1),'server':'fake','password_env':'TEST_PAIR_PASSWORD','terminal':term}
                for i,(role,term) in enumerate(zip(('PROP','PERSONAL'),terminals))}}))
            bridge = Bridge(home, config, worker_factory=Worker)
            try:
                unit = Coordinator(bridge.store, bridge)
                orders = [OrderIntent('broker-pair:'+role,alias,'XAUUSD',side,'.1','50','100','cash',time.time()+90)
                          for role,alias,side in [('prop','PROP','buy'),('personal','PERSONAL','sell')]]
                self.assertEqual('paired',unit.run('broker-pair',orders)['status'])
                self.assertEqual(2,len(opened))
                closed.add(terminals[0])
                self.assertEqual('completed',unit.reconcile('broker-pair')['status'])
                self.assertEqual(set(terminals),closed)
                self.assertEqual(2,len(opened))
            finally:
                bridge.close()
