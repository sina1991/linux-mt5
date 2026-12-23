"""Cross-process startup lock and managed readiness regression tests."""
import json
import multiprocessing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.startup import coordinated_lock, ready_terminal, backoff_bounds
from linux_mt5.bridge.terminals import Terminals
from linux_mt5.contracts import TradeError


class InventoryWorker:
    def __init__(self, command):
        self.home = Path(command[0])

    def call(self, request, timeout=25):
        path, _, operation, _ = request
        slot = self.home / ('prop.json' if 'PROP' in path else 'personal.json')
        processes = json.loads(slot.read_text()) if slot.exists() else []
        if operation == 'terminal_status':
            return dict(state='observed', processes=processes, binary_exists=True)
        if operation == 'terminal_start':
            if processes:
                return dict(state='running', processes=processes, created=False)
            processes = [dict(pid=101, created='1001', path=path)]
            slot.write_text(json.dumps(processes))
            return dict(state='running', processes=processes, created=True)
        raise AssertionError(operation)

    def close(self):
        pass


def child_wait(home, config, role, started, queue):
    bridge = Bridge(home, config, worker_factory=InventoryWorker)
    try:
        started.set()
        with ready_terminal(Terminals(bridge), role, 5) as expected:
            queue.put(expected)
    except Exception as exc:
        queue.put({'error':getattr(exc,'code',type(exc).__name__)})
    finally:
        bridge.close()


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.config = self.home/'bridge.json'
        self.config.write_text(json.dumps(dict(command=[str(self.home)], accounts={},
            terminals={r:{'path':'C:\\LinuxMT5\\'+r+'\\terminal64.exe'} for r in ('PROP','PERSONAL')})))
        self.bridge = Bridge(self.home,self.config,worker_factory=InventoryWorker)
        self.addCleanup(self.bridge.close)
        self.terminals = Terminals(self.bridge)

    def test_monitor_first_cross_process_and_independent_peer(self):
        ctx = multiprocessing.get_context('spawn')
        started, queue = ctx.Event(), ctx.Queue()
        process = ctx.Process(target=child_wait,args=(self.home,self.config,'PROP',started,queue))
        process.start()
        try:
            self.assertTrue(started.wait(10))
            self.assertTrue(self.terminals.start('PERSONAL')['managed'])
            self.assertTrue(self.terminals.start('PROP')['managed'])
            self.assertEqual(101,queue.get(timeout=10)['pid'])
            process.join(10)
            self.assertEqual(0,process.exitcode)
        finally:
            if process.is_alive():
                process.terminate()
                process.join()
            queue.close()

    def test_missing_and_stale_records_block_attachment(self):
        with self.assertRaises(TradeError):
            with ready_terminal(self.terminals,'PROP',0):
                self.fail('missing receipt accepted')
        self.terminals.start('PROP')
        with patch('linux_mt5.bridge.terminals.boot_identity',return_value='old-boot'):
            with self.assertRaises(TradeError):
                with ready_terminal(Terminals(self.bridge),'PROP',0):
                    self.fail('stale receipt accepted')
        with ready_terminal(self.terminals,'PROP',0) as expected:
            self.assertEqual(101,expected['pid'])

    def test_contention_and_no_body_retry(self):
        path = self.terminals.path('PROP')
        other = Bridge(self.home,self.config,worker_factory=InventoryWorker)
        try:
            with self.bridge.terminal_lock('executor:'+path):
                with self.assertRaises(TradeError):
                    with coordinated_lock(other,path,.05):
                        self.fail('lock unexpectedly acquired')
                self.assertTrue(Terminals(other).start('PERSONAL')['managed'])
        finally:
            other.close()
        attempts = []
        with self.assertRaises(TradeError):
            with coordinated_lock(self.bridge,path,1):
                attempts.append(1)
                raise TradeError('TERMINAL_BUSY','after dispatch')
        self.assertEqual([1],attempts)

    def test_configurable_backoff(self):
        with patch.dict('os.environ',LINUX_MT5_LOCK_BACKOFF_INITIAL_MS='20',LINUX_MT5_LOCK_BACKOFF_MAX_MS='250'):
            self.assertEqual((.02,.25),backoff_bounds())
        with patch.dict('os.environ',LINUX_MT5_LOCK_BACKOFF_INITIAL_MS='300',LINUX_MT5_LOCK_BACKOFF_MAX_MS='250'):
            with self.assertRaises(TradeError):
                backoff_bounds()
