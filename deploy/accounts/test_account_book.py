"""Offline account catalogue contract and protected credential routing."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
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
        self.assertEqual(admin.credential_operation.call_count,3)
