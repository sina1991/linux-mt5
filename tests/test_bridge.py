import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.transport import TerminalWorker
from linux_mt5.bridge import worker
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError


class FakeWorker:
    calls = []
    result = {"state": "filled"}
    fail = False

    def __init__(self, command):
        self.command = command

    def call(self, request, timeout=25):
        self.calls.append(request)
        if self.fail:
            raise TimeoutError()
        return self.result

    def close(self):
        pass


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.config = self.home / 'bridge.json'
        self.config.write_text(json.dumps({"command": [sys.executable], "accounts": {
            "USER": {"terminal": "C:\\User\\terminal64.exe", "login": "123", "server": "AnyBroker",
                     "password_env": "TEST_BRIDGE_PASSWORD"}}}))
        self.env = patch.dict(os.environ, TEST_BRIDGE_PASSWORD="test-only-secret")
        self.env.start()
        # Pre-existing broker tests model transport/risk with no real UTC source.
        # Dedicated time-manager tests exercise the actual gates without this mock.
        self.time_fixture = patch('linux_mt5.bridge.time_manager.TimeManager.entry_guard', return_value={'fixture':'synthetic broker clock'})
        self.time_fixture.start()
        self.addCleanup(self.time_fixture.stop)
        FakeWorker.calls = []
        FakeWorker.fail = False
        FakeWorker.result = {"state": "filled"}

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def bridge(self):
        return Bridge(self.home, self.config, worker_factory=FakeWorker)

    def test_persistent_request_replay_and_credentials_not_in_database(self):
        b = self.bridge()
        self.assertEqual("filled", b.request("USER", "open", {"volume": 1}, request_id="one")["state"])
        b.close()
        b = self.bridge()
        try:
            self.assertTrue(b.request("USER", "open", {"volume": 1}, request_id="one")["replayed"])
            self.assertEqual(1, len(FakeWorker.calls))
            rows = b.store.db.execute("SELECT payload,result FROM broker_requests").fetchall()
            self.assertNotIn("test-only-secret", str([tuple(r) for r in rows]))
            with self.assertRaises(TradeError) as error:
                b.request("USER", "open", {"volume": 2}, request_id="one")
            self.assertEqual("REQUEST_CONFLICT", error.exception.code)
        finally:
            b.close()

    def test_timeout_remains_unknown_after_restart_without_resend(self):
        FakeWorker.fail = True
        b = self.bridge()
        result = b.request("USER", "close", {}, request_id="unknown")
        self.assertFalse(result["retry_allowed"])
        b.close()
        FakeWorker.fail = False
        b = self.bridge()
        try:
            self.assertTrue(b.request("USER", "close", {}, request_id="unknown")["replayed"])
            self.assertEqual(1, len(FakeWorker.calls))
        finally:
            b.close()

    def test_reservation_survives_interrupted_operation(self):
        b = self.bridge()
        def interrupted(self, request, timeout):
            raise KeyboardInterrupt()
        with patch.object(FakeWorker, "call", interrupted):
            with self.assertRaises(KeyboardInterrupt):
                b.request("USER", "open", {}, request_id="interrupt")
        b.close()
        b = self.bridge()
        try:
            result = b.request("USER", "open", {}, request_id="interrupt")
            self.assertTrue(result["replayed"])
            self.assertEqual("reserved_before_send", result["reason"])
        finally:
            b.close()

    def test_terminal_lock_excludes_another_process_client(self):
        b, other = self.bridge(), self.bridge()
        try:
            with b.terminal_lock("C:\\User\\terminal64.exe"):
                with self.assertRaises(TradeError) as error:
                    other.request("USER", "probe")
                self.assertEqual("TERMINAL_BUSY", error.exception.code)
        finally:
            b.close()
            other.close()

    def test_cli_status_routes_through_configured_bridge(self):
        FakeWorker.result = {"login": "123", "server": "AnyBroker", "trade_mode": 2, "connected": True}
        with patch('linux_mt5.bridge.client.TerminalWorker', FakeWorker):
            # Default factories are bound on definition, inject at constructor instead.
            with patch('linux_mt5.bridge.client.Bridge', side_effect=lambda *a: Bridge(*a, worker_factory=FakeWorker)):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code = main(['--backend', 'mt5', '--bridge-config', str(self.config), '--home', str(self.home),
                                 'mt5', 'status', '--account', 'USER'])
        self.assertEqual(0, code)
        self.assertEqual('mt5', json.loads(out.getvalue())['backend'])
        self.assertEqual('probe', FakeWorker.calls[0][2])

    def test_all_account_types_pass_identity_checks_in_worker_serve(self):
        for mode in (0, 1, 2):
            account = SimpleNamespace(login=123, server='AnyBroker', trade_mode=mode, balance=500,
                                      equity=500, currency='EUR', trade_allowed=True, trade_expert=True)
            info = SimpleNamespace(connected=True, tradeapi_disabled=False, trade_allowed=True)
            fake = SimpleNamespace(initialize=lambda *a, **k: True, shutdown=lambda: None,
                                   terminal_info=lambda: info, account_info=lambda: account)
            identity = {"login": "123", "server": "AnyBroker", "password": "test"}
            req = ["C:\\User\\terminal64.exe", identity, "probe", {}]
            stdin = SimpleNamespace(buffer=io.BytesIO((json.dumps(req)+'\n').encode()))
            with patch.dict(sys.modules, MetaTrader5=fake), patch.object(sys, 'stdin', stdin):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    worker.serve()
            self.assertEqual(mode, json.loads(out.getvalue())["trade_mode"])

    def test_identity_mismatch_and_permissions_remain_enforced(self):
        a = SimpleNamespace(login=999, server='AnyBroker', trade_mode=2)
        fake = SimpleNamespace(terminal_info=lambda: SimpleNamespace(connected=True), account_info=lambda: a)
        with self.assertRaises(worker.ValidationError) as e:
            worker.account(fake, {"login": "123", "server": "AnyBroker"}, probe=True)
        self.assertEqual('IDENTITY_MISMATCH', str(e.exception))
        a.login = 123
        fake.terminal_info = lambda: SimpleNamespace(connected=True, tradeapi_disabled=True)
        with self.assertRaises(worker.ValidationError) as e:
            worker.account(fake, {"login": "123", "server": "AnyBroker"})
        self.assertEqual('EXTERNAL_PYTHON_API_DISABLED', str(e.exception))

    def test_real_transport_reuses_process_and_closes_after_timeout(self):
        transport = TerminalWorker([sys.executable])
        transport.source = '''import sys,json,time,os
def serve():
 for line in sys.stdin.buffer:
  request=json.loads(line)
  if request.get('wait'): time.sleep(2)
  print(json.dumps({'pid':os.getpid(),'value':request.get('value')}),flush=True)
'''
        try:
            a = transport.call({'value': 1})
            b = transport.call({'value': 2})
            self.assertEqual(a['pid'], b['pid'])
            with self.assertRaises(subprocess.TimeoutExpired):
                transport.call({'wait': True}, timeout=.05)
            self.assertIsNone(transport.process)
            self.assertEqual(3, transport.call({'value': 3})['value'])
        finally:
            transport.close()
