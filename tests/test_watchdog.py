"""One-terminal recovery with fake Windows inventory and real persistent SQLite."""
import unittest
from unittest.mock import patch
import test_terminal_lifecycle as fixtures
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.terminals import Terminals
from linux_mt5.bridge.watchdog import check_terminal
from linux_mt5.contracts import TradeError


class WatchdogTests(unittest.TestCase):
    setUp = fixtures.LifecycleTests.setUp
    tearDown = fixtures.LifecycleTests.tearDown

    def inspect(self, recover=True):
        return check_terminal(self.terminals,'T01',recover=recover)['status']

    def test_explicit_recovery_only(self):
        self.assertEqual('unmanaged',self.inspect())
        self.terminals.start('T01')
        self.assertEqual('healthy',self.inspect())
        self.api.processes.clear()
        self.assertEqual('missing',self.inspect(False))
        self.assertEqual(1,self.api.starts)
        self.assertEqual('recovered',self.inspect())
        self.assertEqual('healthy',self.inspect())
        self.assertEqual(2,self.api.starts)
        self.assertEqual({'terminal_status','terminal_start'},set(self.operations))

    def test_stop_after_crash_is_sticky(self):
        self.terminals.start('T01')
        self.api.processes.clear()
        self.terminals.stop('T01')
        self.assertEqual('manual_stop',self.inspect())
        self.assertEqual(1,self.api.starts)

    def test_replacement_and_duplicates(self):
        self.terminals.start('T01')
        self.api.processes[0]['created']='123'
        self.assertEqual('review',self.inspect())
        self.api.processes *= 2
        self.assertEqual('review',self.inspect())
        self.assertFalse(self.api.stops)

    def test_lost_start_response(self):
        self.terminals.start('T01')
        self.api.processes.clear()
        self.fail_start_after=True
        with self.assertRaises(TradeError):
            self.inspect()
        self.api.processes.clear()
        self.assertEqual('review',self.inspect())
        self.assertEqual(2,self.api.starts)

    def test_budget_survives_reopen(self):
        self.terminals.start('T01')
        with patch('linux_mt5.bridge.watchdog.time') as clock:
            for now, expected in [(100,'recovered'),(110,'rate_limited'),(131,'recovered'),
                                  (162,'recovered'),(200,'rate_limited'),(401,'recovered')]:
                self.b.close()
                self.b=Bridge(self.home,self.config,worker_factory=self.factory)
                self.terminals=Terminals(self.b)
                self.api.processes.clear()
                clock.monotonic.return_value=now
                clock.time.return_value=1000000-now*1000  # wall jumps must not reset budget
                self.assertEqual(expected,self.inspect())

    def test_legacy_recovery_budget_migrates_conservatively(self):
        self.terminals.start('T01')
        self.api.processes.clear()
        from linux_mt5.bridge.settings import terminal_key
        key = 'watchdog:'+terminal_key(self.terminals.path('T01'))
        with self.b.store.transaction():
            self.b.store.set_state(key,dict(attempts=[1,2,3]))
        with patch('linux_mt5.bridge.watchdog.time') as clock:
            clock.monotonic.return_value=100
            clock.time.return_value=10000
            self.assertEqual('rate_limited',self.inspect())
            self.assertEqual([100,100,100],self.b.store.state(key)['monotonic_attempts'])
            clock.monotonic.return_value=401
            clock.time.return_value=1
            self.assertEqual('recovered',self.inspect())

    def test_other_executor_owns_lock(self):
        other=Bridge(self.home,self.config,worker_factory=self.factory)
        self.addCleanup(other.close)
        with other.terminal_lock('executor:'+self.terminals.path('T01')):
            with self.assertRaises(TradeError) as error:
                self.inspect()
            self.assertEqual('TERMINAL_BUSY',error.exception.code)
            self.assertFalse(self.operations)
