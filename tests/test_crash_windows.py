"""Hard process exits against temporary SQLite and an in-memory fake broker."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import nullcontext
from unittest.mock import patch

import test_chain
from linux_mt5.contracts import TradeError
from linux_mt5.units.lane import Lane
from linux_mt5.units.reservations import check_reservation


def fixture(home):
    case = test_chain.ChainTests()
    with patch.object(tempfile, 'TemporaryDirectory', return_value=nullcontext(str(home))):
        case.setUp()
    return case


def crash(home, stage):
    case = fixture(home)
    if stage == 'reservation':
        original = Lane.entry

        def entry(self, order, pair_id, dry_run, fault):
            if not dry_run:
                os._exit(70)
            return original(self, order, pair_id, dry_run, fault)
        Lane.entry = entry
    else:
        both = threading.Barrier(2, timeout=8)
        class Interrupted(case.bridge.worker_factory):
            def call(self, request, timeout=25):
                op = request[2]
                if op in ('open', 'close'):
                    with (home/'sends').open('a') as log:
                        log.write(op+' '+request[1]['login']+'\n')
                    if stage == 'close' and op == 'close':
                        both.wait()
                    if stage == 'second' and op == 'open':
                        both.wait()
                        os._exit(70)
                    if op == stage:
                        os._exit(70)
                return super().call(request, timeout)
        for lane in case.lanes:
            lane.factory = Interrupted
    pair = case.step()
    if stage == 'close':
        case.chain.unit.reconcile(pair['request_id'], lanes=case.lanes, close=True)
    raise AssertionError('Crash point not reached')


class CrashWindows(unittest.TestCase):
    def exercise(self, stage):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        child = subprocess.run([sys.executable, __file__, str(home), stage], timeout=20)
        self.assertEqual(child.returncode, 70)
        case = fixture(home)
        self.addCleanup(case.doCleanups)
        db = case.bridge.store.db
        key = case.chain.state()['pending']
        self.assertTrue(key)
        self.assertEqual('ok', db.execute('pragma integrity_check').fetchone()[0])
        if stage == 'reservation':
            self.assertEqual(0, db.execute('select count(*) from broker_jobs').fetchone()[0])
            self.assertFalse((home/'sends').exists())
        else:
            self.assertIn('open' if stage == 'second' else stage, (home/'sends').read_text())
            self.assertTrue(db.execute("select 1 from broker_requests where id like ? and result like '%reserved_before_send%'",
                                       ('entry:%' if stage != 'close' else 'close:%',)).fetchone())
        for _ in range(2):
            self.assertEqual('review', case.step()['status'])
            self.assertEqual(key, case.chain.state()['pending'])
            for account in ('P', 'S'):
                with self.assertRaises(TradeError) as error:
                    check_reservation(case.bridge.store, account, 'different')
                self.assertEqual('ACCOUNT_RESERVED', error.exception.code)
        self.assertFalse([op for _, op in case.operations if op in ('open','close')])

    def test_committed_reservation(self):
        self.exercise('reservation')

    def test_committed_transport_before_open_reply(self):
        self.exercise('open')

    def test_both_entries_before_replies(self):
        self.exercise('second')

    def test_committed_transport_before_close_reply(self):
        self.exercise('close')


if __name__ == '__main__':
    crash(Path(sys.argv[1]), sys.argv[2])
