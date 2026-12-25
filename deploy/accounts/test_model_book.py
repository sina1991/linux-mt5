"""Model configuration and account-reference guards without credentials."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

import account_book as book
import model_book as models
from profiles import AdminError


class ModelTests(unittest.TestCase):
    def test_reference_disambiguation(self):
        items={'1':dict(Name='Demo',Login='2'),'2':dict(Name='Demo',Login='5')}
        with self.assertRaisesRegex(AdminError,'AMBIGUOUS'):
            book.reference(items,{},'2')
        with self.assertRaisesRegex(AdminError,'AMBIGUOUS'):
            book.reference(items,{},'Demo')
        self.assertEqual(book.reference(items,{},'id:2'),'2')
        self.assertEqual(book.reference(items,{},'login:2'),'1')

    def test_configuration_only_and_stable_ids(self):
        with tempfile.TemporaryDirectory() as home:
            path=Path(home)/'models.json'
            admin=Mock()
            admin.atomic.side_effect=lambda p,d,*_:p.write_bytes(d)
            args=SimpleNamespace(model_action='create',name='example',type='twoside',
                                 account=None,prop='id:1',personal='id:2',strategy='spike',
                                 symbol='XAUUSD',timeframe='M1',volume='0.01')
            items={'1':dict(Name='Prop',Login='123'),'2':dict(Name='Personal',Login='456')}
            with patch.object(models,'PATH',path),patch.object(models,'records',return_value=items), \
                 patch.object(models,'active_roles',return_value={}):
                with patch.object(book,'private_read',side_effect=lambda p:p.read_text()):
                    result=models.run(args,admin)['model']
                    self.assertFalse(result['execution'])
                    self.assertTrue(models.referenced('1'))
                    with self.assertRaisesRegex(AdminError,'MODEL_EXECUTION_UNSUPPORTED'):
                        models.run(SimpleNamespace(model_action='start',reference='id:1'),admin)
                    with patch('builtins.input',return_value='yes'):
                        models.run(SimpleNamespace(model_action='remove',reference='id:1'),admin)
                    self.assertFalse(models.referenced('1'))
                    self.assertEqual(models.run(args,admin)['model']['id'],'2')

    def test_active_account_guard(self):
        with self.assertRaisesRegex(AdminError,'ACTIVE_ACCOUNT_PROTECTED'):
            book.change_unselected(Mock(),'1',{}, {}, {'1':'prop'},'remove')

    def test_selected_identity_can_only_change_display_name(self):
        value=dict(Name='Previous',Type='Forex Hedged USD',Server='Demo',Login='123',
                   Password='[encrypted]',Role='Prop')
        admin=Mock()
        items={'1':value}
        with patch.object(models,'referenced',return_value=True),patch.object(book,'read_json',return_value={}), \
             patch.object(book,'form',return_value=dict(value,Name='Updated')):
            result=book.change_unselected(admin,'1',value,items,{'1':'prop'},'edit')
            self.assertFalse(result['identity_changed'])
            self.assertEqual(result['active_role'],'prop')
            admin.atomic.assert_called_once()
        for update,code in [(dict(value,Role='Reserve'),'PROTECTED_ACCOUNT_NAME_ONLY'),
                            (dict(value,Login='456'),'ACCOUNT_IDENTITY_IMMUTABLE_ADD_NEW')]:
            admin.reset_mock()
            with patch.object(models,'referenced',return_value=True),patch.object(book,'read_json',return_value={}), \
                 patch.object(book,'form',return_value=update):
                with self.assertRaisesRegex(AdminError,code):
                    book.change_unselected(admin,'1',value,items,{'1':'prop'},'edit')
            admin.atomic.assert_not_called()
