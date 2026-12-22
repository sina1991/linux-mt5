import contextlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from linux_mt5.cli import main
from linux_mt5.contracts import OrderIntent, TradeError
from linux_mt5.units.accounts import Accounts
from linux_mt5.units.data import Store
from linux_mt5.units.interface import snapshot
from linux_mt5.units.mt5 import MT5
from linux_mt5.units.pair import Pair
from linux_mt5.units.phase import Phase
from linux_mt5.units.risk import Risk


class PlatformTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.store = Store(self.home)
        self.accounts, self.mt5 = Accounts(self.store), MT5(self.store)
        for alias, login, terminal in (("PROP", "111111", "T01"), ("PERSONAL", "222222", "T02")):
            self.mt5.terminal("create", terminal)
            self.mt5.terminal("start", terminal)
            self.accounts.add(alias, login, "SIM")
            self.accounts.assign(alias, terminal)
            self.accounts.algo(alias, True)
        self.intent = OrderIntent("test-001", "PROP", "EURUSD", "buy", "0.10", "50", "100", "cash", time.time() + 90)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def code(self, expected, fn):
        with self.assertRaises(TradeError) as raised:
            fn()
        self.assertEqual(expected, raised.exception.code)

    def test_fill_routes_to_correct_account(self):
        result = self.mt5.execute(self.intent)
        self.assertEqual("filled", result["status"])
        self.assertEqual([], self.mt5.positions("PERSONAL"))
        self.assertEqual("PROP", self.mt5.positions()[0]["account"])

    def test_replay_survives_restart(self):
        first = self.mt5.execute(self.intent)
        self.store.close()
        self.store = Store(self.home)
        replay = MT5(self.store).execute(self.intent)
        self.assertTrue(replay["replayed"])
        self.assertEqual(first["ticket"], replay["ticket"])
        self.assertEqual(1, len(MT5(self.store).positions()))

    def test_payload_change_is_conflict(self):
        self.mt5.execute(self.intent)
        self.code("REQUEST_CONFLICT", lambda: self.mt5.execute(replace(self.intent, tp="101")))

    def test_expired_replay_returns_original_receipt(self):
        self.mt5.execute(self.intent)
        with __import__('unittest.mock', fromlist=['patch']).patch('time.time', return_value=self.intent.expires_at + 1):
            self.assertTrue(self.mt5.execute(self.intent)["replayed"])

    def test_expired_new_request_blocked(self):
        self.code("EXPIRED", lambda: self.mt5.execute(replace(self.intent, expires_at=time.time() - 1)))

    def test_dry_run_leaves_no_receipt_position_or_event(self):
        before = len(self.store.events())
        self.assertFalse(self.mt5.execute(self.intent, dry_run=True)["submitted"])
        self.assertEqual([], self.mt5.positions())
        self.assertEqual(0, self.store.db.execute("SELECT count(*) FROM requests").fetchone()[0])
        self.assertEqual(before, len(self.store.events()))

    def test_all_bracket_units(self):
        risk = Risk(self.store)
        account = self.accounts.get("PROP")
        results = [risk.evaluate(i, account) for i in (
            self.intent,
            replace(self.intent, unit="price", sl="1.09500", tp="1.11000"),
            replace(self.intent, unit="distance", sl="0.00500", tp="0.01000"))]
        self.assertEqual(1, len({r["sl_price"] for r in results}))
        self.assertEqual(1, len({r["tp_price"] for r in results}))
        self.assertEqual("50.00000", results[0]["estimated_loss"])

    def test_sell_bracket_correct_side(self):
        result = Risk(self.store).evaluate(replace(self.intent, side="sell"), self.accounts.get("PROP"))
        self.assertGreater(float(result["sl_price"]), float(result["entry"]))
        self.assertLess(float(result["tp_price"]), float(result["entry"]))

    def test_wrong_side_and_tick_grid(self):
        self.code("BRACKET_SIDE", lambda: self.mt5.execute(replace(self.intent, unit="price", sl="1.2", tp="1.3")))
        self.code("PRICE_GRID", lambda: self.mt5.execute(replace(self.intent, sl="50.001")))

    def test_risk_cannot_be_bypassed_by_executor(self):
        self.code("RISK_LIMIT", lambda: self.mt5.execute(replace(self.intent, sl="300")))
        self.assertEqual([], self.mt5.positions())

    def test_bad_numeric_values(self):
        for value in ("NaN", "Infinity", "-1", "0", "oops"):
            self.code("INVALID_NUMBER", lambda: self.mt5.execute(replace(self.intent, volume=value)))

    def test_volume_grid(self):
        self.code("VOLUME_LIMIT", lambda: self.mt5.execute(replace(self.intent, volume="0.015")))

    def test_offline_and_algo(self):
        self.accounts.algo("PROP", False)
        self.code("ALGO_DISABLED", lambda: self.mt5.execute(self.intent))
        self.mt5.terminal("stop", "T01")
        self.code("TERMINAL_OFFLINE", lambda: self.mt5.execute(self.intent))

    def test_identity_and_assignment_exclusive(self):
        self.code("TERMINAL_ASSIGNED", lambda: self.accounts.assign("PROP", "T02"))
        self.code("SIM_ONLY", lambda: self.accounts.add("REAL", "12345", "RealBroker"))
        self.code("ACCOUNT_EXISTS", lambda: self.accounts.add("COPY", "111111", "SIM"))

    def test_open_position_blocks_remapping_and_terminal_stop(self):
        self.mt5.execute(self.intent)
        self.code("ACCOUNT_BUSY", lambda: self.accounts.unassign("PROP"))
        self.code("ACCOUNT_BUSY", lambda: self.accounts.remove("PROP"))
        self.code("ACCOUNT_BUSY", lambda: self.mt5.terminal("stop", "T01"))

    def test_reject_is_durable(self):
        self.assertEqual("rejected", self.mt5.execute(self.intent, fault="reject")["status"])
        self.assertTrue(self.mt5.execute(self.intent, fault="reject")["replayed"])
        self.assertEqual([], self.mt5.positions())

    def test_unknown_does_not_resend(self):
        for fault in ("timeout", "lost-response"):
            intent = replace(self.intent, request_id=fault)
            # lost-response opens a position while timeout does not.
            result = self.mt5.execute(intent, fault=fault)
            self.assertEqual("unknown", result["status"])
            self.assertFalse(result["retry_allowed"])
            self.assertTrue(self.mt5.execute(intent, fault=fault)["replayed"])
            self.assertFalse(self.mt5.reconcile(fault)["resend"])
        self.assertEqual(1, len(self.mt5.positions()))

    def test_partial_fill_remains_visible_without_top_up(self):
        result = self.mt5.execute(self.intent, fault="partial")
        self.assertEqual("partial", result["status"])
        self.assertEqual("0.05", self.mt5.positions()[0]["volume"])
        self.mt5.execute(self.intent, fault="partial")
        self.assertEqual(1, len(self.mt5.positions()))

    def test_close_checks_account_and_works_with_algo_disabled(self):
        ticket = self.mt5.execute(self.intent)["ticket"]
        self.code("POSITION_NOT_FOUND", lambda: self.mt5.close_position("PERSONAL", ticket, "wrong-close"))
        self.accounts.algo("PROP", False)
        result = self.mt5.close_position("PROP", ticket, "close-001")
        self.assertEqual("closed", result["status"])
        self.assertTrue(self.mt5.close_position("PROP", ticket, "close-001")["replayed"])
        self.assertEqual([], self.mt5.positions())

    def test_pair_opposite_order_and_close(self):
        pair = Pair(self.store)
        result = pair.run(self.intent, "PERSONAL")
        self.assertEqual("paired", result["status"])
        self.assertEqual(["buy", "sell"], [p["side"] for p in (self.mt5.positions("PROP")[0], self.mt5.positions("PERSONAL")[0])])
        self.assertTrue(pair.run(self.intent, "PERSONAL")["replayed"])
        self.assertEqual("completed", pair.close(self.intent.request_id)["status"])
        self.assertEqual([], self.mt5.positions())

    def test_pair_preflights_both_accounts(self):
        self.accounts.algo("PERSONAL", False)
        self.code("ALGO_DISABLED", lambda: Pair(self.store).run(self.intent, "PERSONAL"))
        self.assertEqual([], self.mt5.positions())

    def test_pair_second_leg_rejected_keeps_prop_and_locks_assignment(self):
        pair = Pair(self.store)
        result = pair.run(self.intent, "PERSONAL", fault="reject")
        self.assertEqual("review", result["status"])
        self.assertEqual(1, len(self.mt5.positions("PROP")))
        self.assertEqual([], self.mt5.positions("PERSONAL"))
        self.code("ACCOUNT_RESERVED", lambda: self.accounts.unassign("PERSONAL"))
        self.assertEqual("completed", pair.close(self.intent.request_id)["status"])

    def test_pair_unknown_does_not_become_completed_without_evidence(self):
        pair = Pair(self.store)
        pair.run(self.intent, "PERSONAL", fault="timeout")
        self.assertEqual("review", pair.close(self.intent.request_id)["status"])
        self.code("ACCOUNT_RESERVED", lambda: self.mt5.execute(replace(self.intent, account_id="PERSONAL", request_id="outside-pair")))

    def test_interrupted_pair_never_replays(self):
        pair = Pair(self.store)
        state = pair.run(self.intent, "PERSONAL")
        state["status"] = "opening"
        self.store.set_state("pair:" + self.intent.request_id, state)
        self.assertEqual("review", pair.run(self.intent, "PERSONAL")["status"])
        self.assertEqual(2, len(self.mt5.positions()))

    def test_interrupted_pair_close_retains_review_without_leg_evidence(self):
        pair = Pair(self.store)
        state = pair.run(self.intent, "PERSONAL")
        state["status"] = "review"
        state.pop("personal_result")
        self.store.set_state("pair:" + self.intent.request_id, state)
        self.assertEqual("review", pair.close(self.intent.request_id)["status"])

    def test_pair_dry_run_and_conflicting_replay(self):
        pair = Pair(self.store)
        self.assertFalse(pair.run(self.intent, "PERSONAL", dry_run=True)["submitted"])
        self.assertIsNone(self.store.state("pair:" + self.intent.request_id))
        self.assertEqual([], self.mt5.positions())
        pair.run(self.intent, "PERSONAL")
        self.code("REQUEST_CONFLICT", lambda: pair.run(replace(self.intent, volume=".2"), "PERSONAL"))

    def test_cli_legacy_assignment_and_algo(self):
        self.accounts.unassign("PERSONAL")
        for args in (["-mt5", "-terminal", "-assign", "T02", "-account", "PERSONAL"],
                     ["-mt5", "-account", "PERSONAL", "-algo", "enable"],
                     ["-mt5", "-terminal", "-list"]):
            with contextlib.redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(0, main(["--home", str(self.home)] + args))
            self.assertTrue(json.loads(stream.getvalue())["ok"])

    def test_phase_persistence_and_transitions(self):
        phase = Phase(self.store)
        self.assertEqual("active", phase.change(1, "start")["status"])
        self.code("PHASE_BUSY", lambda: phase.change(2, "start"))
        phase.change(1, "stop")
        self.assertEqual("stopped", Phase(self.store).status(1)["status"])
        self.assertEqual("active", phase.change(1, "resume")["status"])
        self.code("PHASE_TRANSITION", lambda: phase.change(1, "start"))

    def test_guard_and_dashboard_are_explicit_simulations(self):
        self.assertTrue(Risk(self.store).guard("PERSONAL", "-65", "65")["close_required"])
        self.assertFalse(Risk(self.store).guard("PERSONAL", "-64", "65")["close_required"])
        self.assertFalse(snapshot(self.store)["web_ui_available"])

    def test_two_connections_deduplicate_concurrent_execution(self):
        def execute(_):
            store = Store(self.home)
            try:
                return MT5(store).execute(self.intent)
            finally:
                store.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(execute, range(2)))
        self.assertEqual(1, sum(bool(r.get("replayed")) for r in results))
        self.assertEqual(1, len(self.mt5.positions()))

    def test_cli_legacy_and_json_errors(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            code = main(["--home", str(self.home), "-mt5", "-account", "PROP", "-entry", "buy",
                         "-volume", ".1", "-sl", "50", "-tp", "100", "-unit", "cash", "--request-id", "legacy-001"])
        self.assertEqual(0, code)
        self.assertEqual("filled", json.loads(stream.getvalue())["data"]["status"])
        with contextlib.redirect_stdout(io.StringIO()) as stream:
            code = main(["--backend", "invalid", "mt5", "health"])
        self.assertEqual(2, code)
        self.assertEqual("BACKEND_UNAVAILABLE", json.loads(stream.getvalue())["error"]["code"])

    def test_cli_eight_units_run_in_separate_processes(self):
        for unit in ("account", "mt5", "strategy", "risk", "phase", "pair", "data", "dashboard"):
            p = subprocess.run([sys.executable, "-m", "linux_mt5", "--home", str(self.home), unit, "health"], capture_output=True, text=True)
            self.assertEqual(0, p.returncode, p.stderr)
            self.assertEqual(unit, json.loads(p.stdout)["data"]["unit"])

    def test_cli_retry_without_explicit_expiry(self):
        args = ["--home", str(self.home), "mt5", "entry", "--account", "PROP", "--side", "buy", "--volume", ".1",
                "--sl", "50", "--tp", "100", "--unit", "cash", "--request-id", "cli-retry"]
        for repeat in (False, True):
            with contextlib.redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(0, main(args))
            self.assertEqual(repeat, bool(json.loads(stream.getvalue())["data"].get("replayed")))

    def test_cli_validation_errors_are_json(self):
        cases = [["account", "add", "X"], ["-mt5", "-account", "PROP"],
                 ["mt5", "entry", "--account", "PROP"], ["data", "events", "--limit", "-1"]]
        for args in cases:
            with contextlib.redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(2, main(["--home", str(self.home)] + args))
            self.assertFalse(json.loads(stream.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()
