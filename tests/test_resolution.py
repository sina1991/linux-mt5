"""Accounting review over real SQLite and scripted broker responses."""
import unittest
from unittest.mock import patch

import test_chain
from linux_mt5.contracts import TradeError
from linux_mt5.units import emergency, resolution
from linux_mt5.units.tracking import track


class ResolutionTests(unittest.TestCase):
    setUp = test_chain.ChainTests.setUp
    step = test_chain.ChainTests.step

    def prepare(self, reject=('2',)):
        outer = self
        self.exposure = 0
        self.delta = 0

        class Broker(self.bridge.worker_factory):
            def call(self,request,timeout=25):
                op = request[2]
                if op == 'open' and request[1]['login'] in reject:
                    return dict(state='rejected',code=10006,deal=0,order_id=0,volume=0)
                if op == 'exposure':
                    return dict(state=op,orders=outer.exposure,positions=0)
                result = super().call(request,timeout)
                if op == 'status' and result['state']=='closed':
                    result.update(closed_at=123456,net=result['net']+outer.delta)
                return result
        for lane in self.lanes:
            lane.factory = Broker
        self.bridge.worker_factory = Broker
        self.store = self.bridge.store
        self.key = self.step()['request_id']
        self.operations.clear()

    def halt(self):
        return emergency.change(self.store,'halt','review')['generation']

    def test_preview_archive_and_replay(self):
        self.prepare()
        result = resolution.review(self.chain,self.key)
        self.assertEqual({'P':15},result['realized'])
        self.assertEqual(self.key,self.chain.state()['pending'])
        with self.assertRaises(TradeError):
            resolution.review(self.chain,self.key,0)
        generation = self.halt()
        result = resolution.review(self.chain,self.key,generation)
        self.assertEqual('archived',result['status'])
        self.assertTrue(resolution.review(self.chain,self.key,generation)['replayed'])
        self.assertTrue(emergency.status(self.store)['halted'])
        self.assertEqual(0,self.chain.state()['count'])
        self.assertIsNone(self.chain.state()['pending'])
        report = track(self.store.home)['pairs'][0]
        self.assertEqual(result,report['resolution'])
        self.assertIsNone(report['settlement'])
        emergency.change(self.store,'resume','verified',generation)
        self.assertEqual('ended',self.step()['status'])
        self.assertFalse([x for _,x in self.operations if x in ('open','close')])

    def test_both_rejected_have_no_profit(self):
        self.prepare(('1','2'))
        self.assertEqual({},resolution.review(self.chain,self.key,self.halt())['realized'])

    def test_reject_stale_generation_and_mismatches(self):
        self.prepare(('1',))
        stale = self.halt()
        gen = self.halt()
        with self.assertRaises(TradeError):
            resolution.review(self.chain,self.key,stale)
        for field in ('delta','exposure'):
            with patch.object(self,field,1), self.assertRaises(TradeError):
                resolution.review(self.chain,self.key,gen)
        self.balances[0] += 1
        with self.assertRaises(TradeError):
            resolution.review(self.chain,self.key,gen)
        self.assertEqual(self.key,self.chain.state()['pending'])

    def test_atomic_failure_and_missing_receipt(self):
        self.prepare()
        gen = self.halt()
        with patch.object(self.store,'event',side_effect=RuntimeError),self.assertRaises(RuntimeError):
            resolution.review(self.chain,self.key,gen)
        self.assertEqual(self.key,self.chain.state()['pending'])
        self.store.db.execute('DELETE FROM broker_requests')
        with self.assertRaises(TradeError):
            resolution.review(self.chain,self.key,gen)

    def test_active_pair_only_reports(self):
        self.prepare(())
        self.assertEqual('blocked',resolution.review(self.chain,self.key,self.halt())['status'])
        self.assertFalse(self.operations)

    def test_missing_exit_proof(self):
        self.prepare()
        self.store.db.execute("DELETE FROM broker_requests WHERE id LIKE 'close:%'")
        with self.assertRaises(TradeError):
            resolution.review(self.chain,self.key,self.halt())
        self.assertEqual(self.key,self.chain.state()['pending'])

    def test_cli_preview(self):
        import json
        from linux_mt5.cli import broker_dispatch, parser
        self.prepare()
        path = self.store.home/'scenario.json'
        path.write_text(json.dumps(self.spec))
        args = parser().parse_args(['phase','resolve','--input',str(path),'--pair-id',self.key])
        self.assertEqual('verified',broker_dispatch(args,self.bridge)['status'])
        self.assertEqual(self.key,self.chain.state()['pending'])
