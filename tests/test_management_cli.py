"""Offline v2.1 management interface and privilege/fail-closed contracts."""
import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from linux_mt5.management_cli import main, normalize
from linux_mt5.management import accounts, system, strategies
from linux_mt5.management.errors import ManagementError


class InterfaceTests(unittest.TestCase):
    def invoke(self,*args):
        with redirect_stdout(io.StringIO()) as out,redirect_stderr(io.StringIO()):
            code=main(list(args)+['--json'])
        return code,json.loads(out.getvalue())

    def test_terminal_release_uses_guarded_stop(self):
        with patch.object(system, 'terminal_lifecycle', return_value={'trading_authorized': False}) as lifecycle:
            self.assertEqual(self.invoke('terminal','release','--role','personal')[0],2)
            lifecycle.assert_not_called()
            self.assertEqual(self.invoke('terminal','release','--role','personal','--confirm-quiesced')[0],0)
            lifecycle.assert_called_once_with('stop','personal')

    def test_profile_commands_share_catalogue_revision_and_no_execution(self):
        plan={'revision':3,'profiles':{'blue':{'active_phase':1}}}
        with patch.object(accounts,'catalogue_request',side_effect=[{'revision':7,'profile_plan':plan},{'revision':4}]) as adapter:
            code,value=self.invoke('profile','activate','blue','2','--confirm')
            self.assertEqual(code,0)
            self.assertEqual(adapter.call_args_list[1].args[0],
                             {'action':'phase-activate','profile':'blue','phase':2,'revision':7,'profile_revision':3})
        with patch.object(accounts,'catalogue_request') as adapter:
            self.assertEqual(self.invoke('profile','activate','blue','2')[0],2)
            self.assertEqual(self.invoke('profile','activate','red','2','--confirm')[0],2)
            self.assertEqual(self.invoke('profile','verified-pass','blue')[0],2)
            adapter.assert_not_called()

    def test_profile_controls_pin_run_and_revision(self):
        for action in ('start','resume','pause'):
            run=dict(run_id='id',web_launch_revision='rev',session_revision='rev',
                     reason='OWNER_WEB_ARMED' if action=='start' else 'OWNER_RESUME_REQUIRED')
            value=dict(revision=3,profile_plan={},execution=dict(runs={'blue':run}))
            args=['profile',action,'blue','--run-id','id','--confirm','--revision']
            with patch.object(accounts,'catalogue_request',side_effect=[value,{'ok':True}]) as adapter:
                self.assertEqual(self.invoke(*args,'rev')[0],0)
                request=adapter.call_args_list[-1].args[0]
                self.assertEqual(request['action'],'engine-pause' if action=='pause' else 'engine-launch')
                self.assertEqual(request['session_revision' if action=='pause' else 'launch_revision'],'rev')
            with patch.object(accounts,'catalogue_request',return_value=value) as adapter:
                self.assertNotEqual(self.invoke(*args,'stale')[0],0)
                adapter.assert_called_once()

    def test_profile_readiness_uses_authenticated_observation_not_authorization(self):
        record=dict(number='1',kind='broker',host_binding='prop',Login='123',Server='Example')
        binding=dict(number='1',kind='broker',host_role='prop')
        value=dict(accounts=[record],profile_plan={},execution={'readiness':{'blue':{
            'bindings':{'prop':binding},'blockers':['BROKER_EXECUTION_NOT_AUTHORIZED'],
            'configuration_ready':False}}})
        observed=dict(balance=1,currency='USD',observed_unix=123,source='cached_snapshot',
                      terminal_ownership_verified=True)
        with patch.object(accounts,'catalogue_request',return_value=value),patch.object(accounts,'observe',return_value=observed) as observe:
            code,result=self.invoke('profile','readiness')
            self.assertEqual(code,0)
            observe.assert_called_once_with('prop','snapshot',expected=record)
            route=result['data']['readiness']['blue']
            self.assertTrue(route['bindings']['prop']['observer_verified'])
            self.assertTrue(route['bindings']['prop']['terminal_ownership_verified'])
            self.assertFalse(route['broker_execution_authorized'])
        from linux_mt5.management.errors import ManagementError
        with patch.object(accounts,'observe',side_effect=ManagementError('IDENTITY_MISMATCH')):
            route=accounts.catalogue_observed(value)['execution']['readiness']['blue']
            self.assertFalse(route['bindings']['prop']['observer_verified'])
            self.assertIn('BROKER_OBSERVER_UNVERIFIED',route['blockers'])
            self.assertFalse(route['broker_execution_authorized'])

    def test_broker_preflight_fresh_identity_empty_exposure(self):
        import time
        record=dict(number='1',kind='broker',host_binding='prop',Login='123',Server='Example')
        binding=dict(number='1',kind='broker',host_role='prop',credential_present=True,identity_bound=True,
                     host_credential_bound=True,host_terminal='terminal')
        value=dict(accounts=[record],profile_plan={},execution={'readiness':{'blue':{
            'route':'mixed','bindings':{'prop':binding,'personal':dict(number='local:123',kind='internal')}}}})
        identity=dict(login='123',server='Example',terminal='terminal',connected=True,verified=True,
                      dry_run=True,trade_mode=0,currency='USD')
        response=dict(ok=True,stale=False,source='persistent_worker_live',terminal_ownership_verified=True,
                      trading_authorized=False,observed_unix=time.time(),identity=identity,observed=identity,
                      exposure=dict(positions=0,orders=0))
        with patch.object(accounts,'catalogue_request',return_value=value),patch.object(accounts,'rpc',return_value=response) as rpc:
            code,result=self.invoke('profile','preflight','blue')
            self.assertEqual(code,0)
            self.assertTrue(result['data']['external_exposure_empty'])
            self.assertFalse(result['data']['broker_execution_authorized'])
            rpc.assert_called_once_with('prop','exposure')
        for bad in (dict(response,terminal_ownership_verified=False),dict(response,observed_unix=0),
                    dict(response,exposure=dict(positions=1,orders=0)),
                    dict(response,identity=dict(identity,terminal='wrong'))):
            data=accounts.broker_binding_preflight(value,'blue',transport=lambda *_:bad)
            self.assertFalse(data['external_exposure_empty'])
            self.assertFalse(data['trading_authorized'])
        binding['host_credential_bound']=False
        with patch.object(accounts,'rpc') as rpc:
            data=accounts.broker_binding_preflight(value,'blue')
            self.assertFalse(data['external_exposure_empty'])
            rpc.assert_not_called()

    def test_strategy_catalogue_labels(self):
        code,value=self.invoke('strategy','list')
        self.assertEqual(code,0)
        self.assertEqual(value['schema_version'],'2.1')
        items={m['id']:m for m in value['data']['strategies']}
        self.assertEqual(items['spike']['capability'],'signal-only')
        self.assertEqual(items['range-breakout']['capability'],'unimplemented')
        self.assertTrue(all(not m['execution'] for m in items.values()))

    def test_invalid_args_and_no_order(self):
        for args in (('model','1','start','--mode','live'),('order','send'),
                     ('status','--interval','0'),('status','--live','--interval','nan'),
                     ('start','--ro','prop'),('account','add','--password','SECRET')):
            code,value=self.invoke(*args)
            self.assertEqual(code,2)
            self.assertFalse(value['ok'])
            self.assertNotIn('SECRET',str(value))

    def test_ref_first_and_role(self):
        self.assertEqual(normalize(['account','id:1','status','--json']),
                         (['account','status','id:1'],True))
        self.assertEqual(normalize(['model','name:status','status']),
                         (['model','status','name:status'],False))

    def test_account_data_requires_authenticated_fresh_status(self):
        now=time.time()
        observed=dict(connected=True,verified=True,trade_mode=0,dry_run=True,
                      currency='USD',login='123',server='Demo',balance=1,equity=2)
        response=dict(ok=True,observed=observed,observed_unix=now,stale=False,
                      trading_authorized=False,source='test')
        result=accounts.observe('prop',transport=lambda *_:response)
        self.assertEqual(result['balance'],1)
        for override in ({'stale':True},{'trading_authorized':True},{'observed_unix':now-40},
                         {'observed':dict(observed,connected=False)}):
            with self.assertRaises(ManagementError):
                accounts.observe('prop',transport=lambda *_:dict(response,**override))
        with self.assertRaises(ManagementError):
            accounts.observe('prop',expected={'Login':'999','Server':'Demo'},transport=lambda *_:response)

    def test_unknown_not_connected_or_synthetic_balance(self):
        with patch.object(system,'observe',side_effect=ManagementError('OBSERVER_UNAVAILABLE')), \
             patch.object(system,'service_state',return_value={'state':'unknown'}), \
             patch.object(system,'time_status',side_effect=ManagementError('CLOCK_EVIDENCE_UNAVAILABLE')):
            code,value=self.invoke('status')
        self.assertEqual(code,0)
        self.assertEqual(value['data']['accounts']['prop']['state'],'unknown')
        self.assertNotIn('balance',value['data']['accounts']['prop'])

    def test_lifecycle_routes_only_observer(self):
        with patch.object(system,'admin',return_value={'ok':True}) as admin:
            code,_=self.invoke('restart','--role','personal')
        self.assertEqual(code,0)
        self.assertEqual([x.args for x in admin.call_args_list],
                         [('monitor','personal','off'),('monitor','personal','on')])

    def test_no_read_mutation(self):
        with tempfile.TemporaryDirectory() as home,patch.object(system,'STATE',Path(home)):
            self.assertEqual(system.reports()['reports'],[])
            self.assertEqual(list(Path(home).iterdir()),[])

    def test_account_admin_fixed_argv(self):
        with patch.object(accounts.os,'geteuid',return_value=1000), \
             patch.object(accounts.subprocess,'run') as run:
            run.return_value.returncode=0
            run.return_value.stdout='{"accounts":[]}'
            self.assertEqual(accounts.admin('book','list-v2'),{'accounts':[]})
        self.assertEqual(run.call_args.args[0],
                         ['/usr/bin/sudo','-n','/usr/local/sbin/mt5-account','--machine','book','list-v2'])


if __name__=='__main__':unittest.main()
