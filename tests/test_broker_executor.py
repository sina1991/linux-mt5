from dataclasses import replace
import json
from pathlib import Path
import time
import unittest
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.executor import BrokerExecutor
from linux_mt5.contracts import OrderIntent, TradeError
from linux_mt5.units.risk import BrokerRisk
import test_bridge as bridge_fixtures
FakeWorker = bridge_fixtures.FakeWorker


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        bridge_fixtures.BridgeTests.setUp(self)
        config = json.loads(self.config.read_text())
        config['risk_percent'] = 2
        self.config.write_text(json.dumps(config))
        self.operations = []
        self.sent = 0
        self.fail_open = False
        self.loss = 50
        self.equity = 10000
        self.intent = OrderIntent('broker-001', 'USER', 'GBPJPY', 'buy', '.1', '50', '100', 'cash', time.time()+90)
        outer = self
        class TradingWorker(FakeWorker):
            def call(self, request, timeout=25):
                _, _, operation, payload = request
                outer.operations.append((operation, payload))
                if operation == 'probe':
                    return {'balance': 10000, 'equity': outer.equity, 'currency': 'JPY'}
                if operation == 'check':
                    return {'state': 'ready', 'estimated_loss': outer.loss}
                if operation == 'open':
                    outer.sent += 1
                    if outer.fail_open:
                        raise TimeoutError()
                    return {'state': 'filled', 'ticket': 50, 'position': 55, 'order_id': 44,
                            'stop_price': 180, 'target_price': 185}
                if operation in ('close', 'status'):
                    return {'state': 'closed'}
                if operation == 'positions':
                    return {'state': 'positions', 'positions': []}
                raise AssertionError(operation)
        self.worker_factory = TradingWorker
        self.b = Bridge(self.home, self.config, worker_factory=TradingWorker)
        self.executor = BrokerExecutor(self.b)

    def tearDown(self):
        self.b.close()
        bridge_fixtures.BridgeTests.tearDown(self)

    def test_broker_entry_uses_actual_account_funds_and_arbitrary_symbol(self):
        result = self.executor.entry(self.intent)
        self.assertEqual('filled', result['status'])
        payload = next(p for op, p in self.operations if op == 'open')
        self.assertEqual('GBPJPY', payload['symbol'])
        self.assertEqual(200, payload['sl'])
        self.assertEqual('cash', payload['bracket']['unit'])
        self.assertEqual(1, self.sent)

    def test_replay_does_not_send_or_probe_again_even_after_expiry(self):
        self.executor.entry(self.intent)
        count = len(self.operations)
        result = self.executor.entry(replace(self.intent, expires_at=time.time()-1))
        self.assertTrue(result['replayed'])
        self.assertEqual(count, len(self.operations))

    def test_price_and_distance_are_preserved_for_worker(self):
        for unit in ('price','distance'):
            intent = replace(self.intent, request_id=unit, unit=unit)
            self.executor.entry(intent, dry_run=True)
            self.assertEqual(unit, self.operations[-1][1]['bracket']['unit'])
        self.assertEqual(0, self.sent)
        self.assertEqual(0,self.b.store.db.execute('SELECT count(*) FROM broker_jobs').fetchone()[0])

    def test_risk_rejection_prevents_send(self):
        self.equity = 1000
        with self.assertRaises(TradeError) as error:
            self.executor.entry(self.intent)
        self.assertEqual('RISK_LIMIT', error.exception.code)
        self.assertEqual(0,self.sent)

    def test_failed_send_cannot_retry_with_same_or_different_id(self):
        self.fail_open = True
        self.assertEqual('review', self.executor.entry(self.intent)['status'])
        self.assertTrue(self.executor.entry(self.intent)['replayed'])
        with self.assertRaises(TradeError) as error:
            self.executor.entry(replace(self.intent, request_id='new-id'))
        self.assertEqual('ACCOUNT_UNRESOLVED',error.exception.code)
        self.assertEqual(1,self.sent)
        self.assertFalse(self.executor.reconcile('broker-001')['resend'])

    def test_close_only_managed_ticket_and_idempotent(self):
        self.executor.entry(self.intent)
        with self.assertRaises(TradeError):
            self.executor.close('USER','999','bad-close')
        result=self.executor.close('USER','50','close-001')
        self.assertEqual('closed',result['status'])
        self.assertTrue(self.executor.close('USER','50','close-001')['replayed'])
        close_payload = next(p for op,p in self.operations if op == 'close')
        self.assertEqual(55, close_payload['position'])
        self.assertEqual(44, close_payload['order_id'])

    def test_direct_executor_rejects_missing_policy(self):
        del self.b.config['risk_percent']
        with self.assertRaises(TradeError):
            self.executor.entry(self.intent)
        self.assertEqual([],self.operations)

    def test_policy_is_in_account_currency_and_requires_positive_equity(self):
        self.assertEqual(10,BrokerRisk().budget({'balance':2000,'equity':1000},1))
        with self.assertRaises(TradeError):
            BrokerRisk().budget({'balance':2000,'equity':0},2)

    def test_worker_brackets_use_broker_profit_calculation(self):
        from types import SimpleNamespace
        from linux_mt5.bridge import worker
        calls=[]
        def calc(kind,symbol,volume,entry,exit):
            calls.append((symbol,volume,entry,exit))
            return (exit-entry)*volume*100000*(1 if kind==0 else -1)
        mt=SimpleNamespace(ORDER_TYPE_BUY=0,ORDER_TYPE_SELL=1,order_calc_profit=calc)
        meta=SimpleNamespace(trade_tick_size=.00001,digits=5)
        for unit,stop,take in [('cash',50,100),('price',1.095,1.11),('distance',.005,.01)]:
            p={'symbol':'USDCHF','volume':.1,'bracket':{'side':'BUY','unit':unit,'stop':stop,'take':take}}
            sl,tp,loss,profit=worker.resolve_bracket(mt,p,1.1,0,meta)
            self.assertAlmostEqual(50,loss,places=5)
            self.assertGreaterEqual(profit,99.999999)
            self.assertLessEqual(profit,100.100001)
            self.assertAlmostEqual(1.095,sl,places=5)
        self.assertTrue(calls)
        self.assertTrue(all(call[0]=='USDCHF' for call in calls))

    def test_reservation_exists_before_external_open(self):
        original=self.b.worker_factory
        outer=self
        class InspectWorker(original):
            def call(self,request,timeout=25):
                if request[2]=='open':
                    row=outer.b.store.db.execute('SELECT state,execution FROM broker_jobs WHERE id=?',(outer.intent.request_id,)).fetchone()
                    outer.assertEqual('unknown',row['state'])
                    outer.assertEqual('GBPJPY',json.loads(row['execution'])['symbol'])
                return super().call(request,timeout)
        self.b.worker_factory=InspectWorker
        self.executor.entry(self.intent)

    def test_cli_executes_entry_and_close_through_native_backend(self):
        import contextlib,io
        from unittest.mock import patch
        from linux_mt5.cli import main
        def factory(*args):
            return Bridge(*args,worker_factory=self.worker_factory)
        args=['--home',str(self.home),'--backend','mt5','--bridge-config',str(self.config)]
        with patch('linux_mt5.bridge.client.Bridge',side_effect=factory):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                code=main(args+['mt5','entry','--account','USER','--side','buy','--symbol','GBPJPY',
                    '--volume','.1','--sl','50','--tp','100','--unit','cash','--request-id','cli-order'])
            self.assertEqual(0,code,output.getvalue())
            self.assertEqual('filled',json.loads(output.getvalue())['data']['status'])
            with contextlib.redirect_stdout(io.StringIO()) as output:
                code=main(args+['mt5','close','50','--account','USER','--request-id','cli-close'])
            self.assertEqual(0,code,output.getvalue())
            self.assertEqual('closed',json.loads(output.getvalue())['data']['status'])

    def test_reconcile_recovers_committed_transport_receipt_after_domain_crash(self):
        from unittest.mock import patch
        with patch.object(self.executor,'save',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.executor.entry(self.intent)
        self.assertEqual(1,self.sent)
        result=self.executor.reconcile(self.intent.request_id)
        self.assertEqual('filled',result['status'])
        self.assertTrue(self.executor.entry(self.intent)['replayed'])
        self.assertEqual(1,self.sent)

    def test_reassigned_identity_cannot_close_previous_accounts_position(self):
        self.executor.entry(self.intent)
        self.b.config['accounts']['USER']['server']='AnotherBroker'
        with self.assertRaises(TradeError) as error:
            self.executor.close('USER','50','close-remapped')
        self.assertEqual('IDENTITY_CHANGED',error.exception.code)
        with self.assertRaises(TradeError):
            self.executor.reconcile(self.intent.request_id)
