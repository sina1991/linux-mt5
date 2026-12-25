"""Loopback-only, opt-in preview. No daemon or runtime integration."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets
import time
from . import api, view
from ..management.system import runtime_user

ASSETS = {'/': ('text/html; charset=utf-8', view.HTML),
          '/app.css': ('text/css; charset=utf-8', view.CSS),
          '/app.js': ('text/javascript; charset=utf-8', view.JS)}


class LocalServer(HTTPServer):
    def __init__(self, port, readers=None):
        super().__init__(('127.0.0.1', port), Handler)
        self.readers = readers if readers is not None else {
            '/api/status': api.status, '/api/catalogue': api.catalogue, '/api/risk': api.risk}
        self.cache = {}
        self.token = secrets.token_urlsafe(32)

    def read(self, path):
        now = time.monotonic()
        # Shared throttle across tabs: no background polling inside the server.
        ttl = 1 if path == '/api/status' else 5
        cached = self.cache.get(path)
        if cached and now-cached[0] < ttl:
            return cached[1]
        try:
            data = self.readers[path]()
            result = 200, json.dumps(dict(schema_version=api.SCHEMA, ok=True, data=data),
                                     allow_nan=False).encode()
        except Exception:
            result = 503, json.dumps(dict(schema_version=api.SCHEMA, ok=False,
                                         error={'code': 'DASHBOARD_DATA_UNAVAILABLE'})).encode()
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

    def do_GET(self):
        port = self.server.server_port
        if (len(self.headers.get_all('Host', [])) != 1
                or self.headers['Host'] not in (f'127.0.0.1:{port}', f'localhost:{port}')
                or self.headers.get('Sec-Fetch-Site') == 'cross-site'
                or self.headers.get('Origin') not in (None, f'http://127.0.0.1:{port}',
                                                      f'http://localhost:{port}')):
            self.reply(403, 'text/plain', b'Forbidden')
        elif self.path in ASSETS:
            mime, content = ASSETS[self.path]
            self.reply(200, mime, content.encode())
        elif self.path in self.server.readers:
            credential = self.headers.get('Authorization', '')
            if (len(self.headers.get_all('Authorization', [])) != 1
                    or not credential.isascii()
                    or not secrets.compare_digest(credential, 'Bearer '+self.server.token)):
                self.reply(401, 'application/json', b'{"ok":false,"error":{"code":"AUTH_REQUIRED"}}')
                return
            status, body = self.server.read(self.path)
            self.reply(status, 'application/json', body)
        else:
            self.reply(404, 'text/plain', b'Not found')

    def do_POST(self):
        self.reply(405, 'text/plain', b'Read only')

    do_PUT = do_PATCH = do_DELETE = do_POST


def main():
    parser = argparse.ArgumentParser(description='Read-only Linux-MT5 dashboard (loopback only)')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('port must be between 1024 and 65535')
    if not runtime_user():
        parser.error('run as the linux-mt5 runtime user')
    with LocalServer(args.port) as server:
        print(f'Linux-MT5 dashboard: http://127.0.0.1:{args.port}/#{server.token}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
