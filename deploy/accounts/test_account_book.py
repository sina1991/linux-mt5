"""Offline account catalogue contract and protected credential routing."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
import tempfile
from unittest.mock import patch, Mock
import account_book as book
from profiles import AdminError


class CatalogueTests(unittest.TestCase):
    def fixture(self):
        return dict(Name='Demo',Type='Forex Hedged USD',Server='Example-Demo',
                    Login='00123456',Password='',Role='Reserve')

    def test_runtime_commands_use_runtime_home(self):
        admin=SimpleNamespace(SAFE_ENV={'PATH':'/usr/bin'})
        with patch.object(book.os,'stat',return_value=SimpleNamespace(st_uid=1000)), \
             patch.object(book.subprocess,'run') as run:
            book.runtime(admin,'/usr/bin/systemctl','--user','show')
        self.assertEqual(run.call_args.kwargs['cwd'],book.HOME)
        self.assertIn('LINUX_MT5_BRIDGE_CONFIG='+str(book.HOME/'.config/linux-mt5/bridge.json'),run.call_args.args[0])
        self.assertIn('LINUX_MT5_HOME='+str(book.HOME/'.local/state/linux-mt5'),run.call_args.args[0])

    def test_initial_nano_form_with_unicode_and_colon_password(self):
        raw='Name     : "نام آزمایشی"\nServer   : "MetaQuotes-Demo"\nLogin    : "00123456"\nPassword : "abc: $! quote"\n'
        record,password=book.parse_initial(raw,'prop')
        self.assertEqual(record['Name'],'نام آزمایشی')
        self.assertEqual(record['Login'],'123456')
        self.assertEqual(record['Role'],'Prop')
        self.assertEqual(record['Password'],'[encrypted]')
        self.assertEqual(password,'abc: $! quote')
        self.assertNotIn(password,book.format_record(record))
        self.assertEqual(book.INITIAL_ROLES,('prop','personal'))
        self.assertEqual(book.INITIAL_TEMPLATE.splitlines(),
                         ['Name     : ""','Server   : ""','Login    : ""','Password : ""'])
        for invalid in (book.INITIAL_TEMPLATE, raw+'Login: 42\n',raw.replace('00123456','abc')):
            with self.assertRaises(AdminError):
                book.parse_initial(invalid,'prop')

    def test_prepare_nano_in_order_and_remove_plaintext(self):
        admin=Mock()
        admin.SAFE_ENV={'PATH':'/usr/bin'}
        passwords={'PROP':'prop:secret','PERSONAL':'personal:secret'}
        editor_calls=[]
        def atomic(path,data,*args):
            path.write_bytes(data)
        def editor(argv,**kwargs):
            path=Path(argv[-1])
            role=path.stem
            editor_calls.append(role)
            self.assertEqual(path.read_text(),book.INITIAL_TEMPLATE)
            login='111' if role=='PROP' else '222'
            path.write_text(f'Name: "{role}"\nServer: "Demo"\nLogin: "{login}"\nPassword: "{passwords[role]}"\n')
            return SimpleNamespace(returncode=0)
        admin.atomic.side_effect=atomic
        admin.encrypt.side_effect=[b'encrypted-prop',b'encrypted-personal']
        with tempfile.TemporaryDirectory() as root:
            folder=Path(root)
            with patch.object(book,'initial_directory',return_value=folder), \
                 patch.object(book,'private_read',side_effect=lambda path,binary=False: path.read_bytes()), \
                 patch.object(book.subprocess,'run',side_effect=editor), \
                 patch('builtins.open',unittest.mock.mock_open()):
                result=book.prepare_initial(folder,admin)
            self.assertEqual(result['prepared'],2)
            self.assertEqual(editor_calls,['PROP','PERSONAL'])
            self.assertEqual({name.name for name in folder.iterdir()},{'1.cred','2.cred','initial.json'})
            self.assertEqual(json.loads((folder/'initial.json').read_text())['1']['Role'],'Prop')
            self.assertNotIn(passwords['PROP'],(folder/'initial.json').read_text())
            self.assertNotIn(passwords['PERSONAL'],(folder/'initial.json').read_text())
            self.assertEqual(admin.encrypt.call_args_list[0].args,({'credential_id':'mt5-book-1'},passwords['PROP']))
            self.assertEqual(admin.encrypt.call_args_list[1].args,({'credential_id':'mt5-book-2'},passwords['PERSONAL']))

    def test_initial_install_selects_two_roles_without_later_prompt(self):
        accounts={'1':dict(self.fixture(),Role='Prop',Login='1'),
                  '2':dict(self.fixture(),Role='Personal',Login='2')}
        admin=Mock()
        with tempfile.TemporaryDirectory() as root, \
             patch.object(book,'BASE',Path(root)), \
             patch.object(book,'directory'), \
             patch.object(book,'import_initial') as importer, \
             patch.object(book,'records',return_value=accounts), \
             patch.object(book,'select',side_effect=[{'role':'prop'},{'role':'personal'}]) as select, \
             patch('builtins.input',side_effect=AssertionError('unexpected prompt')):
            result=book.run(SimpleNamespace(book_action='install-initial',directory='/run/fixture'),admin)
        importer.assert_called_once_with('/run/fixture',admin)
        self.assertEqual([call.args[1:] for call in select.call_args_list],[('1','prop'),('2','personal')])
        self.assertEqual(len(result['accounts']),2)

    def test_round_trip(self):
        data=book.parse(book.format_record(self.fixture()))
        self.assertEqual(data['Login'],'123456')
        self.assertEqual(data['Role'],'Reserve')
        self.assertIn('Password :',book.format_record(data))
        self.assertEqual(book.new_profile('1',data,'prop')['tick_offset_minutes'],120)
        self.assertTrue(book.new_profile('1',data,'personal')['dry_run'])

    def test_malformed_and_plaintext_rejected(self):
        raw=book.format_record(self.fixture())
        for text in (raw+'Login: 42\n',raw.replace('Role     : Reserve','Role     : Other'),
                     raw.replace('Password : \n','Password : secret\n'),
                     raw.replace('Login    : 00123456','Login    : no')):
            with self.assertRaises(AdminError):
                book.parse(text)

    def test_number_path_traversal_rejected(self):
        for number in ('../etc/passwd','0','-1','1/2'):
            with self.assertRaises(AdminError):
                book.path_for(number)

    def test_identity_change_requires_new_password(self):
        data=book.parse(book.format_record(self.fixture()))
        admin=Mock()
        admin.encrypt.return_value=b'role-cipher'
        with patch.object(book.Path,'exists',return_value=True), \
             patch.object(book,'private_read',side_effect=['{"login":"9","server":"Old-Demo"}',b'catalogue-cipher']), \
             patch.object(book,'capture_password') as capture, \
             patch.object(book.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=b'fixture-password')) as run:
            self.assertEqual(book.role_cipher('1',data,'prop',admin),b'role-cipher')
            capture.assert_called_once_with('1',data,admin)
            self.assertEqual(run.call_args.kwargs['input'],b'catalogue-cipher')
            self.assertNotIn('fixture-password',run.call_args.args[0])
            admin.encrypt.assert_called_once_with({'credential_id':'mt5-prop-password'},'fixture-password')

    def test_balance_not_accepted_without_live_identity(self):
        admin=Mock()
        admin.credential_operation.return_value={'ok':True,'observed':{'balance':123,'connected':False},'trading_authorized':False}
        with patch.object(book.time,'sleep'):
            with self.assertRaisesRegex(AdminError,'CONNECTION_UNVERIFIED'):
                book.verified_status(admin,'prop')
        self.assertEqual(admin.credential_operation.call_count,8)

    def test_delayed_first_login_recovers_without_lifecycle_retry(self):
        admin=Mock()
        success={'ok':True,'observed':{'connected':True,'verified':True,'trade_mode':0,
                                       'balance':6000},'trading_authorized':False}
        admin.credential_operation.side_effect=[AdminError('MT5_CONNECT')]*4+[success]
        with patch.object(book.time,'sleep') as sleep:
            self.assertEqual(book.verified_status(admin,'prop')['balance'],6000)
        self.assertEqual(admin.credential_operation.call_count,5)
        self.assertTrue(all(c.args==('prop','status') for c in admin.credential_operation.call_args_list))
        self.assertEqual([c.args[0] for c in sleep.call_args_list],[5,10,15,20])
        admin.systemctl.assert_not_called()

    def test_known_identity_or_authentication_failure_never_retried(self):
        for code in ('IDENTITY_MISMATCH','MASTER_ACCESS_REQUIRED','RC91_AUTHENTICATION_FAILED','BRIDGE_CONFIG'):
            admin=Mock()
            admin.credential_operation.side_effect=AdminError(code)
            with patch.object(book.time,'sleep') as sleep, self.assertRaisesRegex(AdminError,code):
                book.verified_status(admin,'prop')
            sleep.assert_not_called()
            self.assertEqual(admin.credential_operation.call_count,1)

    def test_retry_deadline_never_starts_an_extra_probe(self):
        admin=Mock()
        admin.credential_operation.side_effect=AdminError('MT5_CONNECT')
        with patch.object(book.time,'monotonic',side_effect=[0,179,180]), \
             patch.object(book.time,'sleep') as sleep, self.assertRaisesRegex(AdminError,'MT5_CONNECT'):
            book.verified_status(admin,'prop')
        self.assertEqual(admin.credential_operation.call_count,1)
        sleep.assert_called_once_with(1)

    def test_startup_policy_retries_only_lock_rejection(self):
        admin=Mock()
        with patch.object(book,'trade',side_effect=[AdminError('TERMINAL_BUSY'),{},AdminError('TERMINAL_BUSY'),{}]) as trade, \
             patch.object(book.time,'sleep') as sleep:
            book.configure_startup_policy(admin,'prop')
        self.assertEqual([call.args[1:] for call in trade.call_args_list],
                         [('mt5','terminal','autostart','PROP','on')]*2+
                         [('mt5','terminal','recovery','PROP','on')]*2)
        self.assertEqual([call.args[0] for call in sleep.call_args_list],[1,1])

    def test_startup_policy_stops_on_unknown_or_exhausted_lock(self):
        for error,attempts in [('TERMINAL_CONTROL_UNCONFIRMED',1),('TERMINAL_BUSY',8)]:
            with self.subTest(error=error), patch.object(book,'trade',side_effect=AdminError(error)) as trade, \
                 patch.object(book.time,'sleep') as sleep:
                with self.assertRaisesRegex(AdminError,error):
                    book.configure_startup_policy(Mock(),'personal')
                self.assertEqual(trade.call_count,attempts)
                self.assertTrue(all(call.args[3]=='autostart' for call in trade.call_args_list))
                self.assertEqual(sleep.call_count, attempts-1)

    def test_status_read_retries_terminal_busy(self):
        admin=Mock()
        observed={'connected':True,'verified':True,'trade_mode':2}
        admin.credential_operation.side_effect=[AdminError('TERMINAL_BUSY'),
             {'ok':True,'observed':observed,'trading_authorized':False}]
        with patch.object(book.time,'sleep') as sleep:
            self.assertEqual(book.verified_status(admin,'prop'),observed)
        sleep.assert_called_once()
        self.assertEqual(admin.credential_operation.call_count,2)

    def test_partial_import_never_overwrites_changed_cipher(self):
        accounts={'1':dict(self.fixture(),Role='Prop',Login='1',Password='[encrypted]'),
                  '2':dict(self.fixture(),Role='Personal',Login='2',Password='[encrypted]')}
        admin=Mock()
        with tempfile.TemporaryDirectory() as root:
            original=Path(root)/'original'
            existing=Path(root)/'catalogue-cipher'
            existing.touch()
            def read(path, binary=False):
                if path == original/'initial.json': return json.dumps(accounts)
                if path == original/'1.cred': return b'original'
                if path == existing: return b'changed'
                raise AssertionError(str(path))
            with patch.object(book,'BASE',Path(root)), patch.object(book,'records',return_value={}), \
                 patch.object(book,'initial_directory',return_value=original), \
                 patch.object(book,'cipher_path',return_value=existing), \
                 patch.object(book,'private_read',side_effect=read):
                with self.assertRaisesRegex(AdminError,'INITIAL_ACCOUNT_INPUT_CHANGED'):
                    book.import_initial(str(original),admin)
                admin.atomic.assert_not_called()

    def test_resume_rejects_changed_prepared_cipher(self):
        accounts={'1':dict(self.fixture(),Role='Prop',Login='1',Password='[encrypted]'),
                  '2':dict(self.fixture(),Role='Personal',Login='2',Password='[encrypted]')}
        admin=Mock()
        with tempfile.TemporaryDirectory() as root:
            original=Path(root)/'original'
            def read(path, binary=False):
                if path == original/'initial.json': return json.dumps(accounts)
                if path == book.binding_path('1'): return json.dumps(book.metadata(accounts['1']))
                if path == book.cipher_path('1'): return b'current-cipher'
                if path == original/'1.cred': return b'original-cipher'
                raise AssertionError(str(path))
            with patch.object(book,'BASE',Path(root)), patch.object(book,'directory'), \
                 patch.object(book,'records',return_value=accounts), \
                 patch.object(book,'initial_directory',return_value=original), \
                 patch.object(book,'private_read',side_effect=read), patch.object(book,'select') as select:
                with self.assertRaisesRegex(AdminError,'INITIAL_ACCOUNT_INPUT_CHANGED'):
                    book.run(SimpleNamespace(book_action='resume-initial',directory=str(original)),admin)
                select.assert_not_called()

    def test_verify_initial_is_read_only_and_requires_original_bindings(self):
        accounts={'1':dict(self.fixture(),Role='Prop',Login='1',Password='[encrypted]'),
                  '2':dict(self.fixture(),Role='Personal',Login='2',Password='[encrypted]')}
        admin=Mock()
        admin.profile.side_effect=lambda role: dict(book.metadata(accounts['1' if role=='prop' else '2']),
                                                  book_id='1' if role=='prop' else '2',dry_run=True,enabled=True)
        with tempfile.TemporaryDirectory() as root:
            original=Path(root)/'original'
            (Path(root)/'accounts').mkdir()
            for role in ('prop','personal'):
                (Path(root)/'accounts'/f'{role}.json').touch()
            def read(path, binary=False):
                if path == original/'initial.json': return json.dumps(accounts)
                for n in ('1','2'):
                    if path == book.binding_path(n): return json.dumps(book.metadata(accounts[n]))
                    if path in (book.cipher_path(n),original/(n+'.cred')): return ('cipher'+n).encode()
                raise AssertionError(str(path))
            with patch.object(book,'BASE',Path(root)), patch.object(book,'directory'), \
                 patch.object(book,'records',return_value=accounts), \
                 patch.object(book,'initial_directory',return_value=original), \
                 patch.object(book,'private_read',side_effect=read), patch.object(book,'select') as select:
                result=book.run(SimpleNamespace(book_action='verify-initial',directory=str(original)),admin)
                self.assertEqual(result,{'verified_initial_bindings':True,'trading_authorized':False})
                select.assert_not_called()
                admin.save.assert_not_called()
                admin.systemctl.assert_not_called()

    def test_resume_initial_uses_saved_records_without_input(self):
        accounts={'1':dict(self.fixture(),Role='Prop',Login='1',Password='[encrypted]'),
                  '2':dict(self.fixture(),Role='Personal',Login='2',Password='[encrypted]')}
        admin=Mock()
        stored=[json.dumps(book.metadata(accounts['1'])),b'cipher1',
                json.dumps(book.metadata(accounts['2'])),b'cipher2']
        with tempfile.TemporaryDirectory() as root, \
             patch.object(book,'BASE',Path(root)), patch.object(book,'directory'), \
             patch.object(book,'records',return_value=accounts), \
             patch.object(book,'private_read',side_effect=stored), \
             patch.object(book,'select',side_effect=[{'role':'prop'},{'role':'personal'}]) as select, \
             patch('builtins.input',side_effect=AssertionError('unexpected prompt')):
            result=book.run(SimpleNamespace(book_action='resume-initial'),admin)
        self.assertEqual([c.args[1:] for c in select.call_args_list],[('1','prop'),('2','personal')])
        self.assertEqual(len(result['accounts']),2)
