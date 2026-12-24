"""Price-driven three-phase simulation, execution faults and recovery regression."""
import json
from pathlib import Path
import tempfile
import unittest

from linux_mt5.contracts import TradeError
from linux_mt5.units.simulation import dispatch

DAY = "2026-12-24"
MARKET = {"tick_size": "0.00001", "contract_size": "100000", "spread_ticks": 2,
          "slippage_ticks": 1, "commission_per_lot": "0", "swap_per_lot_per_day": "0"}


def config(phase=1):
    return {"schema_version": "1.0", "run_id": "phase-" + str(phase), "profile": "five-pairs",
            "day": DAY, "base_balance": "6000", "personal_base": "200",
            "currency": "USD", "symbol": "EURUSD",
            "prop": {"volume": "0.80", "stop_cash": "120", "minimum": "0.01",
                     "step": "0.01", "maximum": "100"},
            "personal": {"volume": "0.10", "minimum": "0.01", "step": "0.01", "maximum": "100"}}


def approve(phase=1):
    return {"type": "approve", "phase": phase, "config": config(phase),
            "accounts": {"prop": "PROP" + str(phase), "personal": "PERSONAL" + str(phase)},
            "daily_pairs": 5}


def pair(pair_id="pair-1", **changes):
    value = {"type": "pair", "pair_id": pair_id, "day": DAY, "entry_price": "1.10000",
             "side": "buy", "bars": [{"open": "1.10000", "high": "1.20000",
                                      "low": "1.10000", "close": "1.20000"}],
             "modes": {"prop": False, "personal": False}}
    value.update(changes)
    return value


def scenario(events):
    return {"schema_version": "2.0", "market": dict(MARKET), "events": events}


class PriceSimulationTests(unittest.TestCase):
    def run_scenario(self, events):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        dispatch(home.name, "price-run", "create", scenario(events))
        return home.name

    def test_three_phase_price_replay_and_exports(self):
        events = [approve(1), pair("one"), approve(2), pair("two"),
                  approve(3), pair("three")]
        home = self.run_scenario(events)
        state = dispatch(home, "price-run", "run")
        self.assertEqual("completed", state["status"])
        self.assertEqual(["6480.00", "6300.00", "6360.00"],
                         [phase["prop_balance"] for phase in state["phases"]])
        report = dispatch(home, "price-run", "report")
        self.assertEqual("price-driven-candle-replay", report["scope"])
        self.assertFalse(report["execution"])
        self.assertFalse(report["broker_verified"])
        self.assertEqual(3, len(report["phases"]))
        csv_text = dispatch(home, "price-run", "export-csv")["csv"]
        self.assertEqual(7, len(csv_text.splitlines()))
        self.assertIn("1.10603", csv_text)

    def test_all_four_independent_dry_run_modes(self):
        for prop_mode in (False, True):
            for personal_mode in (False, True):
                with self.subTest(prop=prop_mode, personal=personal_mode):
                    event = pair("modes", modes={"prop": prop_mode, "personal": personal_mode})
                    home = self.run_scenario([approve(), event])
                    state = dispatch(home, "price-run", "run")
                    legs = state["history"][0]["legs"]
                    self.assertEqual(["dry-run" if prop_mode else "simulated-submit",
                                      "dry-run" if personal_mode else "simulated-submit"],
                                     [leg["mode"] for leg in legs])
                    self.assertTrue(all(not leg["submitted"] for leg in legs))
                    self.assertFalse(state.get("execution", False))

    def test_stop_first_and_adverse_slippage(self):
        event = pair("stop-first", bars=[{"open": "1.10000", "high": "1.20000",
                                          "low": "1.09000", "close": "1.11000"}])
        home = self.run_scenario([approve(), event])
        state = dispatch(home, "price-run", "run")
        self.assertEqual(["stop", "stop"], [leg["exit_reason"] for leg in state["history"][0]["legs"]])
        prop = state["history"][0]["legs"][0]
        self.assertLess(float(prop["exit_price"]), float(prop["stop_price"]))
        self.assertEqual("1.10003", prop["entry_price"])

    def test_partial_fill_is_accounted_without_resubmission(self):
        event = pair("partial", execution={"prop": {"status": "partial", "filled_ratio": "0.5"}})
        home = self.run_scenario([approve(), event])
        state = dispatch(home, "price-run", "run")
        leg = state["history"][0]["legs"][0]
        self.assertEqual("partial", leg["execution_status"])
        self.assertEqual("0.4", leg["filled_volume"])
        self.assertEqual("0.4", leg["unfilled_volume"])
        self.assertEqual(1, leg["attempts"])
        self.assertEqual("review", state["status"])
        self.assertEqual("PARTIAL_EXECUTION_REQUIRES_RECONCILIATION", state["stop_reason"])
        self.assertEqual(0, state["phases"][0]["count"])
        self.assertEqual(state, dispatch(home, "price-run", "run"))

    def test_unknown_execution_recovers_only_from_receipt(self):
        event = pair("unknown", execution={"prop": {"status": "unknown"}},
                     recovery={"prop": {"receipt_id": "receipt-1", "status": "filled"}})
        home = self.run_scenario([approve(), event])
        state = dispatch(home, "price-run", "run")
        leg = state["history"][0]["legs"][0]
        self.assertTrue(leg["recovered"])
        self.assertEqual(1, leg["attempts"])
        self.assertEqual("filled", leg["execution_status"])

    def test_unknown_without_receipt_latches_review_and_never_replays(self):
        event = pair("unknown", execution={"prop": {"status": "unknown"}})
        home = self.run_scenario([approve(), event, pair("must-not-run")])
        state = dispatch(home, "price-run", "run")
        self.assertEqual("review", state["status"])
        self.assertEqual("UNKNOWN_EXECUTION_NO_RECEIPT", state["stop_reason"])
        self.assertEqual(2, state["cursor"])
        self.assertEqual(1, len(state["history"]))
        self.assertEqual(state, dispatch(home, "price-run", "run"))

    def test_asymmetric_rejection_latches_review(self):
        event = pair("asymmetric", execution={"personal": {"status": "rejected"}})
        home = self.run_scenario([approve(), event, pair("not-run")])
        state = dispatch(home, "price-run", "run")
        self.assertEqual("review", state["status"])
        self.assertEqual("ASYMMETRIC_REJECTION", state["stop_reason"])
        self.assertEqual(2, state["cursor"])

    def test_both_rejected_do_not_change_balances_or_count(self):
        event = pair("reject", execution={"prop": {"status": "rejected"},
                                          "personal": {"status": "rejected"}})
        home = self.run_scenario([approve(), event, pair("filled")])
        state = dispatch(home, "price-run", "run")
        self.assertEqual("closed", state["history"][1]["status"])
        self.assertEqual(1, state["phases"][0]["count"])
        self.assertEqual("6480.00", state["phases"][0]["prop_balance"])

    def test_step_restart_equivalence(self):
        events = [approve(1), pair("one"), approve(2), pair("two"), approve(3), pair("three")]
        home = self.run_scenario(events)
        dispatch(home, "price-run", "step")
        after_restart = dispatch(home, "price-run", "step")
        self.assertEqual(2, after_restart["cursor"])
        final = dispatch(home, "price-run", "run")
        self.assertEqual("completed", final["status"])
        self.assertEqual(final, dispatch(home, "price-run", "run"))


    def test_commission_swap_and_end_of_data_mark(self):
        market = dict(MARKET, commission_per_lot="5", swap_per_lot_per_day="-2")
        event = pair("carry", bars=[{"open":"1.10000","high":"1.10100",
                                     "low":"1.09900","close":"1.10050"}],
                     holding_days=2)
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        dispatch(home.name, "carry", "create",
                 {"schema_version":"2.0", "market":market, "events":[approve(), event]})
        state = dispatch(home.name, "carry", "run")
        legs = state["history"][0]["legs"]
        self.assertEqual("data_end_mark", legs[0]["exit_reason"])
        self.assertEqual("-4.00", legs[0]["commission"])
        self.assertEqual("-3.20", legs[0]["swap"])
        self.assertEqual("data_end_mark", legs[1]["exit_reason"])
        self.assertEqual("-0.50", legs[1]["commission"])
        self.assertEqual("-0.40", legs[1]["swap"])

    def test_unknown_at_end_remains_review_not_exhausted(self):
        event = pair("unknown-last", execution={"prop":{"status":"unknown"}})
        home = self.run_scenario([approve(), event])
        state = dispatch(home, "price-run", "run")
        self.assertEqual("review", state["status"])
        self.assertEqual("UNKNOWN_EXECUTION_NO_RECEIPT", state["stop_reason"])

    def test_requires_explicit_approval_and_valid_mode_matrix(self):
        with tempfile.TemporaryDirectory() as home:
            with self.assertRaises(TradeError):
                dispatch(home, "bad", "create", scenario([pair()]))
        malformed = pair(modes={"prop": True})
        home = self.run_scenario([approve(), malformed])
        with self.assertRaises(TradeError):
            dispatch(home, "price-run", "step")
            dispatch(home, "price-run", "step")


if __name__ == "__main__":
    unittest.main()
