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
 def test_rpc_rejects_order_before_socket(self):
  with self.assertRaisesRegex(profiles.AdminError,'READ_ONLY_OPERATION_REQUIRED'):rpc_client.call('personal','open')

if __name__=='__main__':unittest.main(verbosity=2)
