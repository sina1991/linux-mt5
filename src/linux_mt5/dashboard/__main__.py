"""Dashboard transport for loopback and the owner-authenticated Shared Login socket."""
import argparse
import os
import re
import socket
from socketserver import BaseServer
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets
import time
from . import api, view, practice
from ..management import monitoring
from ..management.system import runtime_user
from ..management.errors import ManagementError

ASSETS = {'/': ('text/html; charset=utf-8', view.HTML),
          '/app.css': ('text/css; charset=utf-8', view.CSS),
          '/light.css': ('text/css; charset=utf-8', view.LIGHT),
          '/themes.css': ('text/css; charset=utf-8', view.THEMES),
          '/app.js': ('text/javascript; charset=utf-8', view.JS)}

ASSETS.update({'/'+name: ('text/html; charset=utf-8' if name.endswith('.html') else
                             'text/javascript; charset=utf-8' if name.endswith('.js') else
                             'text/css; charset=utf-8', content)
               for name, content in (view.CANDIDATE | view.ACCOUNT_REVIEW).items()})

class LocalServer(HTTPServer):
    def __init__(self, port, readers=None, writer=None, *, listener=None, owner=None, shared_origin=None, account_delegates=()):
        self.owner = owner
        self.account_delegates = tuple(account_delegates)
        if self.account_delegates and (listener is None or writer is None or shared_origin is None
                or len(self.account_delegates) != len(set(self.account_delegates))
                or any(not re.fullmatch(r'[A-Za-z0-9._@:+-]{1,128}', actor)
                       or actor == owner for actor in self.account_delegates)):
            raise ValueError('Invalid account-only delegation')
        self.require_actor = bool(self.account_delegates)
        self.shared_origin = shared_origin
        if shared_origin is not None and (listener is None or writer is None
                or re.fullmatch(r'https://[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::[1-9][0-9]{0,4})?',
                                shared_origin) is None):
            raise ValueError('Expected the exact HTTPS browser origin for Shared Login management')
        if listener is None:
            if owner is not None:
                raise ValueError('Shared login requires a Unix listener')
            super().__init__(('127.0.0.1', port), Handler)
        else:
            if (listener.family != socket.AF_UNIX or not owner or not owner.isascii()
                    or not owner.isprintable() or owner.strip() != owner or (writer is not None and shared_origin is None)):
                raise ValueError('Invalid shared login configuration')
            BaseServer.__init__(self, listener.getsockname(), Handler)
            self.socket = listener
        self.readers = readers if readers is not None else {
            '/api/status': api.status, '/api/catalogue': api.catalogue, '/api/risk': api.risk,
            '/api/monitor/exposure': api.exposure, '/api/chart': api.chart,
            '/api/monitor/history': monitoring.history, '/api/monitor/reports': monitoring.reports,
            '/api/monitor/reports/blue': lambda: monitoring.reports('blue'),
            '/api/monitor/reports/yellow': lambda: monitoring.reports('yellow'),
            '/api/monitor/performance': monitoring.performance, '/api/monitor/services': monitoring.services,
            '/api/monitor/time': monitoring.clock, '/api/monitor/events': monitoring.events}
        self.writer = writer
        if writer is not None and readers is None:
            self.readers['/api/accounts'] = api.account_configuration
            self.readers['/api/account-control'] = api.account_control
        self.cache = {}
        self.token = secrets.token_urlsafe(32)

    def read(self, path):
        now = time.monotonic()
        # Shared throttle across tabs: no background polling inside the server.
        ttl = 1 if path in ('/api/status','/api/account-control') else 5
        cached = self.cache.get(path)
        if cached and now-cached[0] < ttl:
            return cached[1]
        try:
            data = self.readers[path]()
            if path == '/api/status':
                data = dict(data, account_management=self.writer is not None)
            result = 200, json.dumps(dict(schema_version=api.SCHEMA, ok=True, data=data),
                                     allow_nan=False).encode()
        except Exception as error:
            code = 'DASHBOARD_DATA_UNAVAILABLE'
            if path == '/api/accounts':
                code = 'ACCOUNT_CATALOGUE_UNAVAILABLE'
                if isinstance(error, ManagementError) and isinstance(error.code, str) and re.fullmatch(r'[A-Z][A-Z0-9_]{1,79}', error.code):
                    code = error.code
            result = 503, json.dumps(dict(schema_version=api.SCHEMA, ok=False,
                                         error={'code': code})).encode()
        self.cache[path] = (time.monotonic(), result)
        return result

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(3)
        return connection, address


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # No account data, request targets or identifiers in logs.

    def reply(self, status, content_type, body):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def allowed_origin(self, post=False):
        if self.server.owner is not None:
            subjects = self.headers.get_all('X-MT5-Subject', [])
            authenticated_owner = (self.headers.get_all('Host') == ['localhost']
                                   and len(subjects) == 1 and subjects[0].isascii()
                                   and secrets.compare_digest(subjects[0], self.server.owner))
            if not post:
                return authenticated_owner
            return (authenticated_owner and self.server.shared_origin is not None
                    and self.headers.get_all('Origin') == [self.server.shared_origin]
                    and self.headers.get_all('Sec-Fetch-Site', []) in ([], ['same-origin']))
        port = self.server.server_port
        return not (len(self.headers.get_all('Host', [])) != 1
                or self.headers['Host'] not in (f'127.0.0.1:{port}', f'localhost:{port}')
                or self.headers.get('Sec-Fetch-Site') == 'cross-site'
                or self.headers.get('Origin') not in (None, f'http://127.0.0.1:{port}',
                                                      f'http://localhost:{port}')) and (not post or self.headers.get('Origin') in
                    (f'http://127.0.0.1:{port}',f'http://localhost:{port}'))

    def authenticated(self):
        if self.server.owner is not None:
            return self.allowed_origin()
        credential = self.headers.get('Authorization', '')
        return (len(self.headers.get_all('Authorization', [])) == 1 and credential.isascii()
                and secrets.compare_digest(credential, 'Bearer '+self.server.token))

    def actor_is_owner(self):
        if not self.server.require_actor:
            return True
        actors = self.headers.get_all('X-MT5-Actor', [])
        return (len(actors) == 1 and actors[0].isascii()
                and secrets.compare_digest(actors[0], self.server.owner))

    def actor_is_account_delegate(self):
        actors = self.headers.get_all('X-MT5-Actor', [])
        return bool(self.server.writer is not None and self.server.account_delegates
                    and len(actors) == 1 and actors[0].isascii()
                    and any(secrets.compare_digest(actors[0], actor)
                            for actor in self.server.account_delegates))

    def actor_can_manage_accounts(self):
        return self.actor_is_owner() or self.actor_is_account_delegate()

    @staticmethod
    def delegated_broker_request(request):
        action = request.get('action')
        if action in ('terminal-connect','terminal-release-job'):
            return True  # Fixed worker revalidates exact request and all account/lifecycle guards.
        if action == 'add':
            server = request.get('Server')
        elif action in ('edit', 'remove'):
            number = request.get('number')
            expected = request.get('expected')
            if not isinstance(number, str) or not re.fullmatch(r'[0-9]+', number) or not isinstance(expected, dict):
                return False
            server = expected.get('Server')
        else:
            return False
        return isinstance(server, str) and bool(server.strip()) and server.strip().casefold() != 'mt5-linux'

    @staticmethod
    def delegated_catalogue(data):
        # No internal ledger, engine ticket, model, phase or trading settings.
        fields = ('number','Name','Type','Server','Login','kind','host_binding','verified',
                  'balance','currency','observed_unix','balance_source')
        accounts = [{k:record[k] for k in fields if k in record}
                    for record in data['accounts'] if record.get('kind') == 'broker']
        numbers = {record['number'] for record in accounts}
        return dict(accounts=accounts, slots={k:v for k,v in data['slots'].items()
                     if v.get('number') in numbers}, revision=data['revision'],
                     pending_internal=[], trading_authorized=False)

    def do_GET(self):
        if not self.allowed_origin():
            self.reply(403, 'text/plain', b'Forbidden')
        elif self.path in ('/api/accounts','/api/account-control') and not self.actor_can_manage_accounts():
            self.reply(403, 'text/plain', b'Forbidden')
        elif self.path in ASSETS:
            mime, content = ASSETS[self.path]
            self.reply(200, mime, content.encode())
        elif re.fullmatch(r'/api/chart/practice/[1-9][0-9]{5}', self.path):
            if not self.authenticated():
                self.reply(401, 'application/json', b'{"ok":false,"error":{"code":"AUTH_REQUIRED"}}')
                return
            try:
                data = practice.replay(int(self.path.rsplit('/', 1)[1]))
                body = json.dumps(dict(schema_version=api.SCHEMA, ok=True, data=data), allow_nan=False)
            except Exception:
                self.reply(503, 'application/json', b'{"ok":false,"error":{"code":"PRACTICE_UNAVAILABLE"}}')
                return
            self.reply(200, 'application/json', body.encode())
        elif self.path in self.server.readers:
            if not self.authenticated():
                self.reply(401, 'application/json', b'{"ok":false,"error":{"code":"AUTH_REQUIRED"}}')
                return
            status, body = self.server.read(self.path)
            if self.path == '/api/status' and status == 200:
                projected = json.loads(body)
                scope = ('owner' if self.actor_is_owner() else
                         'broker' if self.actor_is_account_delegate() else 'none')
                if self.server.writer is None:
                    scope = 'none'
                projected['data']['account_management'] = scope != 'none'
                projected['data']['account_management_scope'] = scope
                body = json.dumps(projected, allow_nan=False).encode()
            elif self.path == '/api/accounts' and status == 200 and not self.actor_is_owner():
                try:
                    projected = json.loads(body)
                    projected['data'] = self.delegated_catalogue(projected['data'])
                    body = json.dumps(projected, allow_nan=False).encode()
                except (KeyError, TypeError, ValueError):
                    self.reply(503, 'application/json', b'{"ok":false,"error":{"code":"ACCOUNT_CATALOGUE_UNAVAILABLE"}}')
                    return
            self.reply(status, 'application/json', body)
        else:
            self.reply(404, 'text/plain', b'Not found')

    def do_POST(self):
        if self.path != '/api/accounts' or self.server.writer is None:
            self.reply(405, 'text/plain', b'Operation unavailable')
            return
        if not self.allowed_origin(post=True) or not self.actor_can_manage_accounts():
            self.reply(403, 'text/plain', b'Forbidden')
            return
        if not self.authenticated():
            self.reply(401, 'application/json', b'{"ok":false,"error":{"code":"AUTH_REQUIRED"}}')
            return
        try:
            lengths=self.headers.get_all('Content-Length',[])
            if (len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit()
                    or not 0<int(lengths[0])<=16384 or self.headers.get('Transfer-Encoding')
                    or self.headers.get_content_type()!='application/json'):
                raise ManagementError('INVALID_CATALOGUE_REQUEST')
            request=json.loads(self.rfile.read(int(lengths[0])))
            if not isinstance(request,dict) or request.get('action') not in (
                    'add','create','edit','remove','assign','lock','unlock','clear',
                    'terminal-start','terminal-release','terminal-connect','terminal-release-job','select-model','select-strategy',
                    'phase-activate','chain-prepare','chain-bind','chain-transfer','chain-archive','engine-pause','engine-launch','engine-confirm','engine-stop'):
                raise ManagementError('INVALID_CATALOGUE_REQUEST')
            if not self.actor_is_owner() and not self.delegated_broker_request(request):
                self.reply(403, 'application/json', b'{"ok":false,"error":{"code":"BROKER_ACCOUNT_SCOPE_REQUIRED"}}')
                return
            result=self.server.writer(request)
            status=200
            body=dict(schema_version=api.SCHEMA,ok=True,data=result)
        except ManagementError as error:
            status=400 if error.code=='INVALID_CATALOGUE_REQUEST' else 409
            body=dict(schema_version=api.SCHEMA,ok=False,error={'code':error.code})
        except (ValueError,TypeError):
            status=400
            body=dict(schema_version=api.SCHEMA,ok=False,error={'code':'INVALID_CATALOGUE_REQUEST'})
        except Exception:
            status=503
            body=dict(schema_version=api.SCHEMA,ok=False,error={'code':'DASHBOARD_DATA_UNAVAILABLE'})
        finally:
            self.server.cache.clear()
        self.reply(status,'application/json',json.dumps(body,allow_nan=False).encode())

    def do_PUT(self):
        self.reply(405,'text/plain',b'Operation unavailable')

    do_PATCH = do_DELETE = do_PUT


def main():
    parser = argparse.ArgumentParser(description='Linux-MT5 dashboard (loopback only; no order submission)')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--manage-accounts',action='store_true',help='Opt in to the fixed installed catalogue helper')
    parser.add_argument('--shared-login',action='store_true',help='Owner-authenticated 30nA systemd socket')
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('port must be between 1024 and 65535')
    if not runtime_user():
        parser.error('run as the linux-mt5 runtime user')
    if args.shared_login:
        if (os.getenv('LISTEN_PID') != str(os.getpid())
                or os.getenv('LISTEN_FDS') != '1' or not os.getenv('MT5_LOGIN_SUBJECT')):
            parser.error('One systemd socket and a configured owner are required.')
        origin = os.getenv('MT5_DASHBOARD_ORIGIN') if args.manage_accounts else None
        if args.manage_accounts and not origin:
            parser.error('MT5_DASHBOARD_ORIGIN is required for Shared Login management')
        with socket.socket(fileno=3) as listener:
            if listener.getsockname() != '/run/linux-mt5-dashboard.sock':
                parser.error('Unexpected dashboard listener')
            with LocalServer(None, listener=listener, owner=os.environ['MT5_LOGIN_SUBJECT'],
                             writer=api.account_change if args.manage_accounts else None,
                             shared_origin=origin,
                             account_delegates=tuple(filter(None, os.getenv('MT5_ACCOUNT_DELEGATES','').split(',')))) as server:
                server.require_actor = args.manage_accounts
                server.serve_forever()
        return
    with LocalServer(args.port,writer=api.account_change if args.manage_accounts else None) as server:
        print(f'Linux-MT5 dashboard: http://127.0.0.1:{args.port}/#{server.token}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
