import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import test_bridge as fixtures
from linux_mt5.bridge.accounts import BrokerAccounts
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.executor import BrokerExecutor
from linux_mt5.bridge.settings import initialize
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError


class AccountTests(unittest.TestCase):
    def setUp(self):
        fixtures.BridgeTests.setUp(self)
        fixtures.FakeWorker.result = {'state': 'exposure', 'positions': 0, 'orders': 0}
        self.b = Bridge(self.home, self.config, worker_factory=fixtures.FakeWorker)
        self.accounts = BrokerAccounts(self.b)

    def tearDown(self):
        self.b.close()
        fixtures.BridgeTests.tearDown(self)

    def assert_code(self, code, function):
        with self.assertRaises(TradeError) as error:
            function()
        self.assertEqual(code, error.exception.code)

    def add(self, alias='SECOND', login='456', terminal=None):
        return self.accounts.add(alias,login,'OtherBroker','SECOND_PASSWORD',terminal)

    def test_registration_persists_without_storing_password(self):
        self.add()
        self.assertIsNone(self.accounts.get('SECOND')['terminal'])
        self.assertFalse(self.accounts.status('SECOND')['verified'])
        self.b.close()
        self.b = Bridge(self.home,self.config,worker_factory=fixtures.FakeWorker)
        self.accounts = BrokerAccounts(self.b)
        self.assertEqual('456',self.accounts.get('SECOND')['login'])
        self.assertNotIn('test-only-secret',self.config.read_text())
        self.assertEqual(0o600,self.config.stat().st_mode & 0o777)
        self.assertEqual([],fixtures.FakeWorker.calls)

    def test_terminal_registry_and_assignment_survive_reload(self):
        result=self.accounts.register_terminal('T02','C:\\Second\\terminal64.exe')
        self.assertFalse(result['installation_performed'])
        self.add(terminal='T02')
        self.assertEqual('C:\\Second\\terminal64.exe',self.accounts.get('SECOND')['terminal'])
        self.assertEqual(['SECOND'],next(t for t in self.accounts.terminals() if t['terminal_id']=='T02')['accounts'])
        self.assert_code('TERMINAL_ASSIGNED',lambda:self.accounts.assign('USER','T02'))
        self.assert_code('TERMINAL_ASSIGNED',lambda:self.accounts.remove_terminal('T02'))
        with patch.dict('os.environ',{'SECOND_PASSWORD':'test-only'}):
            self.accounts.unassign('SECOND')
        self.assertFalse(self.accounts.remove_terminal('T02')['files_deleted'])

    def test_existing_unregistered_terminal_appears_in_inventory(self):
        self.assertEqual('C:\\User\\terminal64.exe',self.accounts.terminals()[0]['path'])

    def test_duplicate_identity_and_normalized_terminal_are_rejected_atomically(self):
        before=self.config.read_bytes()
        self.assert_code('ACCOUNT_EXISTS',lambda:self.accounts.add('COPY','000123','AnyBroker','COPY_PASSWORD'))
        self.assertEqual(before,self.config.read_bytes())
        self.assert_code('TERMINAL_ASSIGNED',lambda:self.add(terminal='c:\\User\\..\\User\\terminal64.exe'))
        self.assertEqual(before,self.config.read_bytes())
        self.accounts.register_terminal('FIRST','C:\\User\\terminal64.exe')
        self.assert_code('TERMINAL_EXISTS',lambda:self.accounts.register_terminal('DUP','c:\\user\\terminal64.exe'))

    def test_open_positions_and_pending_orders_prevent_assignment_or_removal(self):
        for positions,orders in ((1,0),(0,1)):
            fixtures.FakeWorker.result={'state':'exposure','positions':positions,'orders':orders}
            original=self.config.read_bytes()
            self.assert_code('ACCOUNT_BUSY',lambda:self.accounts.unassign('USER'))
            self.assert_code('ACCOUNT_BUSY',lambda:self.accounts.remove('USER'))
            self.assert_code('ACCOUNT_BUSY',lambda:self.accounts.assign('USER','C:\\New\\terminal64.exe'))
            self.assertEqual(original,self.config.read_bytes())

    def test_unavailable_exposure_prevents_changes(self):
        fixtures.FakeWorker.result={'failure':'TERMINAL_OFFLINE'}
        self.assert_code('EXPOSURE_UNVERIFIED',lambda:self.accounts.remove('USER'))
        self.assertIn('USER',json.loads(self.config.read_text())['accounts'])

    def test_unresolved_domain_or_transport_request_blocks_reassignment(self):
        BrokerExecutor(self.b)
        self.b.store.db.execute('INSERT INTO broker_jobs VALUES(?,?,?,?,?,?)',('pending','USER','{}','{}','unknown','{}'))
        self.assert_code('ACCOUNT_UNRESOLVED',lambda:self.accounts.unassign('USER'))
        self.b.store.db.execute('DELETE FROM broker_jobs')
        self.b.store.db.execute('INSERT INTO broker_requests VALUES(?,?,?)',('pending',json.dumps({'account_id':'USER'}),json.dumps({'status':'unknown'})))
        self.assert_code('ACCOUNT_UNRESOLVED',lambda:self.accounts.unassign('USER'))
        self.assertEqual([],fixtures.FakeWorker.calls)

    def test_edit_credentials_reference_does_not_change_identity_or_send_request(self):
        self.accounts.edit('USER',password_env='NEW_PASSWORD')
        self.assertEqual('NEW_PASSWORD',self.accounts.get('USER')['password_env'])
        self.assertEqual('123',self.accounts.get('USER')['login'])
        self.assertEqual([],fixtures.FakeWorker.calls)

    def test_identity_edit_requires_idle_and_is_persistent(self):
        self.accounts.edit('USER',login='789',server='NewBroker')
        result=json.loads(self.config.read_text())['accounts']['USER']
        self.assertEqual(('789','NewBroker'),(result['login'],result['server']))
        self.assertEqual('exposure',fixtures.FakeWorker.calls[0][2])

    def test_status_uses_verified_identity_and_observed_balance(self):
        fixtures.FakeWorker.result={'login':'123','server':'AnyBroker','connected':True,'balance':1234,'equity':1200,'currency':'EUR','trade_mode':2}
        status=self.accounts.status('USER')
        self.assertTrue(status['verified'])
        self.assertEqual(1200,status['equity'])
        self.assertEqual(2,status['trade_mode'])
        fixtures.FakeWorker.result=dict(fixtures.FakeWorker.result,login='999')
        self.assert_code('CONNECTION_UNVERIFIED',lambda:self.accounts.status('USER'))

    def test_an_active_bridge_prevents_config_mutation(self):
        second=Bridge(self.home,self.config,worker_factory=fixtures.FakeWorker)
        try:
            self.assert_code('CONFIG_BUSY',lambda:self.add())
            self.assertNotIn('SECOND',json.loads(self.config.read_text())['accounts'])
        finally:
            second.close()

    def test_atomic_write_failure_keeps_original_config(self):
        before=self.config.read_bytes()
        with patch('linux_mt5.bridge.settings.os.replace',side_effect=OSError('injected')):
            with self.assertRaises(OSError):
                self.add()
        self.assertEqual(before,self.config.read_bytes())
        self.assertEqual([],list(self.home.glob('bridge.json.*[0-9]')))
        self.assertNotIn('SECOND',self.b.config['accounts'])

    def test_unassigned_accounts_do_not_require_credentials_for_removal(self):
        self.add()
        self.accounts.remove('SECOND')
        self.assert_code('ACCOUNT_NOT_FOUND',lambda:self.accounts.get('SECOND'))
        self.assertEqual([],fixtures.FakeWorker.calls)

    def test_unassigned_account_cannot_execute_bridge_request(self):
        self.add()
        self.assert_code('TERMINAL_NOT_ASSIGNED',lambda:self.b.request('SECOND','probe'))

    def test_config_initialization_is_exclusive_and_complete(self):
        path=self.home/'new-config.json'
        self.assertEqual('initialized',initialize(path,['wine','python.exe'],'2')['status'])
        self.assertEqual({},json.loads(path.read_text())['accounts'])
        self.assert_code('CONFIG_EXISTS',lambda:initialize(path,['wine','python.exe']))

    def test_cli_setup_account_and_assignment_in_separate_invocations(self):
        path=self.home/'cli-config.json'
        prefix=['--backend','mt5','--home',str(self.home),'--bridge-config',str(path)]
        def cli(args):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code=main(prefix+args)
            result=json.loads(out.getvalue())
            self.assertEqual(0,code,result)
            return result['data']
        cli(['account','init','--command-json','["wine","python.exe"]','--risk-percent','2'])
        cli(['mt5','terminal','register','T01','--path','C:\\CLI\\terminal64.exe'])
        cli(['-account','-add','PROP','-login','888','-server','AnyBroker','-password-env','PROP_PASSWORD'])
        cli(['-mt5','-terminal','-assign','T01','-account','PROP'])
        self.assertEqual('C:\\CLI\\terminal64.exe',cli(['account','show','PROP'])['terminal'])
        self.assertEqual('PROP',cli(['account','list'])[0]['account_id'])

    def test_bridge_cannot_open_during_exclusive_metadata_edit(self):
        with self.b.settings.edit():
            self.assert_code('CONFIG_BUSY',lambda:Bridge(self.home,self.config,worker_factory=fixtures.FakeWorker))

    def test_failed_initial_write_does_not_publish_partial_file(self):
        path=self.home/'new-failure.json'
        with patch('linux_mt5.bridge.settings.os.fsync',side_effect=OSError('injected')):
            with self.assertRaises(OSError):
                initialize(path,['wine','python.exe'])
        self.assertFalse(path.exists())

    def test_repeated_assignment_is_idempotent_without_network_check(self):
        self.accounts.assign('USER','C:\\User\\terminal64.exe')
        self.assertEqual([],fixtures.FakeWorker.calls)
