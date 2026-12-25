"""Management-only regression for bus discovery, evidence, and offline previews."""
import json
import io
from contextlib import redirect_stdout
import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from linux_mt5.management import system, models
from linux_mt5.management.errors import ManagementError
from linux_mt5.management_cli import main
from test_market_simulation import scenario, approve, pair
from test_legacy_signals import specification, NOW


class RC2Tests(unittest.TestCase):
    def test_bus_only_current_uid(self):
        uid=1234
        directory=SimpleNamespace(st_mode=stat.S_IFDIR|0o700,st_uid=uid)
        bus=SimpleNamespace(st_mode=stat.S_IFSOCK|0o600,st_uid=uid)
        with patch.object(system.os,'geteuid',return_value=uid),patch.object(Path,'lstat',side_effect=[directory,bus]):
            env=system.user_bus_environment()
            self.assertEqual(env['DBUS_SESSION_BUS_ADDRESS'],'unix:path=/run/user/1234/bus')
        with patch.object(system.os,'geteuid',return_value=uid),patch.dict(os.environ,{},clear=True),patch.object(Path,'lstat',side_effect=[directory,SimpleNamespace(st_mode=bus.st_mode,st_uid=0)]):
            self.assertNotIn('DBUS_SESSION_BUS_ADDRESS',system.user_bus_environment())

    def test_ownership_requires_fresh_positive_observer_and_unit(self):
        stamp=time.time()
        good={'terminal_ownership_verified':True,'observed_unix':stamp,'stale':False}
        with patch.object(system,'service_state',return_value={'state':'active'}) as service:
            self.assertTrue(system.terminal_status({'prop':good,'personal':good})['ownership_verified'])
            self.assertFalse(system.terminal_status({'prop':good,'personal':dict(good,observed_unix=stamp-6)})['ownership_verified'])
            self.assertFalse(system.terminal_status({'prop':good,'personal':{}})['ownership_verified'])
            service.return_value={'state':'unknown'}
            self.assertFalse(system.terminal_status({'prop':good,'personal':good})['ownership_verified'])

    def test_terminal_mutation_blocked_if_observer_active(self):
        with patch.object(system,'runtime_user',return_value=True),patch.object(system,'service_state',return_value={'state':'active'}),patch.object(system,'systemctl') as ctl:
            with self.assertRaisesRegex(ManagementError,'QUIESCE_SERVICES_FIRST'):
                system.terminal_lifecycle('stop','prop')
            ctl.assert_not_called()

    def test_terminal_start_uses_only_wrapper(self):
        states=[{'state':'inactive'}]*7+[{'state':'active'}]*2
        with patch.object(system,'runtime_user',return_value=True),patch.object(system,'service_state',side_effect=states),patch.object(system,'systemctl',return_value=SimpleNamespace(returncode=0)) as ctl:
            self.assertFalse(system.terminal_lifecycle('start','prop')['trading_authorized'])
            ctl.assert_called_once_with(True,'start','linux-mt5-terminal@PROP.service',timeout=540)

    def test_preview_uses_real_signal_and_matches_model(self):
        model=dict(id='1',state='configured',execution=False,type='single',strategy='immediate',symbol='XAUUSD',timeframe='M1',volume='0.10')
        spec=specification()
        spec['order']['account_id']='SIM_ACCOUNT'
        with patch.object(models,'read_request',return_value=spec):
            result=models.preview(model,'dry-run','unused',NOW)
            self.assertFalse(result['execution'])
            self.assertEqual(result['state'],'finished')
            with self.assertRaisesRegex(ManagementError,'MODEL_INPUT_MISMATCH'):
                models.preview(dict(model,volume='0.20'),'dry-run','unused',NOW)

    def test_simulation_matches_existing_engine_and_reports_detached(self):
        event=approve()
        event['accounts']={'prop':'SIM_PROP','personal':'SIM_PERSONAL'}
        value=scenario([event,pair()])
        model=dict(id='2',state='configured',execution=False,type='twoside',strategy='spike',symbol='EURUSD',timeframe='M1',volume='0.80')
        with patch.object(models,'read_request',return_value=value):
            result=models.preview(model,'simulation','unused')
        self.assertEqual(result['result']['cursor'],2)
        self.assertFalse(result['execution'])
        self.assertEqual(result['signal_source'],'explicit_scenario_not_model_strategy')
        with tempfile.TemporaryDirectory() as home,patch.object(system,'STATE',Path(home)):
            path=Path(home)/'scenario.json';path.write_text(json.dumps(value))
            system.simulation('create','test',str(path))
            system.simulation('pause','test')
            self.assertTrue(system.simulation('step','test')['paused'])
            system.simulation('resume','test')
            self.assertEqual(system.simulation('run','test')['cursor'],2)
            self.assertEqual(system.reports()['reports'][0]['id'],'test')

    def test_persisted_model_start_step_pause_resume_stop_and_reports(self):
        event=approve()
        event['accounts']={'prop':'SIM_PROP','personal':'SIM_PERSONAL'}
        value=scenario([event,pair()])
        model=dict(id='2',state='configured',execution=False,type='twoside',strategy='spike',symbol='EURUSD',timeframe='M1',volume='0.80')
        with tempfile.TemporaryDirectory() as home:
            source=Path(home)/'scenario.json';source.write_text(json.dumps(value))
            ready=models.replay(home,model,'start','one',str(source))
            self.assertEqual(ready['result']['status'],'ready')
            self.assertEqual(models.replay(home,model,'step','one')['result']['cursor'],1)
            self.assertTrue(models.replay(home,model,'pause','one')['result']['paused'])
            with self.assertRaisesRegex(ManagementError,'MODEL_REPLAY_NOT_FINISHED'):
                models.ensure_removable(home,model)
            self.assertFalse(models.replay(home,model,'resume','one')['result']['paused'])
            stopped=models.replay(home,model,'stop','one')['result']
            self.assertEqual(stopped['status'],'stopped')
            self.assertEqual(stopped['cursor'],1)
            self.assertEqual(stopped['stop_reason'],'OPERATOR_STOP')
            self.assertEqual(models.replay(home,model,'run','one')['result'],stopped)
            self.assertEqual(models.replay(home,model,'start','one',str(source))['result'],stopped)
            self.assertFalse(models.replay(home,model,'report','one')['execution'])
            models.ensure_removable(home,model)
            self.assertFalse((Path(home)/'broker').exists())

    def test_clock_sync_claim_is_not_attestation(self):
        clock={'clock_health':'unknown','blocking_reason':'CLOCK_EVIDENCE_MISSING'}
        result=SimpleNamespace(returncode=0,stdout='NTPSynchronized=yes\nNTP=yes\n')
        with patch.object(system,'time_status',return_value=clock),patch.object(system.subprocess,'run',return_value=result) as run:
            value=system.time_diagnose()
        run.assert_called_once_with(['/usr/bin/timedatectl','show','--no-pager','--property=NTPSynchronized','--property=NTP'],capture_output=True,text=True,timeout=5)
        self.assertEqual(value['clock'],clock)
        self.assertEqual(value['host_sync_claim']['NTPSynchronized'],'yes')
        self.assertIsNone(value['host_sync_error'])
        self.assertFalse(value['independent_attestation_created'])

    def test_clock_unsynchronized_host_report_is_not_attestation(self):
        clock={'clock_health':'unknown','blocking_reason':'CLOCK_EVIDENCE_MISSING'}
        with patch.object(system,'time_status',return_value=clock),patch.object(system.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='NTP=yes\nNTPSynchronized=no\n')):
            value=system.time_diagnose()
        self.assertEqual(value['host_sync_claim'],{'NTPSynchronized':'no','NTP':'yes'})
        self.assertEqual(value['clock'],clock)
        self.assertIsNone(value['host_sync_error'])
        self.assertFalse(value['trading_authorized'])

    def test_clock_query_failure_and_incomplete_output(self):
        clock={'clock_health':'unknown','blocking_reason':'CLOCK_EVIDENCE_MISSING'}
        for result,expected,host in (
            (SimpleNamespace(returncode=0,stdout=''),'HOST_SYNC_QUERY_INCOMPLETE',{'NTPSynchronized':None,'NTP':None}),
            (SimpleNamespace(returncode=0,stdout='NTP=yes\nNTPSynchronized=no\nNTPSynchronized=yes\n'),'HOST_SYNC_QUERY_INCOMPLETE',{'NTPSynchronized':None,'NTP':'yes'}),
            (SimpleNamespace(returncode=1,stdout='NTP=yes\nNTPSynchronized=yes\n'),'HOST_SYNC_QUERY_FAILED',{'NTPSynchronized':None,'NTP':None}),
        ):
            with self.subTest(expected=expected),patch.object(system,'time_status',return_value=clock),patch.object(system.subprocess,'run',return_value=result):
                value=system.time_diagnose()
                self.assertEqual(value['host_sync_claim'],host)
                self.assertEqual(value['host_sync_error'],expected)
                self.assertFalse(value['independent_attestation_created'])

    def test_clock_query_timeout_and_unavailable(self):
        for exc,error in ((system.subprocess.TimeoutExpired('timedatectl',5),'HOST_SYNC_QUERY_TIMEOUT'),(OSError(),'HOST_SYNC_QUERY_UNAVAILABLE')):
            with self.subTest(error=error),patch.object(system,'time_status',return_value={}),patch.object(system.subprocess,'run',side_effect=exc):
                value=system.time_diagnose()
                self.assertEqual(value['host_sync_error'],error)
                self.assertEqual(value['host_sync_claim'],{'NTPSynchronized':None,'NTP':None})
                self.assertFalse(value['trading_authorized'])

    def test_named_model_cli_uses_existing_simulator_and_never_admin_dispatch(self):
        model=dict(id='2',state='configured',execution=False,type='twoside',strategy='spike',symbol='EURUSD',timeframe='M1',volume='0.80')
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as home,patch.object(system,'STATE',Path(home)), \
             patch('linux_mt5.management.accounts.admin',return_value=model) as admin:
            for args in (['start','--mode','simulation','--input',str(root/'examples/twoside-replay.json'),'--run','sample'],
                         ['step','--run','sample'],['stop','--run','sample'],['report','--run','sample']):
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(main(['model','example',*args,'--json']),0)
                data=json.loads(out.getvalue())['data']
                self.assertFalse(data['execution'])
            self.assertTrue(all(call.args==('model','config','example') for call in admin.call_args_list))

    def test_terminal_requires_explicit_ack(self):
        with patch.object(system,'terminal_lifecycle') as lifecycle,redirect_stdout(io.StringIO()):
            self.assertEqual(main(['terminal','stop','--role','prop','--json']),2)
            lifecycle.assert_not_called()

    def test_compact_text_does_not_repeat_private_login(self):
        data={'accounts':{role:{'verified':True,'balance':100,'equity':100,'currency':'USD','login':'private_login'}
                          for role in system.ROLES},
              'terminals':{'roles':{role:{'state':'active','ownership_verified':True} for role in system.ROLES}},
              'watchdog':{'roles':{role:{'state':'active'} for role in system.ROLES}},
              'observers':{role:{'state':'active'} for role in system.ROLES},
              'clock':{'clock_health':'unknown','blocking_reason':'CLOCK_EVIDENCE_MISSING'}}
        with patch.object(system,'status',return_value=data),redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(['status']),0)
        self.assertIn('PROP: Balance 100',out.getvalue())
        self.assertNotIn('private_login',out.getvalue())
