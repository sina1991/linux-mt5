"""Cross-process startup lock and managed readiness regression tests."""
import contextlib
import fcntl
import statistics
import time
import io
import json
import sys
from types import SimpleNamespace
import multiprocessing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.startup import coordinated_lock, ready_terminal, managed_attachment, backoff_bounds
from linux_mt5.bridge.terminals import Terminals
from linux_mt5.contracts import TradeError
from linux_mt5.bridge import worker
from linux_mt5.bridge.watchdog import check_terminal
from linux_mt5.bridge.startup import boot_identity


class InventoryWorker:
    def __init__(self, command):
        self.home = Path(command[0])

    def call(self, request, timeout=25):
        path, _, operation, _ = request
        slot = self.home / ('prop.json' if 'PROP' in path else 'personal.json')
        processes = json.loads(slot.read_text()) if slot.exists() else []
        if operation == 'terminal_status':
            return dict(state='observed', processes=processes, binary_exists=not slot.with_suffix('.missing').exists())
        if operation == 'terminal_start':
            if processes:
                return dict(state='running', processes=processes, created=False)
            counter = slot.with_suffix('.count')
            count = int(counter.read_text())+1 if counter.exists() else 1
            counter.write_text(str(count))
            processes = [dict(pid=100+count, created=str(1000+count), path=path)]
            slot.write_text(json.dumps(processes))
            if slot.with_suffix('.unknown').exists():
                raise TimeoutError('lost creation receipt')
            return dict(state='running', processes=processes, created=True)
        if operation == 'terminal_exposure':
            return dict(state='exposure', positions=0, orders=0)
        if operation == 'terminal_stop':
            slot.write_text('[]')
            return dict(state='stopped')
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

    def test_readiness_timeout_without_record(self):
        now = [0.0]
        sleeps = []
        def sleep(delay):
            sleeps.append(delay)
            now[0] += delay
        with patch.dict('os.environ',LINUX_MT5_LOCK_BACKOFF_INITIAL_MS='20',LINUX_MT5_LOCK_BACKOFF_MAX_MS='250'):
            with patch('linux_mt5.bridge.startup.time.monotonic',side_effect=lambda:now[0]),patch('linux_mt5.bridge.startup.time.sleep',side_effect=sleep):
                with self.assertRaises(TradeError) as error:
                    with ready_terminal(self.terminals,'PROP',.04):
                        self.fail('missing receipt accepted')
        self.assertEqual('TERMINAL_NOT_READY',error.exception.code)
        self.assertAlmostEqual(.04,sum(sleeps))

    def test_uncontended_lock_cost_and_no_nested_flock(self):
        path = self.terminals.path('PROP')
        with patch('linux_mt5.bridge.client.fcntl.flock',wraps=fcntl.flock) as flock:
            with coordinated_lock(self.bridge,path,0):
                with self.bridge.terminal_lock(path):
                    pass
        self.assertEqual(4,flock.call_count)  # two acquisitions and two releases
        results = {}
        with patch('linux_mt5.bridge.startup.time.sleep',side_effect=AssertionError('unexpected wait')):
            for name, acquire in (('transport',lambda:self.bridge.terminal_lock(path)),
                                  ('coordinated',lambda:coordinated_lock(self.bridge,path,0))):
                samples = []
                for _ in range(500):
                    started = time.perf_counter_ns()
                    with acquire():
                        pass
                    samples.append((time.perf_counter_ns()-started)/1000)
                samples.sort()
                results[name] = dict(samples=len(samples),median_us=round(statistics.median(samples),2),
                                     p95_us=round(samples[474],2))
        print('STARTUP_LOCK_BENCH '+json.dumps(results,sort_keys=True),flush=True)

    def test_terminal_first_and_missing_binary_peer(self):
        path = self.home/'prop.missing'
        path.touch()
        with self.assertRaises(TradeError) as error:
            self.terminals.start('PROP')
        self.assertEqual('TERMINAL_BINARY_NOT_FOUND',error.exception.code)
        self.assertEqual({},self.terminals.record(self.terminals.path('PROP')))
        self.assertTrue(self.terminals.start('PERSONAL')['managed'])
        with ready_terminal(self.terminals,'PERSONAL',0) as expected:
            self.assertEqual(101,expected['pid'])

    def test_invalid_boot_and_uid(self):
        with patch('linux_mt5.bridge.startup.Path.read_text',return_value='not-a-uuid'):
            self.assertIsNone(boot_identity())
        with patch('linux_mt5.bridge.terminals.boot_identity',return_value=None):
            unverified = Terminals(self.bridge)
            with self.assertRaises(TradeError) as error:
                unverified.start('PROP')
            self.assertEqual('BOOT_ID_UNAVAILABLE',error.exception.code)
        self.terminals.start('PROP')
        with patch('linux_mt5.bridge.terminals.os.geteuid',return_value=self.terminals.uid+1):
            with self.assertRaises(TradeError):
                with ready_terminal(Terminals(self.bridge),'PROP',0):
                    self.fail('wrong UID accepted')

    def test_transport_contention_releases_executor(self):
        path = self.terminals.path('PROP')
        other = Bridge(self.home,self.config,worker_factory=InventoryWorker)
        try:
            with self.bridge.terminal_lock(path):
                with self.assertRaises(TradeError):
                    with coordinated_lock(other,path,.03):
                        self.fail('transport lock acquired')
                with other.terminal_lock('executor:'+path):
                    pass
        finally:
            other.close()

    def test_adopt_refuses_missing_boot_without_overwriting_record(self):
        self.terminals.start('PROP')
        path = self.terminals.path('PROP')
        before = self.terminals.record(path)
        with patch('linux_mt5.bridge.terminals.boot_identity',return_value=None):
            with self.assertRaises(TradeError) as error:
                Terminals(self.bridge).adopt('PROP')
        self.assertEqual('BOOT_ID_UNAVAILABLE',error.exception.code)
        self.assertEqual(before,self.terminals.record(path))

    def test_duplicate_unmanaged_and_unknown_receipts(self):
        path = self.terminals.path('PROP')
        slot = self.home/'prop.json'
        identity = dict(pid=91,created='991',path=path)
        slot.write_text(json.dumps([identity,dict(identity,pid=92)]))
        with self.assertRaises(TradeError) as error:
            self.terminals.start('PROP',require_managed=True)
        self.assertEqual('DUPLICATE_TERMINAL',error.exception.code)
        slot.write_text(json.dumps([identity]))
        with self.assertRaises(TradeError):
            self.terminals.start('PROP',require_managed=True)
        with self.assertRaises(TradeError):
            with ready_terminal(self.terminals,'PROP',0):
                self.fail('unmanaged process accepted')
        slot.write_text('[]')
        (self.home/'prop.unknown').touch()
        with self.assertRaises(TradeError):
            self.terminals.start('PROP')
        before = self.terminals.record(path)
        self.assertEqual('unknown',before['phase'])
        self.assertEqual('review',check_terminal(self.terminals,'PROP',recover=True)['status'])
        with self.assertRaises(TradeError):
            self.terminals.start('PROP',require_managed=True)
        self.assertEqual(before,self.terminals.record(path))
        self.assertEqual('1',(self.home/'prop.count').read_text())

    def test_manual_stop_persists_after_reopen(self):
        self.terminals.start('PROP')
        self.terminals.stop('PROP')
        other = Bridge(self.home,self.config,worker_factory=InventoryWorker)
        try:
            terminals = Terminals(other)
            self.assertEqual('manual_stop',check_terminal(terminals,'PROP',recover=True)['status'])
            with self.assertRaises(TradeError) as error:
                with ready_terminal(terminals,'PROP',0):
                    self.fail('manual stop bypassed')
            self.assertEqual('TERMINAL_STOPPED',error.exception.code)
            self.assertEqual('1',(self.home/'prop.count').read_text())
        finally:
            other.close()

    def test_independent_watchdog_recovery(self):
        for role in ('PROP','PERSONAL'):
            self.terminals.start(role)
        (self.home/'prop.json').write_text('[]')
        self.assertEqual('recovered',check_terminal(self.terminals,'PROP',recover=True)['status'])
        self.assertEqual('healthy',check_terminal(self.terminals,'PERSONAL',recover=True)['status'])
        self.assertEqual('2',(self.home/'prop.count').read_text())
        self.assertEqual('1',(self.home/'personal.count').read_text())
        (self.home/'personal.json').write_text('[]')
        self.assertEqual('recovered',check_terminal(self.terminals,'PERSONAL',recover=True)['status'])
        self.assertEqual('2',(self.home/'personal.count').read_text())

    def test_parallel_start_and_monitor_with_gate(self):
        ctx = multiprocessing.get_context('spawn')
        gate, queue = ctx.Event(), ctx.Queue()
        jobs = [('PROP','start'),('PROP','start'),('PERSONAL','start'),('PROP','wait'),('PERSONAL','wait')]
        started = [ctx.Event() for _ in jobs]
        children = [ctx.Process(target=child_gate,args=(self.home,self.config,role,action,gate,event,queue))
                    for (role,action),event in zip(jobs,started)]
        for process in children:
            process.start()
        try:
            for event in started:
                self.assertTrue(event.wait(10))
            gate.set()
            for _ in jobs:
                self.assertEqual('ok',queue.get(timeout=15))
            for process in children:
                process.join(10)
                self.assertEqual(0,process.exitcode)
            for role in ('prop','personal'):
                self.assertEqual('1',(self.home/(role+'.count')).read_text())
        finally:
            gate.set()
            for process in children:
                if process.is_alive():
                    process.terminate()
                    process.join()
            queue.close()

    def test_reconnect_and_watchdog_during_active_creation(self):
        self.terminals.start('PROP')
        path = self.terminals.path('PROP')
        (self.home/'prop.json').write_text('[]')
        ctx = multiprocessing.get_context('spawn')
        entered, release, queue = ctx.Event(),ctx.Event(),ctx.Queue()
        process = ctx.Process(target=child_blocked_start,args=(self.home,self.config,entered,release,queue))
        process.start()
        try:
            self.assertTrue(entered.wait(10))
            self.assertEqual('starting',self.terminals.record(path)['phase'])
            with self.assertRaises(TradeError) as error:
                with managed_attachment(self.bridge,{'terminal':path},0):
                    self.fail('reconnect before managed readiness')
            self.assertEqual('TERMINAL_BUSY',error.exception.code)
            with patch.dict('os.environ',LINUX_MT5_STARTUP_WAIT='0'):
                with self.assertRaises(TradeError) as error:
                    check_terminal(self.terminals,'PROP',recover=True)
                self.assertEqual('TERMINAL_BUSY',error.exception.code)
            self.assertEqual('1',(self.home/'prop.count').read_text())
            self.assertTrue(self.terminals.start('PERSONAL')['managed'])
            release.set()
            self.assertEqual('ok',queue.get(timeout=10))
            process.join(10)
            self.assertEqual(0,process.exitcode)
            with managed_attachment(self.bridge,{'terminal':path},0) as expected:
                self.assertEqual(102,expected['pid'])
            self.assertEqual('2',(self.home/'prop.count').read_text())
            self.assertEqual('healthy',check_terminal(self.terminals,'PROP',recover=True)['status'])
        finally:
            release.set()
            if process.is_alive():
                process.terminate()
                process.join()
            queue.close()

    def test_attachment_serializes_manual_stop_and_watchdog(self):
        self.terminals.start('PROP')
        ctx = multiprocessing.get_context('spawn')
        entered, release, queue = ctx.Event(),ctx.Event(),ctx.Queue()
        process = ctx.Process(target=child_hold,args=(self.home,self.config,entered,release,queue))
        process.start()
        try:
            self.assertTrue(entered.wait(10))
            with self.assertRaises(TradeError) as error:
                self.terminals.stop('PROP')
            self.assertEqual('TERMINAL_BUSY',error.exception.code)
            with self.assertRaises(TradeError):
                check_terminal(self.terminals,'PROP',recover=True)
            self.assertTrue(self.terminals.start('PERSONAL')['managed'])
            release.set()
            self.assertEqual('ok',queue.get(timeout=10))
            process.join(10)
            self.assertEqual('stopped',self.terminals.stop('PROP')['status'])
        finally:
            release.set()
            if process.is_alive():
                process.terminate()
                process.join()
            queue.close()


def child_gate(home, config, role, action, gate, started, queue):
    bridge = Bridge(home,config,worker_factory=InventoryWorker)
    try:
        terminals = Terminals(bridge)
        started.set()
        if not gate.wait(10):
            raise RuntimeError('gate timeout')
        if action == 'start':
            path = terminals.path(role)
            with coordinated_lock(bridge,path,5):
                if not terminals.start_locked(role,path,require_managed=True)['managed']:
                    raise RuntimeError('not managed')
        else:
            with ready_terminal(terminals,role,5):
                pass
        queue.put('ok')
    except Exception as exc:
        queue.put(getattr(exc,'code',str(exc)))
    finally:
        bridge.close()


def child_blocked_start(home, config, entered, release, queue):
    class BlockedWorker(InventoryWorker):
        def call(self, request, timeout=25):
            if request[2] == 'terminal_start':
                entered.set()
                if not release.wait(10):
                    raise RuntimeError('release timeout')
            return super().call(request,timeout)
    bridge = Bridge(home,config,worker_factory=BlockedWorker)
    try:
        if not Terminals(bridge).start('PROP',require_managed=True)['managed']:
            raise RuntimeError('not managed')
        queue.put('ok')
    except Exception as exc:
        queue.put(getattr(exc,'code',str(exc)))
    finally:
        bridge.close()


def child_hold(home, config, entered, release, queue):
    bridge = Bridge(home,config,worker_factory=InventoryWorker)
    try:
        with ready_terminal(Terminals(bridge),'PROP',5):
            entered.set()
            if not release.wait(10):
                raise RuntimeError('release timeout')
        queue.put('ok')
    finally:
        bridge.close()


class WorkerStartupTests(unittest.TestCase):
    def setUp(self):
        self.path = r'C:\LinuxMT5\PROP\terminal64.exe'
        self.expected = dict(pid=101,created='1001',path=self.path)
        self.identity = dict(login='1',server='demo',password='fixture',expected_process=self.expected)
        self.mt = SimpleNamespace(initialize=Mock(return_value=True),shutdown=Mock(),
                                  terminal_info=Mock(return_value=SimpleNamespace(connected=True,path=r'C:\LinuxMT5\PROP')))

    def serve(self, count, identities=None):
        identities = [self.identity]*count if identities is None else identities
        data = ''.join(json.dumps([self.path,identity,'probe',{}])+'\n' for identity in identities)
        stdin = SimpleNamespace(buffer=io.BytesIO(data.encode()))
        with patch.dict(sys.modules,MetaTrader5=self.mt),patch.object(worker.sys,'stdin',stdin),contextlib.redirect_stdout(io.StringIO()) as out:
            worker.serve()
        return [json.loads(line) for line in out.getvalue().splitlines()]

    def test_warm_worker_avoids_full_inventory(self):
        with patch.object(worker,'process_identity',return_value=self.expected) as inventory,patch.object(worker,'verify_live_process') as live,patch.object(worker,'account'),patch.object(worker,'execute',return_value={'state':'probe'}):
            results = self.serve(3)
        self.assertEqual(['probe']*3,[r['state'] for r in results])
        self.assertEqual(3,inventory.call_count)
        self.assertEqual(2,live.call_count)
        self.mt.initialize.assert_called_once()

    def test_terminal_missing_before_initialize(self):
        with patch.object(worker,'process_identity',side_effect=worker.ValidationError('TERMINAL_NOT_READY')),patch.object(worker,'execute') as execute:
            result = self.serve(1)[0]
        self.assertEqual('TERMINAL_NOT_READY',result['failure'])
        self.mt.initialize.assert_not_called()
        execute.assert_not_called()

    def test_identity_change_during_initialize(self):
        with patch.object(worker,'process_identity',side_effect=[self.expected,worker.ValidationError('TERMINAL_ATTACHMENT_CHANGED')]),patch.object(worker,'execute') as execute:
            result = self.serve(1)[0]
        self.assertEqual('TERMINAL_ATTACHMENT_CHANGED',result['failure'])
        self.mt.initialize.assert_called_once()
        execute.assert_not_called()

    def test_warm_pid_disappears_no_blind_reconnect(self):
        with patch.object(worker,'process_identity',return_value=self.expected),patch.object(worker,'verify_live_process',side_effect=worker.ValidationError('TERMINAL_ATTACHMENT_CHANGED')),patch.object(worker,'account'),patch.object(worker,'execute',return_value={'state':'probe'}) as execute:
            results = self.serve(2)
        self.assertEqual('probe',results[0]['state'])
        self.assertEqual('TERMINAL_ATTACHMENT_CHANGED',results[1]['failure'])
        self.mt.initialize.assert_called_once()
        execute.assert_called_once()

    def test_worker_reconnects_only_after_new_verified_identity(self):
        replacement = dict(self.expected,pid=102,created='1002')
        next_identity = dict(self.identity,expected_process=replacement)
        generations = []
        def execute(mt, identity, operation, payload):
            generations.append(identity['connection_generation'])
            return {'state':'probe'}
        with patch.object(worker,'process_identity',side_effect=lambda terminal,expected:expected),patch.object(worker,'verify_live_process',side_effect=worker.ValidationError('TERMINAL_ATTACHMENT_CHANGED')),patch.object(worker,'account'),patch.object(worker,'execute',side_effect=execute):
            results = self.serve(3,[self.identity,self.identity,next_identity])
        self.assertEqual('probe',results[0]['state'])
        self.assertEqual('TERMINAL_ATTACHMENT_CHANGED',results[1]['failure'])
        self.assertEqual('probe',results[2]['state'])
        self.assertEqual(2,self.mt.initialize.call_count)
        self.assertEqual([1,2],generations)

    def test_live_process_checks_pid_without_enumeration(self):
        with patch('linux_mt5.bridge.windows_process.WindowsProcesses') as api:
            api.return_value.read.return_value = self.expected
            worker.verify_live_process(self.expected)
            api.return_value.read.assert_called_once_with(101)
            api.return_value.find.assert_not_called()
            api.return_value.read.return_value = dict(self.expected,created='different')
            with self.assertRaisesRegex(worker.ValidationError,'TERMINAL_ATTACHMENT_CHANGED'):
                worker.verify_live_process(self.expected)

class StopRaceTests(unittest.TestCase):
    def test_failed_termination_requires_signaled_original_handle(self):
        from unittest.mock import Mock, patch
        from linux_mt5.bridge import windows_process as win
        identity = dict(pid=42, created='123', path=r'C:\terminal.exe')
        for state in (0, 258, 0xffffffff):
            with self.subTest(state=state), patch.object(win.ctypes, 'WINFUNCTYPE', win.ctypes.CFUNCTYPE, create=True):
                api = object.__new__(win.WindowsProcesses)
                api.user = Mock()
                api.kernel = Mock()
                api.kernel.OpenProcess.return_value = 81
                api.describe = Mock(return_value=identity)
                api.kernel.WaitForSingleObject.side_effect = [258, state]
                api.kernel.TerminateProcess.return_value = False
                if state == 0:
                    self.assertTrue(api.stop(identity, True, 0))
                else:
                    with self.assertRaisesRegex(ValueError, 'PROCESS_STOP_UNCONFIRMED'):
                        api.stop(identity, True, 0)
                api.describe.assert_called_once_with(81, 42)
                api.kernel.TerminateProcess.assert_called_once_with(81, 1)
                api.kernel.WaitForSingleObject.assert_called_with(81, 5000)
                api.kernel.CloseHandle.assert_called_once_with(81)
