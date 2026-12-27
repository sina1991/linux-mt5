import sys,time,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).parent))
import persistent_service as ps
import profiles,rpc_client

def fixture():
 return {'role':'personal','alias':'PERSONAL','login':'11001','server':'MetaQuotes-Demo','enabled':True,'dry_run':True,'authentication':'MASTER','credential_binding':{'login':'11001','server':'MetaQuotes-Demo'}}

class ServiceTests(unittest.TestCase):
 def setup_service(self):
  p=fixture()
  with patch.object(ps,'profile',return_value=p):s=ps.AccountService('personal')
  return s,p
 def test_order_request_rejected_before_bridge(self):
  s,p=self.setup_service()
  with patch.object(ps,'bridge') as b:
   for action in ('open','close','check','set-login','order-send'):
    with self.assertRaisesRegex(profiles.AdminError,'READ_ONLY_OPERATION_REQUIRED'):s.query(action)
   b.assert_not_called()
 def test_binding_drift_rejected_before_query(self):
  s,p=self.setup_service();p['credential_binding']={'login':'other'}
  with patch.object(ps,'profile',return_value=p),patch.object(ps,'permitted'),patch.object(ps,'bridge') as b:
   with self.assertRaisesRegex(profiles.AdminError,'PASSWORD_ENTRY_REQUIRED'):s.query('status')
   b.assert_not_called()
 def test_stale_snapshot_fails_explicitly(self):
  s,p=self.setup_service();s.snapshot={'ok':True,'observed_unix':time.time()-30,'observed':{'balance':450}}
  with patch.object(ps,'profile',return_value=p),patch.object(ps,'permitted'):
   r=s.query('snapshot');self.assertFalse(r['ok']);self.assertTrue(r['stale']);self.assertEqual(r['error'],'SNAPSHOT_STALE')
 def test_live_query_reuses_worker_and_releases_config(self):
  s,p=self.setup_service();worker=object();s.workers={'terminal':worker}
  b=SimpleNamespace(config={},workers={},close=lambda:None,ownership_observed=True)
  with patch.object(ps,'profile',return_value=p),patch.object(ps,'permitted'),patch.object(ps,'match_bridge'),patch.object(ps,'bridge',return_value=b),patch.object(ps,'verify',return_value={'connected':True,'login':p['login']}) as verify:
   for _ in range(2):
    r=s.query('status');self.assertEqual(r['source'],'persistent_worker_live');self.assertFalse(r['stale']);self.assertTrue(r['terminal_ownership_verified'])
    self.assertIs(s.workers['terminal'],worker);self.assertEqual(b.workers,{})
   self.assertEqual(verify.call_count,2)
   self.assertEqual(0,b.readiness_timeout)
 def test_observer_reads_orders_without_send(self):
  from unittest.mock import Mock
  s,p=self.setup_service()
  b=Mock(config={},workers={})
  b.request.return_value={'state':'observer_orders','orders':[]}
  with patch.object(ps,'profile',return_value=p),patch.object(ps,'permitted'),patch.object(ps,'match_bridge'),patch.object(ps,'bridge',return_value=b),patch.object(ps,'verify',return_value={'connected':True}):
   r=s.query('orders')
   self.assertEqual(r['orders'],[])
   b.request.assert_called_once_with('PERSONAL','observer_orders')
   self.assertNotIn('orders',s.snapshot)
 def test_engine_market_uses_only_read_operations_and_pending_tick_validation(self):
  from unittest.mock import Mock
  from linux_mt5.contracts import TradeError
  s,p=self.setup_service()
  now=int(time.time())
  b=Mock(config={'risk_percent':'2'},workers={},ownership_observed=True)
  meta=dict(state='configuration',tick_time=now,tick_time_msc=now*1000,bid=2000,ask=2000.01,
            contract_size=100,tick_size=.01,minimum=.01,maximum=100,step=.01,currency='USD',quote_asset='USD')
  b.request.side_effect=lambda alias,op,data:meta if op=='configuration' else dict(state='bars_m1',symbol='XAUUSD',bars=[{}])
  manager=Mock()
  manager.account.return_value=({},dict(effective_offset_minutes=0))
  manager.thresholds={}
  manager.show.return_value=dict(entry_blocking_reason='OFFSET_UNVERIFIED')
  manager.entry_guard.side_effect=TradeError('OFFSET_UNVERIFIED','test')
  with patch.object(ps,'profile',return_value=p),patch.object(ps,'permitted'),patch.object(ps,'match_bridge'),patch.object(ps,'bridge',return_value=b),patch.object(ps,'verify',return_value=dict(login=p['login'],server=p['server'],terminal='fixture')),patch('linux_mt5.bridge.time_manager.TimeManager',return_value=manager),patch('linux_mt5.bridge.time_policy.tm_tick',return_value=dict(validation_status='valid',normalized_utc=now)):
   result=s.query('engine_market')
   self.assertFalse(result['entry_allowed'])
   self.assertTrue(result['quote']['timestamp_verified'])
   self.assertFalse(result['trading_authorized'])
   self.assertEqual([x.args[1] for x in b.request.call_args_list],['configuration','bars_m1'])
   manager.validate.assert_called_once_with(p['alias'],'XAUUSD')
   self.assertIsNone(s.snapshot)
 def test_chart_reads_closed_candles_without_requiring_a_current_tick(self):
  from unittest.mock import Mock
  service,p=self.setup_service()
  service.snapshot={'cached':True}
  b=Mock(config={},workers={},ownership_observed=True)
  b.request.return_value=dict(state='bars_m1',symbol='XAUUSD',bars=[{'openTime':'2025-01-03T22:00:00+00:00'}])
  with patch.object(ps,'profile',return_value=p),patch.object(ps,'permitted'),patch.object(ps,'match_bridge'),patch.object(ps,'bridge',return_value=b),patch.object(ps,'verify',return_value={'connected':True}):
   result=service.query('chart')
  b.request.assert_called_once_with('PERSONAL','bars_m1',{'symbol':'XAUUSD','count':31})
  self.assertEqual(result['chart'],b.request.return_value)
  self.assertFalse(result['trading_authorized'])
  self.assertEqual(service.snapshot,{'cached':True})

 def test_rpc_rejects_order_before_socket(self):
  with self.assertRaisesRegex(profiles.AdminError,'READ_ONLY_OPERATION_REQUIRED'):rpc_client.call('personal','open')

if __name__=='__main__':unittest.main(verbosity=2)
