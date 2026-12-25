"""Management-only telemetry, scoped ledger reports and staged recovery."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from linux_mt5.management import monitoring, system
from linux_mt5.units.data import Store
from linux_mt5.management_cli import command_parser, dispatch
from linux_mt5.dashboard.__main__ import LocalServer
import http.client
import threading


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_scoped_history_and_reports_no_private_fields(self):
        folder = self.home/'profile-local'
        db = Store(folder)
        self.addCleanup(db.close)
        db.set_state('profile-run:run1', {'context': {'profile':'blue','secret':'PASSWORD'}})
        db.set_state('pair:a', {'protocol':2,'request_id':'a','chain':{'run_id':'run1','phase':1,'number':1},
            'status':'completed','dispatch_ms':5.0,'payload':{'credential':'PASSWORD'},
            'observed':[{'net':'12.50','closed':True,'login':'PRIVATE'},
                        {'net':'-3.00','closed':True,'password':'PASSWORD'}]})
        db.set_state('pair:b', {'protocol':2,'request_id':'b','chain':{},
            'status':'review','observed':[{'net':'999','closed':False}]})
        with patch.object(system,'STATE',self.home):
            history = monitoring.history()
            report = monitoring.reports()
        self.assertFalse(history['broker']['available'])
        self.assertFalse(history['broker_history_verified'])
        self.assertEqual(history['local']['items'][1]['profile'],'blue')
        self.assertNotIn('PASSWORD',json.dumps(history))
        self.assertNotIn('PRIVATE',json.dumps(history))
        data = report['sources']['local']
        self.assertEqual(data['completed_pairs'],1)
        self.assertEqual(data['local_closed_net_usd']['prop'],{'n':1,'net':'12.50'})
        self.assertEqual(data['local_closed_net_usd']['personal'],{'n':1,'net':'-3.00'})
        self.assertEqual(data['dispatch_ms']['p99'],5.0)

    def test_history_bound_missing_and_corrupt(self):
        db = Store(self.home/'broker')
        self.addCleanup(db.close)
        for i in range(103):
            db.set_state('pair:'+str(i),{'protocol':2,'request_id':str(i),'status':'review'})
        data = monitoring.ledger_history(self.home/'broker','broker-ledger')
        self.assertEqual(len(data['items']),100)
        self.assertTrue(data['truncated'])
        db.set_state('pair:bad',None)
        self.assertFalse(monitoring.ledger_history(self.home/'broker','broker-ledger')['available'])

    def test_resource_sampling_and_missing(self):
        with patch.object(monitoring,'PROC',self.home), patch.object(monitoring.time,'sleep'):
            (self.home/'meminfo').write_text('MemTotal: 1000 kB\nMemAvailable: 600 kB\nSwapTotal: 100 kB\nSwapFree: 90 kB\n')
            with patch.object(monitoring,'cpu_sample',side_effect=[(100,50),(200,110)]):
                report=monitoring.performance()
            self.assertEqual(report['cpu_percent'],40)
            self.assertEqual(report['memory']['used_kib'],400)
            self.assertEqual(report['memory']['swap_used_kib'],10)
            (self.home/'meminfo').unlink()
            self.assertIsNone(monitoring.performance()['memory'])

    def test_services_fixed_inventory_and_cli(self):
        def response(user,action,*args,timeout):
            self.assertEqual(action,'show')
            self.assertEqual(timeout,2)
            units=[a for a in args if not a.startswith('--')]
            blocks=['\n'.join(['Id='+u,'LoadState=loaded','ActiveState=active','SubState=running',
                                 'UnitFileState=enabled','MemoryCurrent=1024','CPUUsageNSec=12345']) for u in units]
            return SimpleNamespace(returncode=0,stdout='\n\n'.join(blocks))
        with patch.object(system,'systemctl',side_effect=response) as service:
            data=dispatch(command_parser().parse_args(['monitor','services']))
        self.assertEqual(service.call_count,2)
        self.assertTrue(all(item['memory_bytes']==1024 for item in data['items']))
        self.assertTrue(all(item['cpu_usage_ns']==12345 for item in data['items']))
        self.assertEqual(len(data['items']),12)
        self.assertFalse(data['trading_authorized'])

    def test_local_ledger_backup_and_staging(self):
        config=self.home/'config';config.mkdir()
        state=self.home/'state'
        db=Store(state/'profile-local')
        self.addCleanup(db.close)
        db.set_state('pair:a',{'status':'review'})
        backup=self.home/'backup'
        dest=self.home/'restore'
        with patch.object(system,'STATE',state),patch.object(system,'CONFIG',config):
            system.backup(backup)
            db.set_state('pair:a',{'status':'completed'})
            result=dispatch(command_parser().parse_args(['restore',str(backup),str(dest)]))
        self.assertFalse(result['activated'])
        restored=Store(dest/'state/profile-local')
        self.addCleanup(restored.close)
        self.assertEqual(restored.state('pair:a')['status'],'review')
        self.assertEqual(db.state('pair:a')['status'],'completed')

    def test_http_new_routes_read_only(self):
        with LocalServer(0) as server:
            self.assertIn('/api/monitor/performance',server.readers)
            server.readers['/api/monitor/performance']=lambda:{'cpu_percent':1}
            thread=threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                def request(method, token=None):
                    conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                    try:
                        conn.request(method,'/api/monitor/performance',headers={'Authorization':'Bearer '+token} if token else {})
                        response=conn.getresponse()
                        return response.status,response.read()
                    finally:
                        conn.close()
                self.assertEqual(request('GET')[0],401)
                self.assertEqual(request('POST',server.token)[0],405)
                status,body=request('GET',server.token)
                self.assertEqual(status,200)
                self.assertEqual(json.loads(body)['data']['cpu_percent'],1)
            finally:
                server.shutdown()
                thread.join()
