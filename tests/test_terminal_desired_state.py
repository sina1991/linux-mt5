"""Persistent desired state, boot-scoped holds and independent lifecycle concurrency."""
import contextlib
import io
import json
import multiprocessing
from pathlib import Path
import unittest
from unittest.mock import patch

from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.startup import ready_terminal
from linux_mt5.bridge.terminals import Terminals
from linux_mt5.bridge.watchdog import check_terminal
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError
import test_terminal_lifecycle as fixtures
import test_startup_coordination as concurrency


BOOT = 'b33aaff0-1111-4444-9999-0123456789ab'


class DesiredStateTests(unittest.TestCase):
    setUp = fixtures.LifecycleTests.setUp
    tearDown = fixtures.LifecycleTests.tearDown
    assert_code = fixtures.LifecycleTests.assert_code

    def reboot(self):
        self.api.processes.clear()
        self.b.close()
        self.b = Bridge(self.home, self.config, worker_factory=self.factory)
        with patch('linux_mt5.bridge.terminals.boot_identity', return_value=BOOT):
            self.terminals = Terminals(self.b)

    def running(self):
        self.terminals.start('T01', require_managed=True)
        self.terminals.configure('T01', 'autostart', True)

    def desired(self):
        return self.terminals.desired(self.terminals.path('T01'))

    def test_persistent_stop_reboot_and_explicit_resume(self):
        self.running()
        self.terminals.stop('T01')
        before = self.desired()
        self.assertFalse(before['desired_running'])
        self.assertTrue(before['autostart'])
        self.reboot()
        self.assertEqual(before, self.desired())
        self.assertEqual('skipped', self.terminals.start('T01', autostart=True)['status'])
        self.assertNotEqual('recovered', check_terminal(self.terminals, 'T01', recover=True)['status'])
        with self.assertRaises(TradeError) as e:
            with ready_terminal(self.terminals, 'T01', 0):
                self.fail('persistent stop bypassed')
        self.assertEqual('TERMINAL_STOPPED', e.exception.code)
        self.assertEqual(1, self.api.starts)
        self.assertTrue(self.terminals.start('T01', require_managed=True)['managed'])
        self.assertTrue(self.desired()['desired_running'])
        self.assertEqual(2, self.api.starts)

    def test_temporary_stop_boot_scoped_hold(self):
        self.running()
        self.terminals.stop('T01', mode='temporary')
        self.assertTrue(self.desired()['desired_running'])
        self.assertEqual('temporary', self.desired()['hold_reason'])
        self.assertTrue(self.desired()['hold_active'])
        self.assertEqual('skipped', self.terminals.start('T01', autostart=True)['status'])
        self.assertNotEqual('recovered', check_terminal(self.terminals, 'T01', recover=True)['status'])
        self.reboot()
        self.assertFalse(self.desired()['hold_active'])
        self.assertTrue(self.terminals.start('T01', autostart=True)['managed'])
        self.assertEqual(2, self.api.starts)

    def test_shutdown_preserves_intent_and_autostart(self):
        self.running()
        self.terminals.stop('T01', mode='shutdown')
        self.assertTrue(self.desired()['desired_running'])
        self.assertTrue(self.desired()['autostart'])
        self.assertEqual('shutdown', self.desired()['hold_reason'])
        self.assertEqual('shutdown', self.terminals.record(self.terminals.path('T01'))['action'])
        self.reboot()
        self.assertTrue(self.terminals.start('T01', autostart=True)['managed'])
        self.terminals.stop('T01')
        self.terminals.stop('T01', mode='shutdown')
        self.assertFalse(self.desired()['desired_running'])

    def test_shutdown_preserves_legacy_explicit_stop_record(self):
        path = self.terminals.path('T01')
        before = self.terminals.save(path, 'stopped', action='stop')
        self.terminals.stop('T01', mode='shutdown')
        self.assertEqual(before, self.terminals.record(path))
        self.assertEqual('legacy_stop', self.desired()['source'])
        self.reboot()
        self.assertEqual('skipped', self.terminals.start('T01', autostart=True)['status'])

    def test_reset_requires_explicit_resume_even_when_autostart_on(self):
        self.running()
        self.api.processes.clear()
        self.fail_start_before = True
        with self.assertRaises(TradeError):
            self.terminals.start('T01')
        self.fail_start_before = False
        self.terminals.reset('T01')
        self.assertFalse(self.desired()['desired_running'])
        self.assertTrue(self.desired()['autostart'])
        self.assertEqual('skipped', self.terminals.start('T01', autostart=True)['status'])

    def test_autostart_off_and_recovery_independent(self):
        self.terminals.start('T01')
        self.assertFalse(self.desired()['autostart'])
        self.api.processes.clear()
        self.assertEqual('recovered', check_terminal(self.terminals, 'T01', recover=True)['status'])
        self.terminals.configure('T01', 'watchdog_recovery', False)
        self.api.processes.clear()
        self.assertEqual('policy_blocked', check_terminal(self.terminals, 'T01', recover=True)['status'])
        self.assertEqual('skipped', self.terminals.start('T01', autostart=True)['status'])
        self.assertEqual(2, self.api.starts)
        self.terminals.start('T01')
        self.assertFalse(self.desired()['watchdog_recovery'])

    def test_disabled_does_not_stop_a_running_process(self):
        self.running()
        self.assert_code('TERMINAL_DISABLE_REQUIRES_STOP', lambda: self.terminals.configure('T01', 'enabled', False))
        self.assertTrue(self.desired()['enabled'])
        self.assertEqual([], self.api.stops)
        self.terminals.stop('T01')
        self.terminals.configure('T01', 'enabled', False)
        self.assertEqual('skipped', self.terminals.start('T01', autostart=True)['status'])
        self.assert_code('TERMINAL_DISABLED', lambda: self.terminals.start('T01'))
        self.terminals.configure('T01', 'enabled', True)
        self.assertFalse(self.desired()['desired_running'])
        self.assertEqual('skipped', self.terminals.start('T01', autostart=True)['status'])

    def test_unconfigured_and_legacy_stop_fail_closed(self):
        self.assertEqual('unconfigured', self.desired()['source'])
        self.assertEqual('skipped', self.terminals.start('T01', autostart=True)['status'])
        self.assertEqual([], self.operations)
        path = self.terminals.path('T01')
        self.terminals.save(path, 'stopped', action='stop')
        self.assertEqual('legacy_stop', self.desired()['source'])
        self.terminals.configure('T01', 'autostart', True)
        self.assertFalse(self.desired()['desired_running'])
        self.assertEqual('skipped', self.terminals.start('T01', autostart=True)['status'])
        self.assertEqual(0, self.api.starts)

    def test_legacy_running_does_not_authorize_automation(self):
        path = self.terminals.path('T01')
        self.api.processes = [{'pid':44, 'created':'12345', 'path':path}]
        self.terminals.save(path, 'running', self.api.processes[0], 'start')
        with self.assertRaises(TradeError):
            with ready_terminal(self.terminals, 'T01', 0):
                self.fail('missing policy authorized attachment')
        self.assertEqual('skipped', self.terminals.start('T01', autostart=True)['status'])
        self.assertTrue(self.terminals.start('T01', require_managed=True)['managed'])
        self.assertTrue(self.desired()['desired_running'])
        self.assertEqual(0, self.api.starts)

    def test_uncertain_receipt_is_not_cleared_by_resume_or_stop(self):
        self.running()
        self.api.processes.clear()
        self.fail_start_after = True
        with self.assertRaises(TradeError):
            self.terminals.start('T01')
        path = self.terminals.path('T01')
        receipt = self.terminals.record(path)
        self.assertEqual('unknown', receipt['phase'])
        self.assert_code('TERMINAL_START_UNCONFIRMED', lambda: self.terminals.start('T01', autostart=True))
        self.api.processes.clear()
        with self.assertRaises(TradeError):
            self.terminals.stop('T01', mode='shutdown')
        self.assertEqual(receipt, self.terminals.record(path))
        self.assertEqual('review', check_terminal(self.terminals, 'T01', recover=True)['status'])

    def test_exposure_rejection_preserves_intent(self):
        self.running()
        before = self.desired()
        self.exposure = {'state':'exposure', 'positions':1, 'orders':0}
        for mode in ('persistent', 'temporary', 'shutdown'):
            self.assert_code('ACCOUNT_BUSY', lambda: self.terminals.stop('T01', mode=mode))
            self.assertEqual(before, self.desired())
        self.assertEqual([], self.api.stops)

    def test_cli_routes_policy_without_launching_on_switch(self):
        self.b.close()
        prefix = ['--backend','mt5','--home',str(self.home),'--bridge-config',str(self.config),'mt5','terminal']
        def factory(*args):
            return Bridge(*args, worker_factory=self.factory)
        with patch('linux_mt5.bridge.client.Bridge', side_effect=factory):
            for args in (['autostart','T01','on'], ['recovery','T01','off'], ['enabled','T01','show'],
                         ['start','T01','--autostart'], ['resume','T01'], ['stop','T01','--temporary']):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(0, main(prefix+args), out.getvalue())
                    self.assertTrue(json.loads(out.getvalue())['ok'])
        self.assertEqual(1, self.api.starts)


def stop_while_locked(home, config, entered, release, queue):
    class BlockedWorker(concurrency.InventoryWorker):
        def call(self, request, timeout=25):
            if request[2] == 'terminal_stop':
                entered.set()
                if not release.wait(10):
                    raise RuntimeError('release timeout')
            return super().call(request, timeout)
    bridge = Bridge(home, config, worker_factory=BlockedWorker)
    try:
        queue.put(Terminals(bridge).stop('PROP')['status'])
    except Exception as exc:
        queue.put(getattr(exc, 'code', str(exc)))
    finally:
        bridge.close()


class DesiredConcurrencyTests(unittest.TestCase):
    setUp = concurrency.StartupTests.setUp

    def child(self, target):
        ctx = multiprocessing.get_context('spawn')
        entered, release, queue = ctx.Event(), ctx.Event(), ctx.Queue()
        process = ctx.Process(target=target, args=(self.home,self.config,entered,release,queue))
        process.start()
        self.addCleanup(queue.close)
        def cleanup():
            release.set()
            if process.is_alive():
                process.terminate()
            process.join()
        self.addCleanup(cleanup)
        self.assertTrue(entered.wait(10))
        return process, release, queue

    def test_stop_serializes_watchdog_and_keeps_other_role_running(self):
        self.terminals.start('PROP')
        self.terminals.start('PERSONAL')
        process, release, queue = self.child(stop_while_locked)
        self.assertFalse(self.terminals.desired(self.terminals.path('PROP'))['desired_running'])
        self.assertTrue(self.terminals.desired(self.terminals.path('PERSONAL'))['desired_running'])
        with patch.dict('os.environ',LINUX_MT5_STARTUP_WAIT='0'):
            with self.assertRaises(TradeError) as error:
                check_terminal(self.terminals, 'PROP', recover=True)
        self.assertEqual('TERMINAL_BUSY', error.exception.code)
        with ready_terminal(self.terminals, 'PERSONAL', 0):
            pass
        release.set()
        self.assertEqual('stopped', queue.get(timeout=10))
        process.join(10)
        self.assertEqual(0, process.exitcode)
        self.assertEqual('manual_stop', check_terminal(self.terminals,'PROP',recover=True)['status'])
        self.assertEqual('1', (self.home/'prop.count').read_text())

    def test_resume_serializes_monitor_attachment(self):
        self.terminals.start('PROP')
        self.terminals.stop('PROP')
        process, release, queue = self.child(concurrency.child_blocked_start)
        with self.assertRaises(TradeError) as error:
            with ready_terminal(self.terminals,'PROP',0):
                self.fail('attachment before resume receipt')
        self.assertEqual('TERMINAL_BUSY', error.exception.code)
        release.set()
        self.assertEqual('ok', queue.get(timeout=10))
        process.join(10)
        self.assertEqual(0, process.exitcode)
        with ready_terminal(self.terminals,'PROP',0) as identity:
            self.assertEqual(102, identity['pid'])
