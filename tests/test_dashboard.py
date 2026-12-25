"""Read-only local HTTP and service-projection contracts."""
import http.client
import json
import threading
import time
import unittest
from unittest.mock import patch

from linux_mt5.dashboard import api
from linux_mt5.dashboard.__main__ import LocalServer
from linux_mt5.management.errors import ManagementError


class ProjectionTests(unittest.TestCase):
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

    def test_catalogue_denial_and_redaction(self):
        with patch.object(api.accounts, 'list_accounts', return_value={'accounts':[
            {'number':'1','Name':'Test','Login':'secret','Password':'secret'}]}), \
                patch.object(api.accounts, 'admin', side_effect=ManagementError('DENIED')):
            data = api.catalogue()
        self.assertNotIn('secret', json.dumps(data))
        self.assertFalse(data['models']['available'])
        self.assertTrue(data['strategies']['available'])
        self.assertFalse(data['trading_authorized'])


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

    def test_assets_and_generic_error(self):
        self.assertEqual(self.request('/', authenticated=False)[0], 200)
        self.assertIn(b'textContent',self.request('/app.js')[1])
        status, body, _ = self.request('/api/catalogue')
        self.assertEqual(status,503)
        self.assertNotIn(b'private detail',body)
