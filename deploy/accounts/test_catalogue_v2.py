"""Role-free management fixtures; no broker calls, root access or real credential."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import account_book as book
import catalogue_v2 as v2
import model_book
from profiles import AdminError


class CatalogueTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name)
        folder=base/'account-book'
        folder.mkdir()
        (folder/'secrets').mkdir()
        (base/'policy.json').write_text('{}')
        (base/'accounts').mkdir()
        self.admin=Mock()
        self.admin.atomic.side_effect=lambda p,d,*args:p.write_bytes(d)
        self.admin.encrypt.return_value=b'fixture-ciphertext'
        for target, name, value in ((book,'BASE',base),(book,'BOOK',folder),
                                    (model_book,'PATH',base/'models-v1.json'),
                                    (book,'directory',lambda:None),
                                    (book,'private_read',lambda p,binary=False:p.read_bytes() if binary else p.read_text())):
            patcher=patch.object(target,name,value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def call(self,action,**kw):
        return v2.run(dict(action=action,**kw),self.admin)

    def add(self,login='90001',server='example.invalid',password='private-password'):
        return self.call('add',Name='New',Type='Forex Hedged USD',Server=server,Login=login,
                         password=password,revision=v2.load()['revision'])['number']

    def slot(self,action,number=None,profile='blue',phase=1,side='prop',revision=None):
        data=dict(profile=profile,phase=phase,side=side,revision=v2.load()['revision'] if revision is None else revision)
        if number is not None:data['number']=number
        return self.call(action,**data)

    def expected(self,n):
        return {k:x[k] for x in self.call('list')['accounts'] if x['number']==n for k in ('Name','Type','Server','Login')}

    def test_profile_model_preference_is_bound_to_matching_slots(self):
        prop, personal = self.add(), self.add('90002')
        model = dict(id='1', name='Plan', type='twoside', state='configured', execution=False,
                     strategy='spike', symbol='XAUUSD', timeframe='M1', volume='0.1',
                     accounts=dict(prop=prop, personal=personal))
        model_book.PATH.write_text(json.dumps(dict(schema_version=1, next_id=2, models={'1':model})))
        self.slot('assign', personal, side='personal')
        self.slot('assign', prop)
        args = dict(revision=v2.load()['revision'], model_revision=0, phase=1, model_id='1')
        with self.assertRaisesRegex(AdminError, 'PHASE_ACCOUNTS_REQUIRED'):
            self.call('select-model', profile='yellow', **args)
        self.call('select-model', profile='blue', **args)
        planning = self.call('list')['model_planning']
        self.assertEqual(planning['choices'], {'blue:1':'1'})
        self.assertNotIn('accounts',planning['items'][0])
        strategy = dict(profile='blue', phase=1, revision=args['revision'], model_revision=1)
        with self.assertRaisesRegex(AdminError, 'MODEL_STRATEGY_MISMATCH'):
            self.call('select-strategy', strategy='immediate', **strategy)
        self.call('select-strategy', strategy='spike', **strategy)
        self.assertEqual(v2.model_choices()['strategies'], {'blue:1':'spike'})
        with self.assertRaisesRegex(AdminError, 'MODEL_SELECTION_CHANGED_REFRESH'):
            self.call('select-model', profile='blue', **args)
        self.slot('clear', side='personal')
        planning = self.call('list')['model_planning']
        self.assertEqual(planning['items'][0]['reasons']['blue:1'], 'PHASE_ACCOUNTS_REQUIRED')
        args.update(revision=v2.load()['revision'], model_revision=2, model_id=None)
        self.call('select-model', profile='blue', **args)
        self.assertEqual(v2.model_choices()['choices'], {})

    def test_external_ciphertext_identity_and_retirement(self):
        n=self.add()
        record=self.call('list')['accounts'][0]
        self.assertNotIn('Role',record)
        self.assertNotIn('Password',record)
        self.assertFalse(record['verified'])
        self.assertIsNone(record['balance'])
        self.assertEqual(book.cipher_path(n).read_bytes(),b'fixture-ciphertext')
        self.assertEqual(json.loads(book.binding_path(n).read_text()),{'login':'90001','server':'example.invalid'})
        self.assertNotIn('private-password',book.path_for(n).read_text())
        self.admin.encrypt.assert_called_once_with({'credential_id':'mt5-book-'+n},'private-password')
        with self.assertRaisesRegex(AdminError,'DUPLICATE'):
            self.add(server='EXAMPLE.INVALID')
        old=self.expected(n)
        self.call('edit',number=n,expected=old,Name='Renamed',Type=old['Type'])
        with self.assertRaisesRegex(AdminError,'CATALOGUE_CHANGED_REFRESH'):
            self.call('remove',number=n,expected=old)
        self.call('remove',number=n,expected=self.expected(n))
        self.assertEqual(self.call('list')['accounts'],[])
        self.assertTrue(book.cipher_path(n).exists())
        with self.assertRaisesRegex(AdminError,'DUPLICATE'):
            self.add()
        self.assertNotEqual(self.add(login='90002'),n)

    def test_internal_two_steps_persistence_and_no_broker_binding(self):
        created=self.call('create',currency='USD',opening_balance='450.01',revision=0)
        login=created['Login']
        self.assertEqual(len(self.call('list')['pending_internal']),1)
        n=self.add(login=login,server='mt5-linux',password='')
        self.assertEqual(n,'local:'+login)
        self.assertEqual(self.call('list')['pending_internal'],[])
        record=self.call('list')['accounts'][0]
        self.assertEqual(record['balance'],'450.01')
        self.assertEqual(record['balance_source'],'local_opening_balance')
        self.assertFalse(record['verified'])
        self.assertEqual(book.records(),{}) # stable book untouched
        self.admin.encrypt.assert_not_called()
        self.call('edit',number=n,expected=self.expected(n),Name='Local',Type='Forex Hedged USD')
        self.call('remove',number=n,expected=self.expected(n))
        with self.assertRaises(AdminError):
            self.add(login=login,server='mt5-linux',password='')
        with self.assertRaises(AdminError):
            self.add(login='12345',server='mt5-linux',password='')
        for amount in ('NaN','-1','1e3','1.001','1000000001'):
            with self.assertRaises(AdminError):
                self.call('create',currency='USD',opening_balance=amount,revision=v2.load()['revision'])

    def test_slots_revision_and_legacy_protection(self):
        n=self.add()
        other=self.add(login='90002')
        self.slot('assign',n)
        self.slot('lock')
        with self.assertRaisesRegex(AdminError,'SLOT_LOCKED'):
            self.slot('assign',other)
        with self.assertRaisesRegex(AdminError,'SLOT_LOCKED'):
            self.slot('clear')
        with self.assertRaisesRegex(AdminError,'ACCOUNT_ALREADY_ASSIGNED'):
            self.slot('assign',n,profile='yellow',phase=3,side='personal')
        with self.assertRaisesRegex(AdminError,'CATALOGUE_CHANGED_REFRESH'):
            self.slot('unlock',revision=0)
        with self.assertRaisesRegex(AdminError,'ACCOUNT_REFERENCED_OR_PROTECTED'):
            self.call('remove',number=n,expected=self.expected(n))
        with self.assertRaisesRegex(AdminError,'ACCOUNT_REFERENCED_BY_SLOT'):
            book.change_unselected(self.admin,n,book.records()[n],book.records(),{},'remove')
        self.assertTrue(v2.load()['slots']['blue:1:prop']['locked'])
        self.slot('unlock')
        self.slot('clear')
        self.slot('assign',n,profile='yellow',phase=3,side='personal')
        self.assertNotIn('blue:1:prop',v2.load()['slots'])
        self.admin.credential_operation.assert_not_called()
        self.admin.systemctl.assert_not_called()

    def test_migration_existing_profile_identity_preserved(self):
        n=self.add()
        # Existing stable role is separate from slot. Migration is projection only.
        value=book.records()[n]
        self.admin.profile.return_value=dict(book.metadata(value),book_id=n)
        (book.BASE/'accounts'/'prop.json').write_text('{}')
        before=book.path_for(n).read_bytes()
        record=self.call('list')['accounts'][0]
        self.assertEqual(record['host_binding'],'prop')
        self.assertEqual(v2.load()['slots'],{})
        self.assertEqual(book.path_for(n).read_bytes(),before)
        with self.assertRaisesRegex(AdminError,'ACCOUNT_REFERENCED_OR_PROTECTED'):
            self.call('remove',number=n,expected=self.expected(n))
        self.admin.credential_operation.assert_not_called()

    def test_interrupted_registration_never_reuses_id(self):
        book.cipher_path('1').write_bytes(b'orphan')
        self.assertEqual(self.add(),'2')

    def test_invalid_operation_and_corrupt_state_fail_closed(self):
        with self.assertRaisesRegex(AdminError,'UNKNOWN_CATALOGUE_ACTION'):
            self.call('order')
        with self.assertRaisesRegex(AdminError,'INVALID_CATALOGUE_REQUEST'):
            self.call('list',password='never')
        v2.state_path().write_text('{"schema_version":1,"revision":0,"internal":{},"slots":{"bad":{}}}')
        with self.assertRaisesRegex(AdminError,'CATALOGUE_REVIEW_REQUIRED'):
            self.call('list')
