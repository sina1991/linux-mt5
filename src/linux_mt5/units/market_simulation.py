"""Deterministic candle-driven three-phase simulation; no broker or order I/O."""
import csv
import io
from copy import deepcopy
from decimal import Decimal, ROUND_CEILING, ROUND_DOWN
from ..contracts import identifier, require
from . import phase_policy as policy

MODEL = "price-driven-v2"
ROLES = ("prop", "personal")
TERMINAL = ("failed", "ended", "exhausted", "completed", "stopped",
            "scenario_exhausted", "review")


def _decimal(value, field, *, minimum=None):
    require(isinstance(value, str), "SIMULATION_INPUT", field + " must be a decimal string.")
    number = Decimal(value)
    require(number.is_finite(), "SIMULATION_INPUT", field + " must be finite.")
    if minimum is not None:
        require(number >= minimum, "SIMULATION_INPUT", field + " is below its minimum.")
    return number


def _market(value):
    required = {"tick_size", "contract_size", "spread_ticks", "slippage_ticks",
                "commission_per_lot", "swap_per_lot_per_day"}
    require(isinstance(value, dict) and set(value) == required,
            "SIMULATION_INPUT", "Market settings must declare tick, contract, spread, slippage, commission and swap.")
    tick = _decimal(value["tick_size"], "tick_size", minimum=Decimal("0.00000001"))
    contract = _decimal(value["contract_size"], "contract_size", minimum=Decimal("0.00000001"))
    commission = _decimal(value["commission_per_lot"], "commission_per_lot", minimum=Decimal("0"))
    swap = _decimal(value["swap_per_lot_per_day"], "swap_per_lot_per_day")
    spread, slippage = value["spread_ticks"], value["slippage_ticks"]
    require(type(spread) is int and spread >= 0 and type(slippage) is int and slippage >= 0,
            "SIMULATION_INPUT", "Spread and slippage must be nonnegative integer ticks.")
    return {"tick_size": str(tick), "contract_size": str(contract), "spread_ticks": spread,
            "slippage_ticks": slippage, "commission_per_lot": str(commission),
            "swap_per_lot_per_day": str(swap)}


def initial(scenario):
    require(isinstance(scenario, dict) and set(scenario) == {"schema_version", "market", "events"}
            and scenario["schema_version"] == "2.0" and isinstance(scenario["events"], list)
            and scenario["events"], "SIMULATION_INPUT", "Price simulation requires schema 2.0 and nonempty events.")
    require(all(isinstance(e, dict) and e.get("type") in ("approve", "pair", "day", "halt")
                for e in scenario["events"]), "SIMULATION_INPUT", "Unknown price simulation event.")
    require(scenario["events"][0]["type"] == "approve",
            "SIMULATION_INPUT", "First event must explicitly approve phase 1.")
    return {"model": MODEL, "market": _market(scenario["market"]), "cursor": 0, "status": "ready",
            "phases": [], "history": [], "paused": False, "stop_reason": None}


def _snapshot(phase):
    return {"prop_balance": phase["prop_balance"], "prop_equity": phase["prop_balance"],
            "personal_balance": phase["personal_balance"], "phase_pnl": phase["phase_pnl"],
            "day_pnl": phase["day_pnl"], "count": phase["count"], "losses": phase["losses"]}


def _approve(state, event):
    require(set(event) == {"type", "phase", "config", "accounts", "daily_pairs"},
            "SIMULATION_INPUT", "Approval requires phase, config, synthetic accounts and daily_pairs.")
    phases = state["phases"]
    current = phases[-1] if phases else None
    require(type(event["phase"]) is int and event["phase"] == len(phases) + 1
            and event["phase"] <= 3 and (not current or current["status"] == "passed"),
            "SIMULATION_TRANSITION", "Approve only the next phase after the prior phase passes.")
    accounts = event["accounts"]
    require(isinstance(accounts, dict) and set(accounts) == set(ROLES),
            "SIMULATION_INPUT", "Supply PROP and PERSONAL synthetic account IDs.")
    ids = [identifier(accounts[role]) for role in ROLES]
    used = {account for phase in phases for account in phase["accounts"].values()}
    require(len(set(ids)) == 2 and not used.intersection(ids),
            "SIMULATION_IDENTITY", "Each phase requires new distinct synthetic account IDs.")
    config = policy.normalize(event["phase"], event["config"])
    require(all(p["config"]["run_id"] != config["run_id"] for p in phases),
            "SIMULATION_IDENTITY", "Use a new run_id for every phase.")
    daily_pairs = event["daily_pairs"]
    require(type(daily_pairs) is int and daily_pairs > 0,
            "SIMULATION_INPUT", "daily_pairs must be a positive integer.")
    phases.append({"config": config, "accounts": accounts, "daily_pairs": daily_pairs,
                   "day": config["day"], "status": "active", "reason": None, "count": 0,
                   "daily_count": 0, "losses": 0, "prop_balance": config["base_balance"],
                   "personal_balance": config["personal_base"], "phase_pnl": "0.00",
                   "day_pnl": "0.00",
                   "peaks": {"prop": config["base_balance"], "personal": config["personal_base"]},
                   "drawdowns": {"prop": "0.00", "personal": "0.00"}})
    state.update(status="active", stop_reason=None)


def _fill_state(event, role):
    execution = event.get("execution", {})
    require(isinstance(execution, dict) and set(execution) <= set(ROLES),
            "SIMULATION_INPUT", "Execution outcomes may name only PROP and PERSONAL.")
    outcome = execution.get(role, {"status": "filled"})
    require(isinstance(outcome, dict) and outcome.get("status") in
            ("filled", "partial", "unknown", "rejected"),
            "SIMULATION_INPUT", "Execution status must be filled, partial, unknown or rejected.")
    status = outcome["status"]
    if status == "partial":
        require(set(outcome) == {"status", "filled_ratio"},
                "SIMULATION_INPUT", "Partial execution needs one explicit filled_ratio.")
        ratio = _decimal(outcome["filled_ratio"], "filled_ratio", minimum=Decimal("0.00000001"))
        require(ratio < 1, "SIMULATION_INPUT", "A partial fill ratio must be less than one.")
        outcome = dict(outcome, filled_ratio=str(ratio))
    else:
        require(set(outcome) == {"status"}, "SIMULATION_INPUT", "Unexpected execution outcome fields.")
    recovered = False
    if status == "unknown":
        recovery = event.get("recovery", {})
        require(isinstance(recovery, dict) and set(recovery) <= set(ROLES),
                "SIMULATION_INPUT", "Recovery evidence may name only PROP and PERSONAL.")
        receipt = recovery.get(role)
        if receipt is None:
            return {"status": "unknown", "recovered": False, "attempts": 1, "filled_ratio": "0"}
        require(isinstance(receipt, dict) and receipt.get("status") in ("filled", "partial", "rejected")
                and "receipt_id" in receipt, "SIMULATION_INPUT", "Recovery requires a durable synthetic receipt.")
        identifier(receipt["receipt_id"])
        status = receipt["status"]
        if status == "partial":
            require(set(receipt) == {"receipt_id", "status", "filled_ratio"},
                    "SIMULATION_INPUT", "Partial recovery needs a fill ratio.")
            ratio = _decimal(receipt["filled_ratio"], "recovery.filled_ratio",
                             minimum=Decimal("0.00000001"))
            require(ratio < 1, "SIMULATION_INPUT", "Recovered partial ratio must be less than one.")
        else:
            require(set(receipt) == {"receipt_id", "status"},
                    "SIMULATION_INPUT", "Unexpected recovery receipt fields.")
            ratio = Decimal("1") if status == "filled" else Decimal("0")
        recovered = True
        outcome = {"status": status, "filled_ratio": str(ratio), "receipt_id": receipt["receipt_id"]}
    else:
        ratio = Decimal(outcome.get("filled_ratio", "1")) if status in ("filled", "partial") else Decimal("0")
    return {"status": status, "recovered": recovered, "attempts": 1, "filled_ratio": str(ratio)}


def _bars(value):
    require(isinstance(value, list) and value, "SIMULATION_INPUT", "Provide at least one post-entry OHLC candle.")
    result = []
    for candle in value:
        require(isinstance(candle, dict) and set(candle) == {"open", "high", "low", "close"},
                "SIMULATION_INPUT", "Every candle must contain open, high, low and close.")
        row = {key: _decimal(candle[key], "candle." + key, minimum=Decimal("0.00000001"))
               for key in ("open", "high", "low", "close")}
        require(row["high"] >= max(row["open"], row["close"], row["low"])
                and row["low"] <= min(row["open"], row["close"]),
                "SIMULATION_INPUT", "Invalid OHLC candle range.")
        result.append({key: str(amount) for key, amount in row.items()})
    return result


def _format_decimal(value):
    return format(value.normalize(), "f")


def _ticks(distance, volume, market, rounding):
    tick = Decimal(market["tick_size"])
    units = (distance / (volume * Decimal(market["contract_size"]) * tick)).to_integral_value(rounding=rounding)
    return max(1, int(units))


def _leg(role, phase, quote, market, event, fill):
    config = phase["config"]
    requested = Decimal(quote[role]["volume"])
    spec = config[role]
    ratio = Decimal(fill["filled_ratio"])
    step = Decimal(spec["step"])
    volume = (requested * ratio / step).to_integral_value(rounding=ROUND_DOWN) * step
    if fill["status"] in ("filled", "partial"):
        require(volume >= Decimal(spec["minimum"]) if ratio > 0 else True,
                "SIMULATION_FILL", role + " fill is below the broker volume minimum.")
        require(volume <= requested, "SIMULATION_FILL", "Fill exceeds the requested volume.")
    else:
        volume = Decimal("0")
    side = event["side"] if role == "prop" else ("sell" if event["side"] == "buy" else "buy")
    tick = Decimal(market["tick_size"])
    spread = Decimal(market["spread_ticks"]) * tick
    slippage = Decimal(market["slippage_ticks"]) * tick
    bid_entry = Decimal(event["entry_price"])
    entry = bid_entry + spread + slippage if side == "buy" else bid_entry - slippage
    sl_ticks = _ticks(Decimal(quote[role]["sl_cash"]), requested, market, ROUND_DOWN)
    tp_ticks = _ticks(Decimal(quote[role]["tp_cash"]), requested, market, ROUND_CEILING)
    direction = Decimal(1) if side == "buy" else Decimal(-1)
    stop = entry - direction * sl_ticks * tick
    target = entry + direction * tp_ticks * tick
    exit_price, reason = None, None
    if volume > 0:
        candles = _bars(event["bars"])
        for candle in candles:
            high, low = Decimal(candle["high"]), Decimal(candle["low"])
            if side == "buy":
                stop_hit, target_hit = low <= stop, high >= target
            else:
                stop_hit = high + spread >= stop
                target_hit = low + spread <= target
            if stop_hit:
                exit_price = stop - slippage if side == "buy" else stop + slippage
                reason = "stop"
                break
            if target_hit:
                exit_price, reason = target, "target"
                break
        if exit_price is None:
            last = Decimal(candles[-1]["close"])
            exit_price = last - slippage if side == "buy" else last + spread + slippage
            reason = "data_end_mark"
    else:
        candles = _bars(event["bars"])
    if volume:
        gross = policy.cash((exit_price - entry) * direction * Decimal(market["contract_size"]) * volume)
        commission = policy.cash(-Decimal(market["commission_per_lot"]) * volume)
        swap = policy.cash(Decimal(market["swap_per_lot_per_day"]) * volume * event.get("holding_days", 0))
    else:
        gross = commission = swap = Decimal("0.00")
    net = policy.cash(gross + commission + swap)
    return {"account_role": role, "account_id": phase["accounts"][role], "side": side,
            "mode": "dry-run" if event["modes"][role] else "simulated-submit",
            "submitted": False, "execution_status": fill["status"], "recovered": fill["recovered"],
            "attempts": fill["attempts"], "requested_volume": str(requested),
            "filled_volume": _format_decimal(volume), "unfilled_volume": _format_decimal(requested-volume),
            "entry_price": _format_decimal(entry), "stop_price": _format_decimal(stop),
            "target_price": _format_decimal(target),
            "exit_price": _format_decimal(exit_price) if exit_price is not None else None,
            "exit_reason": reason, "gross_pnl": str(gross), "commission": str(commission),
            "swap": str(swap), "net_pnl": str(net)}


def _record(state, phase, event):
    required = {"type", "pair_id", "day", "entry_price", "side", "bars", "modes"}
    optional = {"execution", "recovery", "holding_days"}
    require(required <= set(event) and set(event) <= required | optional,
            "SIMULATION_INPUT", "Price pair requires pair_id, day, entry_price, side, bars and both account modes.")
    pair_id = identifier(event["pair_id"])
    require(not any(row.get("pair_id") == pair_id for row in state["history"]),
            "SIMULATION_IDENTITY", "Duplicate pair_id.")
    require(policy.day(event["day"]) == phase["day"],
            "SIMULATION_DAY", "Pair day must match the explicitly approved current day.")
    _decimal(event["entry_price"], "entry_price", minimum=Decimal("0.00000001"))
    require(event["side"] in ("buy", "sell"), "SIMULATION_INPUT", "PROP side must be buy or sell.")
    require(isinstance(event["modes"], dict) and set(event["modes"]) == set(ROLES)
            and all(type(event["modes"][role]) is bool for role in ROLES),
            "SIMULATION_INPUT", "Declare independent boolean dry_run modes for both accounts.")
    holding_days = event.get("holding_days", 0)
    require(type(holding_days) is int and 0 <= holding_days <= 3650,
            "SIMULATION_INPUT", "holding_days must be an integer from 0 to 3650.")
    event = dict(event, bars=_bars(event["bars"]), holding_days=holding_days)
    quote = policy.quote(phase["config"], _snapshot(phase))
    if not quote["entry_allowed"]:
        state["history"].append({"phase_id": phase["config"]["phase"],
                                 "chain_id": phase["config"]["run_id"], "pair_id": pair_id,
                                 "day": phase["day"], "status": "risk_blocked",
                                 "reason": quote["reason"], "legs": []})
        return
    fills = {role: _fill_state(event, role) for role in ROLES}
    if any(fill["status"] == "unknown" for fill in fills.values()):
        phase.update(status="review", reason="UNKNOWN_EXECUTION_NO_RECEIPT")
        state.update(status="review", stop_reason="UNKNOWN_EXECUTION_NO_RECEIPT")
        state["history"].append({"phase_id": phase["config"]["phase"],
                                 "chain_id": phase["config"]["run_id"], "pair_id": pair_id,
                                 "day": phase["day"], "status": "review",
                                 "reason": "UNKNOWN_EXECUTION_NO_RECEIPT", "legs": [
                                     {"account_role": role, "execution_status": fills[role]["status"],
                                      "recovered": False, "attempts": 1, "submitted": False}
                                     for role in ROLES]})
        return
    rejected = [role for role in ROLES if fills[role]["status"] == "rejected"]
    if rejected and len(rejected) != 2:
        phase.update(status="review", reason="ASYMMETRIC_REJECTION")
        state.update(status="review", stop_reason="ASYMMETRIC_REJECTION")
        state["history"].append({"phase_id": phase["config"]["phase"],
                                 "chain_id": phase["config"]["run_id"], "pair_id": pair_id,
                                 "day": phase["day"], "status": "review",
                                 "reason": "ASYMMETRIC_REJECTION", "legs": [
                                     {"account_role": role, "execution_status": fills[role]["status"],
                                      "recovered": fills[role]["recovered"], "attempts": 1,
                                      "submitted": False} for role in ROLES]})
        return
    if len(rejected) == 2:
        state["history"].append({"phase_id": phase["config"]["phase"],
                                 "chain_id": phase["config"]["run_id"], "pair_id": pair_id,
                                 "day": phase["day"], "status": "rejected",
                                 "reason": "BOTH_LEGS_REJECTED", "legs": [
                                     {"account_role": role, "execution_status": "rejected",
                                      "recovered": fills[role]["recovered"], "attempts": 1,
                                      "submitted": False} for role in ROLES]})
        return
    legs = [_leg(role, phase, quote, state["market"], event, fills[role]) for role in ROLES]
    if any(fill["status"] == "partial" for fill in fills.values()):
        phase.update(status="review", reason="PARTIAL_EXECUTION_REQUIRES_RECONCILIATION")
        remaining = max(Decimal("0.00"),
                        Decimal(phase["config"]["target_balance"])-Decimal(phase["prop_balance"]))
        state["history"].append({"phase_id": phase["config"]["phase"],
                                 "chain_id": phase["config"]["run_id"], "pair_id": pair_id,
                                 "day": phase["day"], "status": "review",
                                 "reason": "PARTIAL_EXECUTION_REQUIRES_RECONCILIATION",
                                 "legs": legs, "remaining_target": str(policy.cash(remaining)),
                                 "phase_status": phase["status"], "stop_reason": phase["reason"]})
        state.update(status="review", stop_reason=phase["reason"])
        return
    for leg in legs:
        role = leg["account_role"]
        balance_key = role + "_balance"
        balance = policy.cash(Decimal(phase[balance_key]) + Decimal(leg["net_pnl"]))
        phase[balance_key] = str(balance)
        peak = max(Decimal(phase["peaks"][role]), balance)
        phase["peaks"][role] = str(peak)
        phase["drawdowns"][role] = str(max(Decimal(phase["drawdowns"][role]), peak-balance))
        leg.update(balance=str(balance), equity=str(balance),
                   drawdown=str(policy.cash(peak-balance)),
                   volume=leg["filled_volume"], sl=quote[role]["sl_cash"],
                   tp=quote[role]["tp_cash"])
        if role == "prop":
            for key in ("phase_pnl", "day_pnl"):
                phase[key] = str(policy.cash(Decimal(phase[key]) + Decimal(leg["net_pnl"])))
            phase["losses"] += int(Decimal(leg["net_pnl"]) < 0)
    phase["count"] += 1
    phase["daily_count"] += 1
    phase["status"], phase["reason"] = policy.assess(
        phase["config"], policy.snapshot(phase["config"], _snapshot(phase)))
    if phase["status"] == "active" and phase["daily_count"] >= phase["daily_pairs"]:
        phase.update(status="day_limit", reason="DAILY_PAIR_LIMIT")
    remaining = max(Decimal("0.00"),
                    Decimal(phase["config"]["target_balance"])-Decimal(phase["prop_balance"]))
    state["history"].append({"phase_id": phase["config"]["phase"], "chain_id": phase["config"]["run_id"],
                             "pair_id": pair_id, "day": phase["day"],
                             "trade_number": phase["count"], "daily_trade_number": phase["daily_count"],
                             "entry_price": event["entry_price"], "side": event["side"],
                             "status": "partial" if any(fills[r]["status"] == "partial" for r in ROLES) else "closed",
                             "legs": legs, "remaining_target": str(policy.cash(remaining)),
                             "phase_status": phase["status"], "stop_reason": phase["reason"]})
    state.update(status=phase["status"], stop_reason=phase["reason"])
    if phase["status"] == "passed":
        state["status"] = "completed" if phase["config"]["phase"] == 3 else "awaiting_approval"


def advance(state, event):
    state = deepcopy(state)
    kind = event["type"]
    phases = state["phases"]
    current = phases[-1] if phases else None
    if kind == "approve":
        _approve(state, event)
    elif kind == "halt":
        require(set(event) == {"type"}, "SIMULATION_INPUT", "Invalid halt event.")
        state.update(status="stopped", stop_reason="SCENARIO_HALT")
    elif kind == "day":
        require(set(event) == {"type", "day"} and current
                and current["status"] in ("active", "day_limit"),
                "SIMULATION_TRANSITION", "Only an unfinished phase can change day.")
        require(not (current["config"]["profile"] == "legacy-selected"
                     and current["config"]["phase"] == 1),
                "SIMULATION_TRANSITION", "Legacy phase 1 cannot continue another day.")
        require(policy.day(event["day"]) > current["day"], "SIMULATION_DAY", "Day must advance.")
        current.update(day=event["day"], daily_count=0, losses=0,
                       day_pnl="0.00", status="active", reason=None)
        state.update(status="active", stop_reason=None)
    else:
        require(kind == "pair" and current and current["status"] == "active"
                and current["daily_count"] < current["daily_pairs"],
                "SIMULATION_TRANSITION", "Only an active phase may record another price pair.")
        _record(state, current, event)
    state["cursor"] += 1
    return state


def report(state):
    result = []
    for phase in state["phases"]:
        config = phase["config"]
        rows = [leg for pair in state["history"] if pair.get("phase_id") == config["phase"]
                for leg in pair.get("legs", []) if "net_pnl" in leg]
        accounts = {}
        for role, base_key in (("prop", "base_balance"), ("personal", "personal_base")):
            legs = [leg for leg in rows if leg["account_role"] == role]
            totals = {key: str(policy.cash(sum((Decimal(leg[key]) for leg in legs), Decimal(0))))
                      for key in ("gross_pnl", "commission", "swap", "net_pnl")}
            accounts[role] = {"account_id": phase["accounts"][role],
                              "initial_balance": config[base_key],
                              "final_balance": phase[role+"_balance"],
                              "max_closed_drawdown": phase["drawdowns"][role],
                              "trades": len(legs),
                              "wins": sum(Decimal(leg["net_pnl"]) > 0 for leg in legs),
                              "losses": sum(Decimal(leg["net_pnl"]) < 0 for leg in legs),
                              **totals}
        result.append({"phase_id": config["phase"], "chain_id": config["run_id"],
                       "status": phase["status"], "stop_reason": phase["reason"],
                       "pairs": phase["count"], "accounts": accounts,
                       "target_balance": config["target_balance"],
                       "previous_cost": config["previous_cost"]})
    currency = next(iter({p["config"]["currency"] for p in state["phases"]}), None)
    personal_net = sum((Decimal(p["accounts"]["personal"]["net_pnl"]) for p in result), Decimal(0))
    return {"simulation_id": state.get("simulation_id"), "schema_version": "2.0",
            "model": MODEL, "status": state["status"], "stop_reason": state["stop_reason"],
            "scope": "price-driven-candle-replay", "execution": False, "broker_verified": False,
            "market": state["market"], "phases": result,
            "cumulative_personal_net_pnl": str(policy.cash(personal_net)),
            "currency": currency, "history": state["history"]}


def export_csv(state):
    stream = io.StringIO(newline="")
    fields = ("simulation_id", "phase_id", "chain_id", "pair_id", "day", "trade_number",
              "daily_trade_number", "entry_price", "side", "account_role", "account_id", "mode",
              "submitted", "execution_status", "recovered", "attempts", "requested_volume",
              "filled_volume", "unfilled_volume", "stop_price", "target_price",
              "exit_price", "exit_reason", "gross_pnl", "commission", "swap", "net_pnl",
              "balance", "equity", "drawdown", "remaining_target", "phase_status", "stop_reason")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for pair in state["history"]:
        for leg in pair.get("legs", []):
            writer.writerow({"simulation_id": state.get("simulation_id"),
                             **{key: value for key, value in pair.items() if key != "legs"}, **leg})
    return stream.getvalue()
