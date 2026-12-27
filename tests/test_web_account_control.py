import importlib.util
import os
import sys
from contextlib import nullcontext
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

if os.name != "posix":
    raise unittest.SkipTest("Linux-only systemd broker control worker")

spec=importlib.util.spec_from_file_location('web_account_control',Path(__file__).parents[1]/'deploy/accounts/web_account_control.py')
control=importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


def request(**changes):
    return dict(action='terminal-connect',role='personal',number='3',expected_bound='2',
                request_id='12345678-1234-4234-8234-123456789abc',confirm_quiesced=True)|changes


class Jobs(unittest.TestCase):
    def test_strict_request(self):
        control.validate(request())
        control.validate(request(action='terminal-release-job',number='2'))
        for invalid in [request(action='engine-launch'),request(number=';ls'),request(role='all'),
                        request(confirm_quiesced=False),request(action='terminal-release-job'),
                        request(force=True),request(request_id='invalid')]:
            with self.assertRaises(control.Blocked):
                control.validate(invalid)

    def test_atomic_submission_and_duplicate(self):
        with tempfile.TemporaryDirectory() as d, patch.object(control,'STATE',Path(d)), \
                patch.object(control,'root_path'), patch.object(control,'worker_state',return_value='inactive'), \
                patch.object(control,'boot',return_value='boot'), patch.object(control.subprocess,'run') as run:
            initial=control.handle(request())
            self.assertEqual(initial['job']['state'],'queued')
            second=control.handle(request())
            self.assertEqual(second['job']['request_id'],initial['job']['request_id'])
            run.assert_called_once()
            with self.assertRaises(control.Blocked):
                control.handle(request(number='4'))
            with self.assertRaises(control.Blocked):
                control.handle(request(request_id='12345678-1234-4234-8234-123456789abd'))
            self.assertFalse(control.handle({'action':'status'})['trading_authorized'])
            self.assertEqual(control.projection(dict(request=request(),state='running',updated=0,boot='old'))['job']['state'],'review_required')
            job=control.read_job()
            job['state']='verified'
            control.persist(job)
            new=request(request_id='12345678-1234-4234-8234-123456789abd')
            control.handle(new)
            old=control.handle(request())
            self.assertEqual(old['job']['state'],'verified')
            self.assertEqual(run.call_count,2)

    def test_preflight_engine_slots_exposure_ownership(self):
        admin,book,engine,catalogue=Mock(),Mock(),Mock(),Mock()
        engine.load.return_value={'active':{}}
        book.records.return_value={'2':{'Server':'Broker'},'3':{'Server':'Broker'}}
        book.active_roles.return_value={'2':'personal'}
        catalogue.referenced.return_value=False
        admin.credential_operation.return_value={'exposure':{'positions':0,'orders':0}}
        with patch.object(control,'get_state',return_value='inactive'):
            self.assertEqual(control.preflight(request(),admin,book,engine,catalogue),'2')
            admin.credential_operation.return_value={'exposure':{'positions':1,'orders':0}}
            with self.assertRaisesRegex(control.Blocked,'ACCOUNT_BUSY'):
                control.preflight(request(),admin,book,engine,catalogue)
            engine.load.return_value={'active':{'yellow':{}}}
            with self.assertRaisesRegex(control.Blocked,'EXECUTION_RECORD_PRESENT'):
                control.preflight(request(),admin,book,engine,catalogue)
            engine.load.return_value={'active':{}}
            with self.assertRaisesRegex(control.Blocked,'ACCOUNT_BINDING_CHANGED_REFRESH'):
                control.preflight(request(expected_bound='1'),admin,book,engine,catalogue)

    def test_release_uses_fixed_units_and_does_not_change_binding(self):
        admin,book=Mock(),Mock()
        admin.active.return_value=True
        with patch.object(control,'get_state',side_effect=['active']+['inactive']*8):
            control.release(request(action='terminal-release-job',number='2'),admin,book)
        self.assertEqual([x.args[1:] for x in book.user_unit.call_args_list],[
            ('stop','linux-mt5-watchdog@PERSONAL.timer'),('stop','linux-mt5-watchdog@PERSONAL.service'),
            ('stop','linux-mt5-terminal@PERSONAL.service')])
        admin.systemctl.assert_called_once_with('stop','personal')
        admin.save.assert_not_called()


    def test_worker_calls_existing_selector_once_and_holds_failed_mutation(self):
        admin,book,engine,catalogue=Mock(),Mock(),Mock(),Mock()
        admin.config_lock.return_value=nullcontext()
        def selector(_admin,number,role):
            self.assertEqual((number,role),('3','personal'))
            self.assertEqual(sys.stdin.readline(),'yes\n')
            return {'number':number,'role':role,'verified':True,'trading_authorized':False}
        book.select.side_effect=selector
        modules={'manager':admin,'account_book':book,'profile_engine':engine,'catalogue_v2':catalogue}
        with tempfile.TemporaryDirectory() as d,patch.object(control,'STATE',Path(d)),patch.object(control,'root_path'), \
                patch.object(control,'boot',return_value='boot'),patch.object(control,'preflight'), \
                patch.dict(sys.modules,modules),patch.object(control,'worker_state',return_value='inactive'):
            control.persist(dict(request=request(),state='queued',updated=0,boot='boot'))
            control.work()
            self.assertEqual(control.read_job()['state'],'verified')
            book.select.assert_called_once()
            next_job=request(request_id='12345678-1234-4234-8234-123456789abd')
            control.persist(dict(request=next_job,state='queued',updated=0,boot='boot'))
            book.select.side_effect=RuntimeError('CONNECTION_UNVERIFIED')
            control.work()
            self.assertEqual(control.read_job()['state'],'review_required')
            with self.assertRaises(control.Blocked):
                control.handle(request(request_id='12345678-1234-4234-8234-123456789abe'))
            self.assertEqual(book.select.call_count,2)
