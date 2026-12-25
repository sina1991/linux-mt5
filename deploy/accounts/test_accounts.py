import json,os,secrets,stat,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import profiles,manager,credential_run

def fixture(role='prop',login='1'):
 return {'schema_version':1,'role':role,'alias':role.upper(),'login':login,'server':'MetaQuotes-Demo','enabled':True,'dry_run':True,'authentication':'MASTER','terminal_id':role.upper(),'terminal':'C:\\LinuxMT5\\'+role.upper()+'\\terminal64.exe','password_env':'MT5_'+role.upper()+'_PASSWORD','credential_id':'mt5-'+role+'-password','credential_binding':{'login':login,'server':'MetaQuotes-Demo'}}

class Contracts(unittest.TestCase):
 def test_validated_profile_and_projection(self):
  p=fixture();profiles.validate(p,'prop');a=profiles.bridge_entry(p)
  self.assertTrue(a['dry_run']);self.assertEqual(a['terminal'],p['terminal']);self.assertEqual(profiles.match_bridge(p,{'accounts':{'PROP':a}}),a)
 def test_disabled_profile_removes_terminal_assignment(self):
  p=fixture();p['enabled']=False;self.assertIsNone(profiles.bridge_entry(p)['terminal'])
 def test_profile_rejects_unprotected_or_investor(self):
  for field,value in [('dry_run',False),('authentication','INVESTOR'),('terminal',r'C:\wrong\terminal64.exe')]:
   p=fixture();p[field]=value
   with self.assertRaises(profiles.AdminError):profiles.validate(p,'prop')
 def test_bridge_drift_fails_closed(self):
  p=fixture();a=profiles.bridge_entry(p);a['dry_run']=False
  with self.assertRaises(profiles.AdminError):profiles.match_bridge(p,{'accounts':{'PROP':a}})
 def test_explicit_demo_authorization_required(self):
  p=fixture()
  with patch.object(profiles,'read_json',return_value={'order_execution_authorized':False,'authorized_demo_identities':{'prop':profiles.identity(p)}}):profiles.permitted(p)
  with patch.object(profiles,'read_json',return_value={'order_execution_authorized':False,'authorized_demo_identities':{}}):
   with self.assertRaises(profiles.AdminError):profiles.permitted(p)
 def test_identity_change_invalidates_credential_binding(self):
  p=fixture();p['login']='2'
  with patch.object(credential_run,'permitted'):
   with self.assertRaisesRegex(profiles.AdminError,'PASSWORD_ENTRY_REQUIRED'):credential_run.load(p)
 def test_hidden_input_requires_tty_before_prompt(self):
  with patch.object(sys.stdin,'isatty',return_value=False),patch.object(manager.getpass,'getpass') as prompt:
   with self.assertRaisesRegex(profiles.AdminError,'INTERACTIVE_SSH_TTY_REQUIRED'):manager.passwords(('prop',))
   prompt.assert_not_called()
 def test_encryption_uses_stdin_never_argv(self):
  p=fixture();secret=secrets.token_urlsafe(48)
  with patch.object(manager.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=b'cipher')) as run:
   self.assertEqual(manager.encrypt(p,secret),b'cipher');args=run.call_args
   self.assertNotIn(secret,' '.join(args.args[0]));self.assertEqual(args.kwargs['input'],secret.encode())
   self.assertIn('--with-key=host',args.args[0]);self.assertIn('--name=mt5-prop-password',args.args[0])
 def test_encryption_error_is_redacted(self):
  secret=secrets.token_urlsafe(48)
  with patch.object(manager.subprocess,'run',return_value=SimpleNamespace(returncode=1,stdout=b'',stderr=secret.encode())):
   with self.assertRaisesRegex(profiles.AdminError,'CREDENTIAL_ENCRYPTION_FAILED') as error:manager.encrypt(fixture(),secret)
   self.assertNotIn(secret,str(error.exception))
 def test_atomic_update_preserves_other_account_and_permissions(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);peer=root/'personal.json';peer.write_bytes(b'peer-state');target=root/'prop.json'
   with patch.object(manager.os,"fchown") as owner:manager.atomic(target,b'new-state',0o600,0)
   owner.assert_called_once_with(unittest.mock.ANY,0,0)
   self.assertEqual(target.read_bytes(),b'new-state');self.assertEqual(peer.read_bytes(),b'peer-state')
   self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600);self.assertEqual(len(list(root.iterdir())),2)
 def test_atomic_rejects_symlink(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);real=root/'real';real.write_bytes(b'original');link=root/'link';link.symlink_to(real)
   with self.assertRaisesRegex(profiles.AdminError,'SYMLINK_REJECTED'):manager.atomic(link,b'changed',0o600,0)
   self.assertEqual(real.read_bytes(),b'original')
 def test_role_credential_ids_are_distinct(self):
  self.assertNotEqual(fixture('prop')['credential_id'],fixture('personal','2')['credential_id'])
 def test_runtime_forbids_root(self):
  with patch.object(credential_run.os,'geteuid',return_value=0):
   with self.assertRaisesRegex(profiles.AdminError,'NON_ROOT_RUNTIME_REQUIRED'):credential_run.environment()


 def test_unloaded_unit_does_not_block_initial_start(self):
  with patch.object(manager.subprocess,'run',return_value=SimpleNamespace(returncode=1)) as run:
   manager.systemctl('reset-failed','personal')
   self.assertEqual(run.call_count,1)
   self.assertIn('is-failed',run.call_args.args[0])
 def test_native_error_code_is_reported_without_message(self):
  from linux_mt5.contracts import TradeError
  secret=secrets.token_urlsafe(32)
  self.assertEqual(profiles.safe_error(TradeError('CONNECTION_UNVERIFIED',secret)),'CONNECTION_UNVERIFIED')
  self.assertEqual(profiles.safe_error(TradeError(secret,secret)),'ACCOUNT_OPERATION_FAILED')
  self.assertEqual(profiles.safe_error(RuntimeError(secret)),'ACCOUNT_OPERATION_FAILED')
 def test_os_error_message_is_not_exported(self):
  self.assertEqual(profiles.safe_error(PermissionError('sensitive-path')),'RUNTIME_PERMISSION_DENIED')


 def test_terminal_lifecycle_uses_credential_backed_cli_without_secret_arguments(self):
  secret=secrets.token_urlsafe(32)
  def load(_):
   os.environ['MT5_PROP_PASSWORD']=secret
  ready={'status':'running','managed':True,'lifecycle_status':'running_managed',
         'processes':[{'pid':123,'created':'456','path':'C:\\LinuxMT5\\PROP\\terminal64.exe'}]}
  stopped={'status':'stopped'}
  for role in ('prop','personal'):
   p=fixture(role)
   os.environ[p['password_env']]=secret
   for action in ('terminal-start','terminal-stop'):
    with patch.object(credential_run,'environment'), \
         patch.object(credential_run,'profile',return_value=p), \
         patch.object(credential_run,'load',side_effect=load), \
         patch.object(credential_run,'run_terminal',side_effect=[stopped,ready,ready] if action=='terminal-start' else [stopped]) as run, \
         patch.object(credential_run,'notify_ready') as notify, \
         patch.object(credential_run,'stop_start_unit') as stop_unit, \
         patch.object(sys,'argv',['credential_run.py',role,action]):
     self.assertEqual(0,credential_run.dispatch(role,action))
    if action=='terminal-start':
     self.assertEqual(run.call_count,3)
     notify.assert_called_once_with(role)
     stop_unit.assert_not_called()
    else:
     run.assert_called_once_with(role,'stop')
     stop_unit.assert_called_once_with(role)
     notify.assert_not_called()
   os.environ.pop(p['password_env'],None)

 def test_run_terminal_uses_explicit_managed_start_not_autostart(self):
  payload={'status':'running','managed':True,'processes':[{'pid':7,'created':'8','path':'C:\\LinuxMT5\\PROP\\terminal64.exe'}]}
  document=json.dumps({'ok':True,'data':payload})
  with patch.object(credential_run.subprocess,'run',
                   return_value=SimpleNamespace(returncode=0,stdout=document)) as run:
   self.assertEqual(payload,credential_run.run_terminal('prop','start'))
  args=run.call_args.args[0]
  self.assertIn('--require-managed',args)
  self.assertIn('--systemd-restart',args)
  self.assertNotIn('--autostart',args)
  self.assertIs(run.call_args.kwargs['stdout'],subprocess.PIPE)

 def test_start_intentional_skip_is_reported_as_failure_not_success(self):
  for role in ('prop','personal'):
   p=fixture(role)
   with patch.object(credential_run,'environment'), \
        patch.object(credential_run,'profile',return_value=p), \
        patch.object(credential_run,'load'), \
        patch.object(credential_run,'run_terminal',return_value={'status':'skipped','managed':False}), \
        patch.object(credential_run,'notify_ready') as notify, \
        patch.object(sys,'argv',['credential_run.py',role,'terminal-start']):
    with self.assertRaisesRegex(profiles.AdminError,'TERMINAL_START_UNCONFIRMED'):
     credential_run.dispatch(role,'terminal-start')
   notify.assert_not_called()

 def test_stop_start_unit_is_role_scoped(self):
  for role in ('prop','personal'):
   with patch.object(credential_run.subprocess,'run',
                     side_effect=[SimpleNamespace(returncode=0),SimpleNamespace(returncode=0),SimpleNamespace(returncode=3)]) as run:
    credential_run.stop_start_unit(role)
   self.assertEqual(run.call_args_list[0].args[0][-1],
                    'linux-mt5-terminal-start-'+role.upper()+'.service')
   self.assertEqual(run.call_args_list[1].args[0][-1],
                    'linux-mt5-terminal-start-'+role.upper()+'.service')
   self.assertEqual(run.call_args_list[1].args[0][2],'stop')



from audit_adapter import AUDIT_SOURCE,ReadOnlyAuditWorker
from linux_mt5.bridge.transport import TerminalWorker

class ReadOnlyAuditTests(unittest.TestCase):
 def harness(self,master=True):
  class ValidationError(Exception):pass
  namespace={'execute':lambda mt,c,op,p:{'state':op},'ValidationError':ValidationError}
  exec(compile(AUDIT_SOURCE,'rc91-audit','exec'),namespace)
  account=SimpleNamespace(margin=0,margin_free=1000,margin_level=0,leverage=100,margin_mode=2,trade_allowed=master)
  mt=SimpleNamespace(ACCOUNT_MARGIN_MODE_RETAIL_HEDGING=2,account_info=lambda:account,login=unittest.mock.Mock(return_value=True),symbol_info=lambda _:SimpleNamespace(trade_tick_size=.01,trade_tick_value=1,trade_tick_value_profit=1,trade_tick_value_loss=1,spread=20,spread_float=True,point=.01,digits=2),symbol_info_tick=lambda _:SimpleNamespace(time=100,time_msc=100000,bid=2000,ask=2000.2))
  credentials={'login':'1','server':'MetaQuotes-Demo','password':secrets.token_urlsafe(32)}
  return namespace,mt,credentials,ValidationError
 def test_market_reads_delegate_to_base_worker_without_history(self):
  namespace,mt,c,_=self.harness()
  for op in ("bars_m1","time_tick"):
   self.assertEqual(namespace["execute"](mt,c,op,{}),{"state":op})
 def test_probe_forces_explicit_login_and_adds_margin_fields(self):
  namespace,mt,c,_=self.harness();r=namespace['execute'](mt,c,'probe',{})
  mt.login.assert_called_once_with(1,password=c['password'],server='MetaQuotes-Demo',timeout=8000)
  self.assertTrue(r['hedging_mode']);self.assertEqual(r['leverage'],100);self.assertEqual(r['free_margin'],1000)
 def test_persistent_worker_reuses_authenticated_identity(self):
  namespace,mt,c,_=self.harness()
  for _ in range(3):namespace['execute'](mt,c,'probe',{})
  self.assertEqual(mt.login.call_count,1)
 def test_reconnect_generation_requires_explicit_login(self):
  namespace,mt,c,_=self.harness()
  for generation in (1,1,2,2):
   c['connection_generation']=generation
   namespace['execute'](mt,c,'probe',{})
  self.assertEqual(2,mt.login.call_count)
 def test_new_password_forces_new_explicit_login(self):
  namespace,mt,c,_=self.harness();namespace['execute'](mt,c,'probe',{});c['password']=secrets.token_urlsafe(32);namespace['execute'](mt,c,'probe',{})
  self.assertEqual(mt.login.call_count,2)
 def test_investor_permission_is_rejected(self):
  namespace,mt,c,error=self.harness(master=False)
  with self.assertRaisesRegex(error,'MASTER_ACCESS_REQUIRED'):namespace['execute'](mt,c,'probe',{})
 def test_login_failure_is_not_cached(self):
  namespace,mt,c,error=self.harness();mt.login.return_value=False
  with self.assertRaisesRegex(error,'RC91_AUTHENTICATION_FAILED'):namespace['execute'](mt,c,'probe',{})
  self.assertIsNone(namespace['_rc91_authenticated_identity'])
 def test_configuration_adds_tick_and_spread_without_claiming_offset(self):
  namespace,mt,c,_=self.harness();r=namespace['execute'](mt,c,'configuration',{'symbol':'XAUUSD','tick_offset_minutes':0})
  self.assertEqual(r['tick_size'],.01);self.assertEqual(r['tick_value'],1);self.assertEqual(r['spread_points'],20);self.assertFalse(r['offset_independently_verified']);mt.login.assert_not_called()
 def test_fast_snapshot_avoids_symbol_inventory(self):
  namespace,mt,c,_=self.harness()
  import time
  namespace['time']=time;namespace['account']=lambda *args,**kwargs:None
  a=mt.account_info();a.currency='USD';a.trade_expert=True
  meta=mt.symbol_info('XAUUSD');meta.trade_contract_size=100;meta.currency_base='XAU';meta.currency_profit='USD';meta.volume_min=.01;meta.volume_max=100;meta.volume_step=.01
  mt.symbol_info=lambda _:meta;mt.symbol_select=lambda *args:True
  mt.terminal_info=lambda:SimpleNamespace(trade_allowed=True,tradeapi_disabled=False)
  namespace['_rc91_base_execute']=unittest.mock.Mock(side_effect=AssertionError('inventory path used'))
  result=namespace['execute'](mt,c,'configuration',{'symbol':'XAUUSD','rc91_fast_snapshot':True,'tick_offset_minutes':120})
  self.assertEqual(result['contract_size'],100);self.assertEqual(result['bid'],2000);self.assertTrue(result['python_api'])
  namespace['_rc91_base_execute'].assert_not_called()
 def test_windows_adapter_rejects_order_operations(self):
  namespace,mt,c,error=self.harness()
  for action in ('open','close','ready','check'):
   with self.assertRaisesRegex(error,'RC91_READ_ONLY'):namespace['execute'](mt,c,action,{})
  mt.login.assert_not_called()
 def test_transport_rejects_orders_before_spawning_worker(self):
  worker=ReadOnlyAuditWorker(['unused'])
  with patch.object(TerminalWorker,'call') as call:
   with self.assertRaisesRegex(ValueError,'RC91_READ_ONLY'):worker.call(['terminal',{},'open',{}])
   call.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)


class LifecycleGuard(unittest.TestCase):
 def test_observer_respects_manual_stop(self):
  from contextlib import contextmanager
  from linux_mt5.contracts import TradeError
  b=credential_run.ObserverBridge.__new__(credential_run.ObserverBridge)
  b.config={'accounts':{'PROP':{'terminal':'test'}}}
  @contextmanager
  def blocked(*args):
   raise TradeError('TERMINAL_STOPPED','test')
   yield
  with patch.object(credential_run,'managed_attachment',blocked),patch.object(credential_run.Bridge,'request') as call:
   with self.assertRaises(TradeError):b.request('PROP','probe')
   with self.assertRaises(profiles.AdminError):b.request('PROP','open')
   call.assert_not_called()
 def test_expected_identity_forwarded(self):
  from contextlib import contextmanager
  b=credential_run.ObserverBridge.__new__(credential_run.ObserverBridge)
  b.config={'accounts':{'PROP':{'terminal':'test'}}}
  b.readiness_timeout=0
  identity={'pid':1,'created':'123','path':'test'}
  @contextmanager
  def ready(*args):
   self.assertEqual(0,args[2])
   yield identity
  with patch.object(credential_run,'managed_attachment',ready),patch.object(credential_run.Bridge,'request') as call:
   call.return_value={'connected':True}
   b.request('PROP','probe')
   self.assertTrue(b.ownership_observed)
   call.assert_called_once_with('PROP','probe',None,expected_process=identity)
   call.return_value={'connected':False,'failure':'MT5_CONNECT'}
   b.request('PROP','probe')
   self.assertFalse(b.ownership_observed)
  with self.assertRaises(profiles.AdminError):b.terminal_request('test','terminal_start')


class ProbeDiagnosticTests(unittest.TestCase):
 def test_verify_preserves_only_allowlisted_failure(self):
  from linux_mt5.contracts import TradeError
  p=fixture()
  for failure,expected in [('MT5_CONNECT','MT5_CONNECT'),('IDENTITY_MISMATCH','IDENTITY_MISMATCH'),
                           ('fixture password','CONNECTION_UNVERIFIED')]:
   b=SimpleNamespace(config={},last_probe_failure=failure)
   with patch.object(credential_run,'match_bridge'),patch.object(credential_run,'BrokerAccounts') as accounts:
    accounts.return_value.status.side_effect=TradeError('CONNECTION_UNVERIFIED','private detail')
    with self.assertRaises(Exception) as caught:credential_run.verify(b,p)
    self.assertEqual(profiles.safe_error(caught.exception),expected)
