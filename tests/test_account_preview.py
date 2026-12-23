import contextlib
import io
import json
import unittest
from unittest.mock import patch
from dataclasses import replace
import test_broker_executor as fixtures
from linux_mt5.bridge.accounts import BrokerAccounts
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.preview import Preview
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError
from linux_mt5.units.coordinator import Coordinator
from linux_mt5.units.strategy_engine import StrategyRunner
from test_strategy_engine import request


class PreviewTests(unittest.TestCase):
    setUp = fixtures.ExecutionTests.setUp
    tearDown = fixtures.ExecutionTests.tearDown

    def test_account_policy_persists_blocks_both_mutations(self):
        accounts = BrokerAccounts(self.b)
        self.assertFalse(accounts.dry_run('USER','show')['dry_run'])
        accounts.dry_run('USER','on')
        self.assertTrue(json.loads(self.config.read_text())['accounts']['USER']['dry_run'])
        self.assertFalse(self.executor.entry(self.intent)['submitted'])
        for action in ('open','close'):
            with self.assertRaises(TradeError) as err:
                self.b.request('USER',action,{},request_id='fake')
            self.assertEqual(err.exception.code,'ACCOUNT_DRY_RUN')
        with self.assertRaises(TradeError):
            self.executor.close('USER',50,'close-test')
        runner = StrategyRunner(self.b.store,bridge=self.b)
        self.assertFalse(runner.run(request(account='USER'))['submitted'])
        for table in ('broker_jobs','broker_requests','strategy_runs'):
            self.assertEqual(0,self.b.store.db.execute('SELECT count(*) FROM '+table).fetchone()[0])
        self.assertEqual(self.sent,0)
        accounts.dry_run('USER','off')
        self.assertEqual('filled',self.executor.entry(self.intent)['status'])
        with self.assertRaises(TradeError):
            accounts.dry_run('USER','on')

    def test_one_protected_account_previews_both_without_reserving(self):
        with self.b.settings.edit() as data:
            data['accounts']['OTHER'] = dict(data['accounts']['USER'],login='456',
                terminal=r'C:\Other\terminal64.exe',dry_run=True)
        self.b.config = self.b.settings.data
        orders = [replace(self.intent,request_id='preview:prop'),
                  replace(self.intent,request_id='preview:personal',account_id='OTHER',side='sell')]
        result = Coordinator(self.b.store,self.b).run('preview',orders)
        self.assertEqual(['OTHER'],result['protected_accounts'])
        self.assertEqual(2,len(result['checks']))
        self.assertEqual(0,self.sent)
        self.assertIsNone(self.b.store.state('pair:preview'))
        self.assertFalse(self.b.config['accounts']['USER'].get('dry_run',False))

    def test_saved_snapshot_and_ticket_comparison(self):
        class Worker(self.worker_factory):
            def call(self,request,timeout=25):
                if request[2]=='positions':
                    return dict(state='positions',positions=[dict(ticket=123,type=0,symbol='GBPJPY',
                                volume=.1,price=182.02,sl=180,tp=186,profit=1.5)])
                result = super().call(request,timeout)
                if request[2]=='check':
                    result.update(entry_price=182,sl=180,tp=185)
                return result
        self.b.worker_factory = Worker
        preview = Preview(self.b,self.executor)
        preview.check(self.intent)
        self.assertIsNone(self.b.store.state('preview:broker-001'))
        preview.check(self.intent,save=True)
        with self.assertRaises(TradeError):
            preview.check(self.intent,save=True)
        result = preview.compare('USER','broker-001',123)
        self.assertEqual(result['actual_minus_plan']['price'],'0.02')
        self.assertEqual(result['actual_minus_plan']['tp'],'1')
        self.assertEqual(result['position']['profit'],1.5)
        with self.assertRaises(TradeError):
            preview.compare('USER','broker-001',111)
        self.b.config['accounts']['USER']['server']='changed'
        with self.assertRaises(TradeError):
            preview.compare('USER','broker-001',123)
        self.assertEqual(0,self.sent)
        self.assertFalse(result['managed'])

    def test_cli_reopen(self):
        self.b.close()
        args = ['--backend','mt5','--home',str(self.home),'--bridge-config',str(self.config)]
        with patch('linux_mt5.bridge.client.Bridge',side_effect=lambda *a:Bridge(*a,worker_factory=self.worker_factory)):
            for command in [['account','dry-run','USER','on'],['account','dry-run','USER'],
                            ['mt5','entry','--account','USER','--symbol','GBPJPY','--side','buy',
                             '--volume','.1','--sl','50','--tp','100','--unit','cash','--request-id','cli-plan']]:
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(0,main(args+command))
                self.assertTrue(json.loads(out.getvalue())['data']['dry_run'])
        self.assertEqual(0,self.sent)
