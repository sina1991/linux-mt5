"""Read-only local HTTP and service-projection contracts."""
import http.client
import json
import threading
import shutil
import subprocess
from pathlib import Path
from html.parser import HTMLParser
import time
import unittest
from unittest.mock import patch

from linux_mt5.dashboard import api, view
from linux_mt5.dashboard.__main__ import LocalServer
from linux_mt5.management.errors import ManagementError


class ProjectionTests(unittest.TestCase):
    def test_exposure_is_scoped_and_unavailable_is_not_empty(self):
        def observe(role,action):
            if role=='personal' and action=='positions':
                raise ManagementError('OBSERVER_UNAVAILABLE')
            return {'source':'persistent_worker_live','observed_unix':time.time(),
                    'terminal_ownership_verified':role=='prop',
                    action:[dict(symbol='XAUUSD',ticket=3,login='private',password='private')] if action=='positions' else []}
        with patch.object(api.accounts,'observe',side_effect=observe):
            data=api.exposure()
        self.assertNotIn('private',json.dumps(data))
        self.assertEqual(data['roles']['prop']['positions']['items'][0]['ticket'],3)
        self.assertTrue(data['roles']['prop']['orders']['available'])
        self.assertFalse(data['roles']['personal']['orders']['available'])
        self.assertFalse(data['roles']['personal']['positions']['available'])

    def test_chart_keeps_off_session_candles_separate_by_role(self):
        def observe(role, action):
            self.assertEqual(action, 'chart')
            return {'source': 'persistent_worker_live', 'terminal_ownership_verified': True,
                    'bars': [dict(openTime='2025-01-03T22:00:00+00:00', open=2000,
                                  high=2002, low=1999, close=2001 if role=='prop' else 2000,
                                  login='private')]}
        with patch.object(api.accounts, 'observe', side_effect=observe):
            data = api.chart()
        self.assertEqual(data['roles']['prop']['items'][0]['close'], 2001)
        self.assertEqual(data['roles']['personal']['items'][0]['close'], 2000)
        self.assertNotIn('private', json.dumps(data))

    def test_status_is_redacted_and_fail_closed(self):
        account = dict(balance=6000, equity=6000, currency='USD', login='private',
                       password='secret', verified=True, stale=False, observed_unix=time.time())
        source = dict(accounts={'prop':account, 'personal':dict(account, observed_unix=0)},
                      terminals={'roles': {role: dict(state='active', ownership_verified=True)
                                           for role in api.ROLES}},
                      observers={}, watchdog={'roles':{}}, clock={'clock_health':'unknown'},
                      trading_authorized=True)
        with patch.object(api.system, 'status', return_value=source):
            data = api.status()
        self.assertNotIn('private', json.dumps(data))
        self.assertNotIn('secret', json.dumps(data))
        self.assertTrue(data['roles']['prop']['terminal']['ownership_verified'])
        self.assertFalse(data['roles']['personal']['account']['verified'])
        self.assertFalse(data['roles']['personal']['terminal']['ownership_verified'])
        self.assertFalse(data['trading_authorized'])

    def test_risk_is_configuration_only(self):
        with patch.object(api.system, 'risk_status', return_value={
                'risk_percent':2,'evaluation_performed':False,'password':'secret',
                'trading_authorized':True}):
            self.assertEqual(api.risk(), {'risk_percent':2,'evaluation_performed':False,
                                         'trading_authorized':False})

    def test_catalogue_denial_and_redaction(self):
        with patch.object(api.accounts, 'list_accounts', return_value={'accounts':[
            {'number':'1','Name':'Test','Login':'secret','Password':'secret'}]}), \
                patch.object(api.accounts, 'admin', side_effect=ManagementError('DENIED')):
            data = api.catalogue()
        self.assertNotIn('secret', json.dumps(data))
        self.assertFalse(data['models']['available'])
        self.assertTrue(data['strategies']['available'])
        self.assertFalse(data['trading_authorized'])


class ViewTests(unittest.TestCase):
    def test_v39_shell_and_no_prototype_runtime(self):
        class Elements(HTMLParser):
            def __init__(self):
                super().__init__()
                self.attrs = []
            def handle_starttag(self, tag, attrs):
                self.attrs.append((tag, dict(attrs)))
        parser=Elements()
        parser.feed(view.HTML)
        ids=[a['id'] for _,a in parser.attrs if 'id' in a]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual([a['data-profile'] for _,a in parser.attrs if 'data-profile' in a],
                         ['yellow','blue'])
        self.assertEqual([a['data-phase'] for _,a in parser.attrs if 'data-phase' in a],
                         ['1','2','3'])
        self.assertEqual([a['src'] for tag,a in parser.attrs if tag=='script'], ['app.js'])
        self.assertFalse(any(k.startswith('on') or k=='style' for _,a in parser.attrs for k in a))
        self.assertIn('History &amp; Reports', view.HTML)
        self.assertIn('Not assigned in this profile', view.HTML)
        self.assertNotIn('source39', view.HTML+view.JS)
        self.assertNotIn('Math.random', view.JS)
        self.assertNotIn('innerHTML', view.JS)
        self.assertNotIn('order_send', view.JS)
        self.assertEqual(view.HTML.count('disabled>Lock Account'),2)

    def test_candidate_assets_are_external_and_no_fixture_adapter(self):
        class Elements(HTMLParser):
            def __init__(self):
                super().__init__(); self.attrs=[]
            def handle_starttag(self, tag, attrs):
                self.attrs.append((tag,dict(attrs)))
        for name,html in view.CANDIDATE.items():
            if not name.endswith('.html'): continue
            parser=Elements();parser.feed(html)
            ids=[a['id'] for _,a in parser.attrs if 'id' in a]
            self.assertEqual(len(ids),len(set(ids)),name)
            self.assertEqual([a.get('src') for tag,a in parser.attrs if tag=='script'],['app.js'])
            self.assertFalse(any(k.startswith('on') or k=='style' for _,a in parser.attrs for k in a))
            self.assertTrue({'sample-controls','practice-open','strategy-choice','model-choice','risk-choice','session-window'} <= set(ids))
            self.assertNotIn('previewAPI',html)
        self.assertNotIn('previewAPI',view.JS)

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable for frontend contract')
    def test_js_behavior(self):
        script=Path(__file__).with_name('dashboard_dom_check.js')
        subprocess.run(['node',str(script)],check=True,timeout=10)
        subprocess.run(['node',str(script),'--shared'],check=True,timeout=10)
        subprocess.run(['node',str(script),'--shared-managed'],check=True,timeout=10)
        for name in view.CANDIDATE:
            if name.endswith('.html'):
                for access in ('--shared','--shared-managed'):
                    subprocess.run(['node',str(script),name,access],check=True,timeout=10)


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.calls = 0

        def read():
            self.calls += 1
            return {'trading_authorized':False}

        def fail():
            raise ValueError('private detail')

        self.server = LocalServer(0, {'/api/status':read, '/api/catalogue':fail})
        self.worker = threading.Thread(target=self.server.serve_forever)
        self.worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.worker.join)
        self.addCleanup(self.server.shutdown)

    def request(self, path, method='GET', headers=None, authenticated=True):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)
        try:
            supplied = {'Authorization':'Bearer '+self.server.token} if authenticated else {}
            supplied.update(headers or {})
            connection.request(method, path, headers=supplied)
            response = connection.getresponse()
            return response.status, response.read(), dict(response.getheaders())
        finally:
            connection.close()

    def test_loopback_token_origin_read_only_and_throttle(self):
        self.assertEqual(self.server.server_address[0], '127.0.0.1')
        self.assertEqual(self.request('/api/status', authenticated=False)[0], 401)
        self.assertEqual(self.request('/api/status', headers={'Host':'evil.example'})[0], 403)
        self.assertEqual(self.request('/api/status', headers={'Sec-Fetch-Site':'cross-site'})[0], 403)
        self.assertEqual(self.request('/api/status', headers={'Origin':'https://evil.example'})[0], 403)
        self.assertEqual(self.request('/api/order', 'POST')[0], 405)
        self.assertEqual(self.request('/api/order')[0], 404)
        status, body, headers = self.request('/api/status')
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)['data']['trading_authorized'])
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])
        self.assertEqual(self.request('/api/status')[0],200)
        self.assertEqual(self.calls,1)

    def test_practice_replay_is_reproducible_and_read_only(self):
        path = '/api/chart/practice/123456'
        self.assertEqual(self.request(path, authenticated=False)[0], 401)
        self.assertEqual(self.request(path, 'POST')[0], 405)
        self.assertEqual(self.request(path+'0')[0], 404)
        status, body, _ = self.request(path)
        self.assertEqual(status, 200)
        self.assertEqual(body, self.request(path)[1])
        self.assertNotEqual(body, self.request('/api/chart/practice/123457')[1])
        data = json.loads(body)['data']
        self.assertTrue(data['synthetic'])
        self.assertEqual(len(data['frames']), 60)
        self.assertEqual(data['frames'][0]['immediate'], {'reason':'M1_PENDING'})
        for method in ('spike', 'immediate'):
            hits = [f[method]['sides'] for f in data['frames'] if 'sides' in f[method]]
            self.assertTrue(hits)
            self.assertTrue(all(sorted(hit) == ['buy','sell'] for hit in hits))
        self.assertNotIn(b'account_id', body)
        self.assertNotIn(b'order', body)
        self.assertEqual(self.calls, 0)

    def test_assets_and_generic_error(self):
        self.assertEqual(self.request('/', authenticated=False)[0], 200)
        self.assertIn(b'textContent',self.request('/app.js')[1])
        for name in view.CANDIDATE:
            status, _, headers = self.request('/'+name,authenticated=False)
            self.assertEqual(status,200)
            self.assertIn("script-src 'self'",headers['Content-Security-Policy'])
        self.assertEqual(self.request('/2715-unknown.html')[0],404)
        status, body, _ = self.request('/api/catalogue')
        self.assertEqual(status,503)
        self.assertNotIn(b'private detail',body)


class AccountHTTPTests(unittest.TestCase):
    def test_terminal_actions_require_confirmation_and_use_existing_guard(self):
        for action, expected in (('terminal-start', 'start'), ('terminal-release', 'stop')):
            request = {'action': action, 'role': 'personal', 'confirm_quiesced': True}
            with patch.object(api.system, 'terminal_lifecycle', return_value={'trading_authorized': False}) as lifecycle:
                for invalid in (dict(request, confirm_quiesced=1), dict(request, force=True)):
                    with self.assertRaisesRegex(ManagementError, 'CONFIRM_QUIESCED_REQUIRED'):
                        api.account_change(invalid)
                lifecycle.assert_not_called()
                self.assertFalse(api.account_change(request)['trading_authorized'])
                lifecycle.assert_called_once_with(expected, 'personal')

    def test_mutation_auth_origin_and_no_order(self):
        calls=[]
        def write(request):
            calls.append(request)
            return {'number':'1','trading_authorized':False}
        with LocalServer(0,{'/api/accounts':lambda:{'accounts':[]}},writer=write) as server:
            worker=threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                def post(path='/api/accounts',token=True,origin=True,payload=None):
                    conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
                    headers={'Content-Type':'application/json'}
                    if token:headers['Authorization']='Bearer '+server.token
                    if origin:headers['Origin']=f'http://127.0.0.1:{server.server_port}'
                    try:
                        conn.request('POST',path,json.dumps(payload or {'action':'add','password':'private'}),headers)
                        r=conn.getresponse()
                        return r.status,r.read()
                    finally:conn.close()
                self.assertEqual(post(token=False)[0],401)
                self.assertEqual(post(origin=False)[0],403)
                self.assertEqual(post('/api/order')[0],405)
                self.assertEqual(post(payload={'action':'order'})[0],400)
                self.assertEqual(post(payload={'action':'verified_pass'})[0],400)
                self.assertEqual(post(payload={'action':'advance_verified'})[0],400)
                self.assertEqual(post(token=False,payload={'action':'terminal-release'})[0],401)
                self.assertEqual(post(origin=False,payload={'action':'terminal-release'})[0],403)
                self.assertEqual(calls,[])
                status,body=post()
                self.assertEqual(status,200)
                self.assertNotIn(b'private',body)
                self.assertEqual(len(calls),1)
                self.assertEqual(post(payload={'action':'phase-activate','profile':'blue','phase':2})[0],200)
                self.assertEqual(calls[-1]['action'],'phase-activate')
                self.assertEqual(post(payload={'action':'engine-pause','profile':'blue'})[0],200)
                self.assertEqual(calls[-1]['action'],'engine-pause')
                self.assertEqual(post(payload={'action':'background-start'})[0],400)
                self.assertEqual(post(payload={'action':'background-resume'})[0],400)
                self.assertEqual(post(payload={'action':'engine-launch'})[0],200)
                self.assertEqual(calls[-1]['action'],'engine-launch')
                release={'action':'terminal-release','role':'personal','confirm_quiesced':True}
                self.assertEqual(post(payload=release)[0],200)
                self.assertEqual(calls[-1],release)
            finally:
                server.shutdown()
                worker.join()


class SharedLoginTests(unittest.TestCase):
    def test_owner_only_on_unix_socket(self):
        import socket
        listener, peer=socket.socketpair()
        with listener, peer:
            with self.assertRaises(ValueError):
                LocalServer(None,listener=listener,owner='owner',writer=lambda:None)
            with self.assertRaises(ValueError):
                LocalServer(0,owner='owner')
            with LocalServer(None,{'/api/status':lambda: {}},listener=listener,owner='owner') as srv:
                for method,uri,subjects,status in [
                    ('GET','/',[],403),('GET','/api/status',['other'],403),
                    ('GET','/api/status',['owner','owner'],403),
                    ('GET','/api/status',['owner'],200),('GET','/',['owner'],200),
                    ('POST','/api/accounts',['owner'],405)]:
                    client,server=socket.socketpair()
                    with client,server:
                        client.settimeout(3)
                        headers=''.join('X-MT5-Subject: '+value+'\r\n' for value in subjects)
                        client.sendall(f'{method} {uri} HTTP/1.0\r\nHost: localhost\r\n{headers}\r\n'.encode())
                        srv.finish_request(server, None)
                        self.assertEqual(int(client.recv(256).split()[1]),status)

    def test_shared_manager_requires_owner_origin_and_existing_action(self):
        import socket

        origin = 'https://dashboard.example.test'
        actions = []

        def writer(request):
            if request['action'] == 'engine-launch':
                raise ManagementError('PROFILE_WEB_LAUNCH_NOT_ARMED')
            actions.append(request)
            return {'trading_authorized': False}

        listener, peer = socket.socketpair()
        with listener, peer, LocalServer(
            None, {'/api/status': lambda: {}}, writer,
            listener=listener, owner='owner', shared_origin=origin,
        ) as server:
            def request(method, path, headers, payload=None):
                body = json.dumps(payload).encode() if payload is not None else b''
                head = f'{method} {path} HTTP/1.0\r\nHost: localhost\r\n'
                if body:
                    head += f'Content-Type: application/json\r\nContent-Length: {len(body)}\r\n'
                client, accepted = socket.socketpair()
                with client, accepted:
                    client.settimeout(3)
                    client.sendall((head + headers + '\r\n').encode() + body)
                    server.finish_request(accepted, None)
                    accepted.shutdown(socket.SHUT_WR)
                    response = client.makefile('rb')
                    with response:
                        raw = response.read()
                return int(raw.split()[1]), raw.split(b'\r\n\r\n', 1)[1]

            owner = 'X-MT5-Subject: owner\r\n'
            same_origin = f'Origin: {origin}\r\n'
            action = {'action': 'engine-pause', 'profile': 'blue'}
            for rejected in (
                same_origin, owner, owner + 'Origin: https://other.example.test\r\n',
                owner + same_origin * 2, owner + same_origin + 'Sec-Fetch-Site: cross-site\r\n',
                owner * 2 + same_origin,
            ):
                self.assertEqual(request('POST', '/api/accounts', rejected, action)[0], 403)
            self.assertEqual(actions, [])
            self.assertEqual(request('POST', '/api/accounts', owner + same_origin,
                                     {'action': 'dry-run-off'})[0], 400)
            status, body = request('POST', '/api/accounts', owner + same_origin,
                                   {'action': 'engine-launch'})
            self.assertEqual(status, 409)
            self.assertEqual(json.loads(body)['error']['code'], 'PROFILE_WEB_LAUNCH_NOT_ARMED')
            status, body = request('POST', '/api/accounts', owner + same_origin, action)
            self.assertEqual(status, 200)
            self.assertFalse(json.loads(body)['data']['trading_authorized'])
            self.assertEqual(actions, [action])
            status, body = request('GET', '/api/status', owner)
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(body)['data']['account_management'])
