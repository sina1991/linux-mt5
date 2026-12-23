"""One isolated MT5 request. All data, including credentials, travels on stdin."""

import json
import math
import ntpath
import os
import sys
import time
from decimal import Decimal
from datetime import datetime, timezone

MAGIC = 20301991


def daily_functions():
    if 'daily_observe' in globals():
        return daily_observe, daily_decision, daily_number
    from linux_mt5.bridge.daily_math import daily_observe as observe, daily_decision as decide, daily_number as number
    return observe, decide, number


def check(ok):
    if not ok:
        raise ValueError("unconfirmed broker state")


class ValidationError(ValueError):
    pass


def validate(condition, code):
    if not condition:
        raise ValidationError(code)


def account(mt, c, *, probe=False):
    info = mt.terminal_info()
    a = mt.account_info()
    if not c.get("diagnostics") and (not info or not info.connected or not a):
        raise ConnectionError()
    validate(info is not None and info.connected, "TERMINAL_OFFLINE")
    validate(a is not None, "NO_ACCOUNT")
    validate(str(a.login) == c["login"] and a.server == c["server"], "IDENTITY_MISMATCH")
    if not probe:
        validate(not info.tradeapi_disabled, "EXTERNAL_PYTHON_API_DISABLED")
        validate(info.trade_allowed, "TERMINAL_TRADING_DISABLED")
        validate(a.trade_allowed and a.trade_expert, "ACCOUNT_TRADING_DISABLED")
    return a


def empty(mt):
    positions, orders = mt.positions_get(), mt.orders_get()
    validate(positions is not None and orders is not None, "EXPOSURE_UNAVAILABLE")
    validate(positions == (), "OPEN_POSITIONS")
    validate(orders == (), "PENDING_ORDERS")


def price_for_cash(mt, kind, p, entry, cash, sign, meta):
    tick = meta.trade_tick_size

    def result(n):
        price = round(entry + sign * n * tick, meta.digits)
        check(price > 0)
        value = mt.order_calc_profit(kind, p["symbol"], p["volume"], entry, price)
        check(value is not None and math.isfinite(value) and value * cash > 0)
        return price, abs(value)

    _, unit = result(1)
    ticks = abs(cash) / unit
    # Round stops toward entry and targets away from it.
    n = math.floor(ticks + 1e-8) if cash < 0 else math.ceil(ticks - 1e-8)
    check(n >= 1)
    price, actual = result(n)
    check(
        (cash < 0 and actual <= abs(cash) + 1e-6)
        or (cash > 0 and actual >= cash - 1e-6)
    )
    return price


def quote(mt, symbol, report, demo, offset_minutes=None):
    """Use UTC by default, or validate an explicitly configured server clock."""
    if offset_minutes is not None:
        validate(type(offset_minutes) is int and -840 <= offset_minutes <= 840, "TICK_OFFSET_INVALID")
    end = time.monotonic() + 4
    first = None
    while True:
        tick = mt.symbol_info_tick(symbol)
        report["stage"] = "NO_TICK"
        if tick:
            report.update(stage="INVALID_QUOTE", bid=tick.bid, ask=tick.ask, tick_ms=getattr(tick, "time_msc", 0))
            if 0 < tick.bid <= tick.ask and math.isfinite(tick.ask) and tick.time > 0:
                raw = time.time() - tick.time
                report.update(stage="TICK_TIME", tick_age_seconds=round(raw, 3))
                legacy = offset_minutes is None and demo and symbol == "XAUUSD" and not -2 <= raw <= 15
                offset = 7200 if legacy else (offset_minutes or 0) * 60
                adjusted = raw + offset
                report.update(offset_seconds=offset, adjusted_age_seconds=round(adjusted, 3))
                if not offset and -2 <= adjusted <= 15:
                    return tick
                if offset and (-2 if legacy else -5) <= adjusted <= 15:
                    stamp = getattr(tick, "time_msc", 0)
                    if stamp > 0 and stamp // 1000 == tick.time:
                        report["stage"] = "WAIT_NEW_TICK"
                        if first is None:
                            first = stamp
                        elif stamp > first:
                            return tick
                        elif stamp < first:
                            validate(False, "TICK_TIME_REGRESSED")
                if not offset and offset_minutes is None and not demo:
                    validate(False, "TICK_TIME_INVALID")
        if time.monotonic() >= end or (offset_minutes is None and not demo):
            validate(False, report["stage"])
        time.sleep(.1)


def bracket_values(mt, p, entry, kind, meta):
    bracket = p["bracket"]
    buy = kind == mt.ORDER_TYPE_BUY
    validate(bracket["side"] == ("BUY" if buy else "SELL"), "BRACKET_DIRECTION")
    stop, take = bracket["stop"], bracket["take"]
    for price in (stop, take):
        validate(math.isfinite(price) and price > 0 and meta.trade_tick_size > 0
                 and abs(price / meta.trade_tick_size - round(price / meta.trade_tick_size)) < 1e-7,
                 "BRACKET_PRICE_GRID")
    reference = "Ask" if buy else "Bid"
    required = "SL < Ask < TP" if buy else "TP < Bid < SL"
    validate(stop < entry < take if buy else take < entry < stop,
             f"BRACKET_WRONG_SIDE ({bracket['side']}; {reference}={entry}; SL={stop}; TP={take}; {required})")
    loss = mt.order_calc_profit(kind, p["symbol"], p["volume"], entry, stop)
    profit = mt.order_calc_profit(kind, p["symbol"], p["volume"], entry, take)
    validate(loss is not None and profit is not None
             and math.isfinite(loss) and math.isfinite(profit) and loss < 0 < profit, "BRACKET_ESTIMATE_UNAVAILABLE")
    return -loss, profit


def resolve_bracket(mt, p, entry, kind, meta):
    bracket = p["bracket"]
    if bracket.get("unit") == "cash":
        sign = 1 if kind == mt.ORDER_TYPE_BUY else -1
        stop = price_for_cash(mt, kind, p, entry, -bracket["stop"], -sign, meta)
        take = price_for_cash(mt, kind, p, entry, bracket["take"], sign, meta)
        p = dict(p, bracket=dict(bracket, stop=stop, take=take))
    elif bracket.get("unit") == "distance":
        sign = 1 if kind == mt.ORDER_TYPE_BUY else -1
        stop = round(entry - sign * bracket["stop"], meta.digits)
        take = round(entry + sign * bracket["take"], meta.digits)
        p = dict(p, bracket=dict(bracket, stop=stop, take=take))
    else:
        stop, take = bracket["stop"], bracket["take"]
    loss, profit = bracket_values(mt, p, entry, kind, meta)
    return stop, take, loss, profit


def prepare(mt, p, closing=None, *, report=None, demo=False):
    if report is None:
        report = {}
    report["stage"] = "SYMBOL_SELECT"
    symbol = p["symbol"]
    check(mt.symbol_select(symbol, True))
    report["stage"] = "SYMBOL_INFO"
    meta = mt.symbol_info(symbol)
    check(meta)
    for field in ("volume_min", "volume_step", "trade_tick_size", "filling_mode",
                  "trade_stops_level", "point", "trade_mode", "trade_exemode"):
        report[field] = getattr(meta, field, None)
    reading = time.monotonic_ns()
    # Protective exits require usable prices, not a healthy host clock.
    tick = configuration_tick(mt,symbol) if closing is not None else quote(mt, symbol, report, demo, p.get("tick_offset_minutes"))
    if closing is not None:
        report.update(bid=tick.bid,ask=tick.ask,tick_ms=getattr(tick,'time_msc',0))
    report['tick_read_ms'] = (time.monotonic_ns()-reading)/1e6
    report["stage"] = "VOLUME"
    volume = p["volume"]
    check(meta.volume_min <= volume <= meta.volume_max and meta.volume_step > 0)
    steps = volume / meta.volume_step
    check(abs(steps - round(steps)) < 1e-7 and meta.trade_tick_size > 0)
    check(p["side"] in ("BUY", "SELL") and 0 <= p["deviation"] < 2**31)
    buy = (p["side"] == "BUY") != (closing is not None)
    kind = mt.ORDER_TYPE_BUY if buy else mt.ORDER_TYPE_SELL
    entry = tick.ask if buy else tick.bid
    report["entry_price"] = entry
    report["stage"] = "FILLING_POLICY"
    if meta.filling_mode & 1:
        filling = mt.ORDER_FILLING_FOK
    elif meta.filling_mode & 2:
        filling = mt.ORDER_FILLING_IOC
    else:
        raise ValueError("unsupported filling policy")
    req = dict(
        action=mt.TRADE_ACTION_DEAL,
        symbol=symbol,
        type=kind,
        volume=volume,
        deviation=p["deviation"],
        type_filling=filling,
        magic=MAGIC,
        comment=p["id"],
    )
    if meta.trade_exemode != mt.SYMBOL_TRADE_EXECUTION_MARKET:
        req["price"] = entry
    if closing is None:
        report["stage"] = "POSITIONS_OR_ORDERS"
        empty(mt)
        check(p["role"] in ("personal", "prop"))
        if p["role"] == "prop" or "bracket" in p:
            sign = 1 if buy else -1
            report["stage"] = "SL_CALC"
            if "bracket" in p:
                stop, take, loss, _ = resolve_bracket(mt, p, entry, kind, meta)
                validate(loss <= p["sl"] + 1e-6, "BRACKET_RISK_LIMIT")
                report["estimated_loss"] = loss
                if "risk_percent" in p:
                    funds = mt.account_info()
                    validate(funds is not None and math.isfinite(funds.balance) and math.isfinite(funds.equity)
                             and 0 < loss <= min(funds.balance, funds.equity) * p["risk_percent"] / 100 + 1e-6,
                             "CURRENT_RISK_LIMIT")
                req["sl"], req["tp"] = stop, take
            elif "stop_distance" in p:
                desired = (entry - sign * p["stop_distance"]) / meta.trade_tick_size
                ticks = math.ceil(desired - 1e-8) if buy else math.floor(desired + 1e-8)
                stop = round(ticks * meta.trade_tick_size, meta.digits)
                check(stop > 0 and sign * (entry - stop) > 0)
                risk = mt.order_calc_profit(kind, symbol, volume, entry, stop)
                check(risk is not None and math.isfinite(risk) and 0 < -risk <= p["sl"] + 1e-6)
                req["sl"] = stop
            else:
                req["sl"] = price_for_cash(mt, kind, p, entry, -p["sl"], -sign, meta)
            report["stage"] = "TP_CALC"
            if "bracket" not in p:
                req["tp"] = price_for_cash(mt, kind, p, entry, p["tp"], sign, meta)
        else:
            check("sl" not in p and "tp" not in p)
            if "guard_loss" in p:
                check(math.isfinite(p["guard_loss"]) and p["guard_loss"] > 0)
                report["stage"] = "PERSONAL_SL_CALC"
                req["sl"] = price_for_cash(mt, kind, p, entry, -p["guard_loss"],
                                           -1 if buy else 1, meta)
    else:
        req["position"] = closing.ticket
    report.update(stage="ORDER_CHECK", sl=req.get("sl"), tp=req.get("tp"))
    if closing is None and p.get("measure_margin"):
        free = mt.account_info().margin_free
        needed = mt.order_calc_margin(kind, symbol, p["volume"], entry)
        if needed is not None and math.isfinite(needed) and needed >= 0 and math.isfinite(free):
            report.update(required=round(needed,2), free=round(free,2),
                          deficit=round(max(0,needed-free),2))
    checked = mt.order_check(req)
    if checked is not None:
        report["retcode"] = int(checked.retcode)
    check(checked is not None and checked.retcode == 0)
    report["stage"] = "READY"
    return req


def position(mt, p):
    positions = mt.positions_get()
    orders = mt.orders_get()
    if positions is None or orders is None:
        raise ConnectionError()
    check(orders == ())
    if not positions:
        return None
    check(len(positions) == 1)
    pos = positions[0]
    check(
        pos.identifier == p["position"]
        and pos.symbol == p["symbol"]
        and pos.magic == MAGIC
    )
    check(
        pos.volume == p["volume"]
        and pos.type
        == (mt.POSITION_TYPE_BUY if p["side"] == "BUY" else mt.POSITION_TYPE_SELL)
    )
    return pos


def status(mt, p, *, history_window=None):
    pos = position(mt, p)
    if pos:
        if p["role"] == "prop" or "bracket" in p:
            check(pos.sl == p["stop_price"] and pos.tp == p["target_price"])
        else:
            expected_stop = p["stop_price"] if "guard_loss" in p else 0
            check(p["role"] == "personal" and pos.sl == expected_stop and pos.tp == 0)
            if "guard_loss" in p:
                check(math.isfinite(expected_stop) and expected_stop > 0)
        return dict(state="open", ticket=pos.ticket, floating=float(getattr(pos, "profit", 0)),
                    floating_swap=float(getattr(pos, "swap", 0)),
                    entry_price=float(getattr(pos, "price_open", 0)),
                    entry_ms=int(getattr(pos, "time_msc", 0)))
    history = mt.history_deals_get(position=p["position"])
    if history_window is not None and not any(
            d.entry == mt.DEAL_ENTRY_OUT for d in history or ()):
        history = tuple(d for d in history_window if d.position_id == p["position"])
    if not history:
        raise ConnectionError()
    check(
        history
        and all(
            d.position_id == p["position"] and d.symbol == p["symbol"] for d in history
        )
    )
    incoming = [d for d in history if d.entry == mt.DEAL_ENTRY_IN]
    outgoing = [d for d in history if d.entry == mt.DEAL_ENTRY_OUT]
    check(len(incoming) + len(outgoing) == len(history) and outgoing and incoming)
    check(all(d.magic == MAGIC and d.order == p["order_id"] for d in incoming))
    check(
        all(
            abs(sum(d.volume for d in group) - p["volume"]) < 1e-8
            for group in (incoming, outgoing)
        )
    )
    if "recover_ticket" in p:
        check(sorted(d.ticket for d in incoming) == p.get("recover_deals", [p["recover_ticket"]]))
        check(len({d.ticket for d in history}) == len(history))
        check(all(d.type == (mt.ORDER_TYPE_BUY if p["side"] == "BUY" else mt.ORDER_TYPE_SELL)
                  for d in incoming))
        check(all(d.volume > 0 and math.isfinite(d.volume) for d in history))
        check(all(d.type != incoming[0].type for d in outgoing))
        check(min(d.time_msc for d in outgoing) >= max(d.time_msc for d in incoming))
    reasons = {d.reason for d in outgoing}
    reason = (
        "tp"
        if reasons == {mt.DEAL_REASON_TP}
        else "sl" if reasons == {mt.DEAL_REASON_SL} else "other"
    )
    return dict(
        state="closed",
        exit_price=sum(getattr(d, "price", 0) * d.volume for d in outgoing) / p["volume"],
        closed_at=max(d.time_msc for d in outgoing),
        reason=reason,
        net=round(sum(d.profit + d.commission + d.swap + d.fee for d in history), 2),
    )


def inspect_demo(mt, c):
    positions, orders = mt.positions_get(), mt.orders_get()
    check(positions is not None and orders is not None)
    account(mt, c, probe=True)
    return dict(state="observed", pending=len(orders), positions=[
        dict(symbol=x.symbol, side="BUY" if x.type == mt.POSITION_TYPE_BUY else "SELL",
             volume=x.volume, price=x.price_open, sl=x.sl, tp=x.tp, pnl=x.profit)
        for x in positions])


def recover_acknowledged(mt, c, p, *, observe_only=False):
    """Resolve an acknowledged entry from its exact deal, without submitting orders."""
    account(mt, c, probe=True)
    check(p["order_id"] > 0 and p["deal"] > 0)
    # MT5 filters ticket= by DEAL_ORDER. Verify the distinct deal ticket below.
    deals = mt.history_deals_get(ticket=p["order_id"])
    def summary(rows):
        if rows is not None:
            return dict(count=len(rows))
        try:
            return dict(count=None, code=int(mt.last_error()[0]))
        except AttributeError:
            return dict(count=None)

    report = {"order_filter": summary(deals)}
    window = None
    known_order = None
    if not deals:
        parts = p.get("id", "").split(":")
        stamp = p.get("sent_ms", 0) // 1000
        if not stamp and len(parts) == 3 and parts[1].isdigit():
            stamp = int(parts[1])
        if observe_only:
            order_rows = mt.history_orders_get(ticket=p["order_id"])
            report["order_ticket"] = summary(order_rows)
            exact_orders = tuple(row for row in order_rows or () if row.ticket == p["order_id"])
            if len(exact_orders) == 1:
                known_order = exact_orders[0]
            if known_order is not None and known_order.position_id > 0:
                by_position = mt.history_deals_get(position=known_order.position_id)
                report["order_position_deals"] = summary(by_position)
                if by_position:
                    window = by_position
                    deals = tuple(row for row in by_position
                                  if row.order == p["order_id"])
        if not deals and 0 < stamp <= time.time() + 120:
            since = datetime.fromtimestamp(max(0, stamp - 6 * 3600), timezone.utc)
            until = datetime.fromtimestamp(max(time.time(), stamp) + 24 * 3600, timezone.utc)
            window = mt.history_deals_get(since, until)
            report["date_range"] = summary(window)
            deals = tuple(d for d in window or () if d.order == p["order_id"])
            if observe_only and not deals:
                broad_orders = mt.history_orders_get(since, until)
                report["orders_date_range"] = summary(broad_orders)
                matches = tuple(row for row in broad_orders or () if row.ticket == p["order_id"])
                report["orders_date_range"]["matches"] = len(matches)
                if len(matches) == 1:
                    known_order = matches[0]
                if known_order is not None and known_order.position_id > 0 and not report.get("order_position_deals"):
                    by_position = mt.history_deals_get(position=known_order.position_id)
                    report["order_position_deals"] = summary(by_position)
                    if by_position:
                        window = by_position
                        deals = tuple(row for row in by_position
                                      if row.order == p["order_id"])
    if not deals:
        evidence = dict(state="waiting", diagnostic="ORDER_HISTORY_MISSING", history_probe=report)
        if observe_only:
            positions, orders = mt.positions_get(), mt.orders_get()
            if positions is not None and orders is not None:
                evidence.update(positions=len(positions), orders=len(orders))
            if known_order is not None:
                evidence.update(order_history=dict(ticket=known_order.ticket, position=known_order.position_id,
                                                    status=getattr(known_order, "state", None)))
            info = mt.account_info()
            if info is not None:
                evidence.update(balance=info.balance, equity=info.equity,
                                order_id=p["order_id"], deal=p["deal"])
        return evidence
    # A single acknowledged order may be split into several entry deals.
    # Require the anchor ticket, every leg of the same order, and exact total.
    tickets = [row.ticket for row in deals]
    check(all(type(t) is int and t > 0 for t in tickets)
          and len(set(tickets)) == len(tickets) and p["deal"] in tickets)
    d = deals[tickets.index(p["deal"])]
    check(d.position_id > 0 and p["side"] in ("BUY", "SELL"))
    kind = mt.ORDER_TYPE_BUY if p["side"] == "BUY" else mt.ORDER_TYPE_SELL
    check(all(row.order == p["order_id"] and row.position_id == d.position_id
              and row.magic == MAGIC and row.entry == mt.DEAL_ENTRY_IN
              and row.symbol == p["symbol"] and row.type == kind
              and math.isfinite(row.volume) and row.volume > 0 for row in deals))
    check(sum(Decimal(str(row.volume)) for row in deals) == Decimal(str(p["volume"])))
    receipt = dict(p, position=d.position_id, recover_deals=sorted(tickets))
    if observe_only:
        open_position = position(mt, receipt)
        if open_position is not None:
            account(mt, c, probe=True)
            return dict(state="open", ticket=open_position.ticket, position=d.position_id,
                        order_id=p["order_id"], deal=p["deal"], entry_price=open_position.price_open,
                        stop_price=open_position.sl, target_price=open_position.tp,
                        volume=open_position.volume, evidence="exact_entry_deal", entry_deals=sorted(tickets))
    observed = status(mt, dict(receipt, recover_ticket=d.ticket), history_window=window)
    account(mt, c, probe=True)
    observed.update(position=d.position_id, evidence="exact_entry_deal", history_probe=report,
                    entry_deals=sorted(tickets))
    if observe_only:
        observed.update(order_id=p["order_id"], deal=p["deal"],
                        entry_price=sum(x.price*x.volume for x in deals)/p["volume"])
    return observed


def confirm_execution(mt, c, p, req, record, closing):
    start = time.monotonic()
    order = record["order_id"]
    reason = "response"
    try:
        check(order > 0 and record["deal"] > 0 and 0 < record["price"] < math.inf)
        for attempt, delay in enumerate((0, .1, .2, .4, .8), 1):
            if delay:
                time.sleep(delay)
            record["attempts"] = attempt
            reason = "account"
            account(mt, c, probe=True)
            if closing:
                reason = "exit_history"
                try:
                    result = status(mt, p)
                except (ConnectionError, ValueError):
                    continue
                if result["state"] == "closed":
                    record.update(result)
                    return record
                continue
            reason = "position_missing"
            positions = mt.positions_get()
            if not positions:
                continue
            reason = "position_conflict"
            check(len(positions) == 1 and mt.orders_get() == ())
            x = positions[0]
            check(x.identifier > 0 and x.ticket > 0 and x.magic == MAGIC
                  and x.comment == p["id"] and x.symbol == p["symbol"]
                  and x.type == req["type"] and x.volume == p["volume"])
            reason = "price_or_stops"
            check(x.price_open == record["price"] and x.sl == req.get("sl", 0)
                  and x.tp == req.get("tp", 0))
            reason = "history_unavailable"
            deals = mt.history_deals_get(position=x.identifier)
            if not deals:
                deals = mt.history_deals_get(ticket=order)
            if deals:
                reason = "deal_conflict"
                check(len(deals) == 1)
                d = deals[0]
                check(d.position_id == x.identifier and d.ticket == record["deal"]
                      and d.order == order and d.magic == MAGIC and d.entry == mt.DEAL_ENTRY_IN
                      and d.symbol == x.symbol and d.volume == x.volume)
                evidence = "deal"
            else:
                orders = mt.history_orders_get(ticket=order)
                if orders:
                    reason = "order_conflict"
                    check(len(orders) == 1)
                    o = orders[0]
                    check(o.ticket == order and o.position_id == x.identifier
                          and o.magic == MAGIC and o.symbol == x.symbol and o.type == x.type
                          and o.state == mt.ORDER_STATE_FILLED and o.volume_initial == x.volume)
                reason = "history_delayed"
                if attempt < 5:
                    continue
                reason = "position_order_mismatch"
                # The synchronous filled acknowledgment and the live position
                # must identify the same order if history is unavailable.
                check(x.identifier == x.ticket == order)
                evidence = "order_position" if orders else "exact_position"
            reason = "position_changed"
            receipt = dict(p, position=x.identifier, order_id=order,
                           stop_price=x.sl, target_price=x.tp)
            observed = status(mt, receipt)
            check(observed["state"] == "open" and observed["ticket"] == x.ticket
                  and observed["entry_price"] == x.price_open)
            account(mt, c, probe=True)
            record.update(state="filled", evidence=evidence, id=p["id"], side=p["side"],
                          position=x.identifier, ticket=x.ticket, entry_ms=observed["entry_ms"],
                          stop_price=x.sl, target_price=x.tp)
            return record
    except Exception:
        pass
    finally:
        record["confirm_ms"] = round((time.monotonic() - start) * 1000)
    return dict(record, state="unconfirmed", reason=reason)


def configuration_tick(mt, symbol):
    # A newly selected symbol may have no bid/ask until MT5 subscribes.
    deadline = time.monotonic() + 3
    while True:
        tick = mt.symbol_info_tick(symbol)
        if tick and math.isfinite(tick.ask) and 0 < tick.bid <= tick.ask:
            return tick
        validate(time.monotonic() < deadline, "QUOTE_UNAVAILABLE")
        time.sleep(0.15)


def configuration(mt, a, p, *, require_trade=False):
    symbols = mt.symbols_get()
    validate(symbols is not None, "SYMBOL_INVENTORY_UNAVAILABLE")
    names = sorted({item.name for item in symbols
                    if item.currency_base == "XAU" and item.currency_profit == "USD"})
    result = dict(state="configuration", symbols=names, currency=a.currency)
    symbol = p["symbol"]
    if symbol not in names:
        validate(not require_trade, "XAUUSD_SYMBOL_NOT_AVAILABLE")
        return result
    meta = mt.symbol_info(symbol)
    validate(meta and math.isfinite(meta.trade_contract_size) and meta.trade_contract_size > 0, "SYMBOL_SPEC_UNAVAILABLE")
    validate(meta.volume_step > 0 and meta.volume_min > 0 and meta.volume_max >= meta.volume_min, "VOLUME_SPEC_INVALID")
    result.update(contract_size=meta.trade_contract_size, base_asset=meta.currency_base,
                  quote_asset=meta.currency_profit, minimum=meta.volume_min,
                  maximum=meta.volume_max, step=meta.volume_step)
    volume = float(p["volume"])
    valid_volume = (math.isfinite(volume) and meta.volume_min <= volume <= meta.volume_max
                    and abs(volume / meta.volume_step - round(volume / meta.volume_step)) < 1e-7)
    result["volume_valid"] = valid_volume
    tick = None
    if require_trade:
        validate(valid_volume, "VOLUME_OUTSIDE_BROKER_GRID")
    if valid_volume and p.get("bracket") is not None:
        validate(mt.symbol_select(symbol, True), "SYMBOL_SELECT_FAILED")
        tick = configuration_tick(mt, symbol)
        result.update(bid=tick.bid, ask=tick.ask, direct=True)
        buy = p["bracket"]["side"] == "BUY"
        kind = mt.ORDER_TYPE_BUY if buy else mt.ORDER_TYPE_SELL
        try:
            stop, take, loss, profit = resolve_bracket(
                mt, dict(p, volume=volume), tick.ask if buy else tick.bid, kind, meta)
            result.update(stop_price=stop, take_price=take, stop_cash=loss, take_cash=profit)
        except ValidationError as exc:
            if require_trade:
                raise
            result["bracket_error"] = str(exc)
    if valid_volume and p.get("stop_distance") is not None:
        distance = float(p["stop_distance"])
        validate(math.isfinite(distance) and distance > 0, "STOP_DISTANCE_INVALID")
        validate(mt.symbol_select(symbol, True), "SYMBOL_SELECT_FAILED")
        tick = configuration_tick(mt, symbol)
        validate(tick.bid > distance, "STOP_DISTANCE_INVALID")
        values = (mt.order_calc_profit(mt.ORDER_TYPE_BUY, symbol, volume, tick.ask, tick.ask - distance),
                  mt.order_calc_profit(mt.ORDER_TYPE_SELL, symbol, volume, tick.bid, tick.bid + distance))
        validate(all(value is not None and math.isfinite(value) and value < 0 for value in values), "STOP_ESTIMATE_UNAVAILABLE")
        result.update(stop_cash=max(-value for value in values), bid=tick.bid, ask=tick.ask)
    if "bid" not in result and mt.symbol_select(symbol, True):
        tick = mt.symbol_info_tick(symbol)
        if tick and math.isfinite(tick.ask) and 0 < tick.bid <= tick.ask:
            result.update(bid=tick.bid, ask=tick.ask)
    if tick and "bid" in result and getattr(tick, "time", 0) > 0:
        raw = time.time() - tick.time
        offset = p.get("tick_offset_minutes", 0)
        result.update(raw_age=round(raw, 2), adjusted_age=round(raw + offset * 60, 2))
    return result


def normalized_epoch(value, unit, source, offset=0):
    if 'tm_epoch' not in globals():
        from linux_mt5.bridge.time_policy import tm_epoch as normalize
    else:
        normalize = tm_epoch
    try:
        return normalize(value,unit,source,offset)
    except ValueError as exc:
        raise ValidationError(str(exc)) from None


def manual_epoch_ms(value, offset):
    # Explicitly captured legacy manual-history convention, not a new inference.
    normalized_epoch(value,'ms','broker_shifted' if offset else 'utc_epoch',offset)
    return value-offset*60000


def manual_read(mt, c, op, p):
    """No trading permissions required. Return no credentials, comments or unrelated deals."""
    a = account(mt, c, probe=True)
    offset = p.get('offset', 0)
    validate(type(offset) is int and -840 <= offset <= 840, 'TICK_OFFSET_INVALID')
    result = dict(state=op, login=str(a.login), server=a.server, currency=a.currency)
    if op == 'manual_quote':
        symbol = p['symbol']
        tick = quote(mt, symbol, {}, False, p.get('tick_offset_minutes',offset))
        buy = p['side'] == 'BUY'
        entry = tick.ask if buy else tick.bid
        kind = mt.ORDER_TYPE_BUY if buy else mt.ORDER_TYPE_SELL
        sl, tp, _, _ = resolve_bracket(mt,p,entry,kind,mt.symbol_info(symbol))
        result.update(price=entry,sl=sl,tp=tp)
    else:
        positions = mt.positions_get()
        check(positions is not None)
        result['positions'] = [dict(ticket=x.ticket, position_id=x.identifier, symbol=x.symbol,
            type=x.type, magic=x.magic, reason=x.reason, volume=x.volume, price=x.price_open,
            sl=x.sl,tp=x.tp, time_ms=manual_epoch_ms(x.time_msc,offset)) for x in positions
            if x.symbol==p['symbol'] or x.identifier==p.get('position_id')]
        if op == 'manual_history':
            deals = mt.history_deals_get(position=p['position_id'])
            check(deals is not None)
            result['deals'] = [dict(ticket=d.ticket, position_id=d.position_id, order=d.order,
                entry=d.entry,type=d.type,magic=d.magic,reason=d.reason,symbol=d.symbol,
                volume=d.volume,time_ms=manual_epoch_ms(d.time_msc,offset),profit=d.profit,
                commission=d.commission,fee=d.fee,swap=d.swap) for d in deals]
    account(mt, c, probe=True)
    return result


def time_guard_check(mt, symbol, guard, origin):
    if 'tm_tick' not in globals():
        from linux_mt5.bridge.time_policy import tm_tick as inspect_tick
    else:
        inspect_tick = tm_tick
    now = time.time()
    thresholds = guard['thresholds']
    if (now < guard['issued_utc']-thresholds['max_clock_error'] or now >= guard['expires_utc']
            or abs(now-origin[0]-(time.monotonic()-origin[1])) > thresholds['max_step']):
        return 'CLOCK_DISCONTINUITY_OR_EXPIRED'
    tick = mt.symbol_info_tick(symbol)
    if tick is None:
        return 'TIMESTAMP_MISSING'
    report = inspect_tick(getattr(tick,'time',None),getattr(tick,'time_msc',None),now,guard['profile'],thresholds)
    return report['blocking_reason']


def execute(mt, c, op, p):
    guard = c.get('time_guard') if op=='open' else None
    if op=='open' and c.get('time_guard_required') and not guard:
        return dict(state='time_blocked',submitted=False,time_error='CLOCK_EVIDENCE_MISSING')
    origin = c.get('_time_origin') or (time.time(),time.monotonic()) if guard else None
    if guard:
        if 'daily_gate' in p and guard['profile'].get('history_source') != 'utc_epoch':
            return dict(state='time_blocked',submitted=False,time_error='HISTORY_TIME_UNVERIFIED')
        # Only the Bridge-provided profile determines the effective entry offset.
        p = dict(p,tick_offset_minutes=guard['profile']['effective_offset_minutes'])
    if op in ('manual_quote','manual_positions','manual_history'):
        return manual_read(mt,c,op,p)
    if c.get("chain_demo") and op == "recover":
        return recover_acknowledged(mt, c, p)
    if c.get("diagnostics") and op == "recover_acknowledged":
        return recover_acknowledged(mt, c, p, observe_only=True)
    if c.get("manual_demo") and op == "inspect":
        account(mt, c, probe=True)
        return inspect_demo(mt, c)
    if c.get("manual_demo") and op in ("check", "status"):
        a = account(mt, c, probe=True)
        if op == "check":
            info = mt.terminal_info()
            if info.tradeapi_disabled or not info.trade_allowed:
                return dict(state="TERMINAL_TRADING_DISABLED")
            if not a.trade_allowed or not a.trade_expert:
                return dict(state="ACCOUNT_TRADING_DISABLED")
    else:
        a = account(mt, c, probe=op in ("probe", "configuration", "exposure", "positions", "status", "risk_day", "paper_mark", "bars_m1", "time_tick") or (op == "spec" and c.get("chain_demo")))
    if op == 'time_tick':
        symbol = p['symbol']
        validate(isinstance(symbol,str) and 0 < len(symbol) <= 128,'INVALID_SYMBOL')
        validate(mt.symbol_select(symbol,True),'SYMBOL_SELECT_FAILED')
        tick = mt.symbol_info_tick(symbol)
        account(mt,c,probe=True)
        return dict(state='time_tick',time=getattr(tick,'time',None),time_msc=getattr(tick,'time_msc',None))
    if op == 'risk_day':
        observe, _, _ = daily_functions()
        result = observe(mt, p['window'])
        account(mt, c, probe=True)
        return result
    if c.get("manual_demo"):
        if c.get("chain_demo"):
            check(p["symbol"] == "XAUUSD")
            if op not in ("ready", "spec"):
                check(p["role"] == c["role"] and math.isfinite(p["volume"]) and p["volume"] > 0)
        else:
            check(p["symbol"] == "XAUUSD" and p["volume"] == 0.01 and p["role"] == c["role"])
    if op == "spec" and c.get("chain_demo"):
        check(mt.symbol_select(p["symbol"], True))
        report = {}
        tick = quote(mt, p["symbol"], report, True)
        meta = mt.symbol_info(p["symbol"])
        check(meta and meta.trade_tick_size > 0)
        check(abs(1.5 / meta.trade_tick_size-round(1.5 / meta.trade_tick_size)) < 1e-6)
        losses = [abs(mt.order_calc_profit(kind, p["symbol"], .8, entry,
                                          entry + sign * 1.5))
                  for kind,entry,sign in ((mt.ORDER_TYPE_BUY,tick.ask,-1),
                                          (mt.ORDER_TYPE_SELL,tick.bid,1))]
        check(all(math.isfinite(x) and x > 0 for x in losses))
        check(abs(losses[0]-losses[1]) < .005)
        return dict(state="spec", day=datetime.fromtimestamp(tick.time, timezone.utc).date().isoformat(),
                    loss=max(losses), tick_size=meta.trade_tick_size,
                    volume_min=meta.volume_min, volume_step=meta.volume_step, volume_max=meta.volume_max)
    if op == "configuration":
        report = configuration(mt, a, p)
        info = mt.terminal_info()
        report.update(terminal_trading=bool(info and info.trade_allowed),
                      python_api=bool(info and not info.tradeapi_disabled),
                      account_trading=bool(a.trade_allowed and a.trade_expert))
        return report
    if op == 'paper_mark':
        validate(p['symbol']=='XAUUSD' and p['side'] in ('buy','sell') and
                 math.isfinite(p['volume']) and p['volume']>0, 'PAPER_INPUT')
        validate(mt.symbol_select(p['symbol'],True),'SYMBOL_SELECT_FAILED')
        tick = quote(mt,p['symbol'],{},False,p.get('tick_offset_minutes'))
        buy = p['side']=='buy'
        entry = p['entry'] if p['entry'] is not None else (tick.ask if buy else tick.bid)
        price = tick.bid if buy else tick.ask
        pnl = mt.order_calc_profit(mt.ORDER_TYPE_BUY if buy else mt.ORDER_TYPE_SELL,
                                   p['symbol'],p['volume'],entry,price)
        validate(pnl is not None and math.isfinite(pnl),'PAPER_QUOTE')
        return dict(state='paper_mark',entry=entry,price=price,pnl=pnl)
    if op == "bars_m1":
        count = p.get("count")
        symbol = p.get("symbol")
        validate(type(count) is int and 1 <= count <= 31 and isinstance(symbol, str)
                 and 0 < len(symbol) <= 128, "BARS_INPUT")
        validate(mt.symbol_select(symbol, True), "SYMBOL_SELECT_FAILED")
        reading = time.monotonic_ns()
        rows = mt.copy_rates_from_pos(symbol, mt.TIMEFRAME_M1, 1, count)
        validating = time.monotonic_ns()
        validate(rows is not None and len(rows) == count, "BARS_UNAVAILABLE")
        bars = []
        for row in rows:
            # MT5 rates contract is UTC epoch seconds, never the tick offset.
            stamp = normalized_epoch(int(row["time"]),"s","utc_epoch")
            prices = {k:float(row[k]) for k in ("open","high","low","close")}
            validate(stamp % 60 == 0 and stamp + 60 <= time.time() and
                     all(math.isfinite(v) and v > 0 for v in prices.values()) and
                     prices["low"] <= min(prices["open"],prices["close"]) <= max(prices["open"],prices["close"]) <= prices["high"],
                     "BARS_INVALID")
            bars.append(dict(openTime=datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
                             isOpen=False, **prices))
        validate(len({b["openTime"] for b in bars}) == count, "BARS_INVALID")
        bars.sort(key=lambda b:b['openTime'])
        return dict(state='bars_m1',symbol=symbol,bars=bars,rates_ms=(validating-reading)/1e6,
                    candle_validation_ms=(time.monotonic_ns()-validating)/1e6)
    if op == "positions":
        rows = mt.positions_get()
        validate(rows is not None, "POSITIONS_UNAVAILABLE")
        return {"state": "positions", "positions": [dict(ticket=int(x.ticket), position_id=int(x.identifier), symbol=x.symbol, type=int(x.type), volume=x.volume, price=x.price_open, sl=x.sl, tp=x.tp, profit=x.profit) for x in rows]}
    if op == "exposure":
        positions, orders = mt.positions_get(), mt.orders_get()
        check(positions is not None and orders is not None)
        return dict(state="exposure", positions=len(positions), orders=len(orders))
    if op == "ready":
        empty(mt)
        validate(p["symbol"] and mt.symbol_select(p["symbol"], True), "SYMBOL_SELECT_FAILED")
        if p.get("contract_report") is True:
            report = configuration(mt, a, p, require_trade=True)
            report["state"] = "ready"
            return report
        return {"state": "ready"}
    if op in ("snapshot", "probe"):
        return dict(
            login=str(a.login),
            server=a.server,
            balance=a.balance,
            equity=a.equity,
            currency=a.currency,
            connected=True,
            trade_mode=int(a.trade_mode),
            account_trading=bool(getattr(a, "trade_allowed", False)),
            expert_allowed=bool(getattr(a, "trade_expert", False)),
            terminal_trading=bool(getattr(mt.terminal_info(), "trade_allowed", False)),
            python_api=not bool(getattr(mt.terminal_info(), "tradeapi_disabled", True)),
        )
    if op == "status":
        result = status(mt, p)
        if result["state"] == "closed" and c.get("diagnostics"):
            tick = mt.symbol_info_tick(p["symbol"])
            if tick is not None and 0 < tick.bid <= tick.ask and math.isfinite(tick.ask):
                result["observed_quote"] = dict(bid=tick.bid, ask=tick.ask, tick_ms=tick.time_msc)
        if c.get("manual_demo"):
            result.update(balance=a.balance, equity=a.equity)
        return result
    check(op in ("check", "open", "close"))
    close = op == "close"
    pos = None
    if close:
        check(p["role"] == "personal" or (p["role"] == "prop" and
              (c.get("manual_demo") or p.get("emergency_close") is True)))
        pos = position(mt, p)
        if pos is None:
            return status(mt, p)
    report = {}
    if guard:
        validate(mt.symbol_select(p['symbol'],True),'SYMBOL_SELECT_FAILED')
        reason = time_guard_check(mt,p['symbol'],guard,origin)
        if reason:
            return dict(state='time_blocked',submitted=False,time_error=reason)
    try:
        request = prepare(mt, p, pos, report=report, demo=c.get("manual_demo") is True)
    except ValueError as exc:
        if guard and (report.get('stage') in ('NO_TICK','INVALID_QUOTE','TICK_TIME','WAIT_NEW_TICK')
                      or str(exc) in ('TICK_TIME_REGRESSED','TICK_TIME_INVALID','TICK_OFFSET_INVALID')):
            return dict(state='time_blocked',submitted=False,time_error='TICK_TIME_INVALID')
        if c.get("diagnostics") and op == "check":
            details = ("stage", "retcode", "tick_age_seconds", "bid", "ask",
                       "free", "required", "deficit", "sl", "tp", "trade_stops_level",
                       "offset_seconds", "adjusted_age_seconds")
            result = {key: report[key] for key in details if key in report}
            if isinstance(exc, ValidationError):
                result["diagnostic"] = str(exc)
            return dict(result, state="blocked")
        if c.get("chain_demo") and op == "check":
            return dict(state="blocked", stage=report.get("stage","UNKNOWN"),
                        retcode=report.get("retcode"), **{k:report[k] for k in ("free","required","deficit") if k in report})
        raise
    if op == "check":
        return dict(state="ready", **{k:report[k] for k in
                                      ("free", "required", "deficit", "retcode", "sl", "tp", "estimated_loss", "entry_price") if k in report})
    account(mt, c)
    if close:
        check(position(mt, p).ticket == pos.ticket)
    else:
        empty(mt)
        check(
            time.time() < p["deadline"]
            and abs(account(mt, c).balance - p["balance"]) < 0.005
        )
    account(mt, c)
    if not close and "risk_percent" in p:
        funds = account(mt, c)
        validate(math.isfinite(funds.balance) and math.isfinite(funds.equity)
                 and report["estimated_loss"] <= min(funds.balance, funds.equity) * p["risk_percent"] / 100 + 1e-6,
                 "CURRENT_RISK_LIMIT")
    if close and 'guard_limits' in p:
        current = position(mt, p)
        if current is None:
            return status(mt, p)
        limits = p['guard_limits']
        validate(isinstance(limits, dict) and bool(limits)
                 and set(limits) <= {'loss_limit', 'profit_limit'}, 'GUARD_POLICY')
        amounts = {key: Decimal(str(value)) for key, value in limits.items()}
        validate(all(value.is_finite() and value > 0 for value in amounts.values()), 'GUARD_POLICY')
        pnl = Decimal(str(current.profit)) + Decimal(str(current.swap))
        validate(pnl.is_finite(), 'GUARD_PNL')
        triggered = ('loss_limit' in amounts and pnl <= -amounts['loss_limit']) or ('profit_limit' in amounts and pnl >= amounts['profit_limit'])
        if not triggered:
            return dict(state='guard_skipped', submitted=False, pnl=str(pnl))
    if not close and 'daily_gate' in p:
        gate = p['daily_gate']
        try:
            observe, decide, number = daily_functions()
            observed = observe(mt, gate['window'])
            if abs(number(observed['reference_balance']) - number(gate['reference_balance'])) > number('.01'):
                return dict(state='daily_blocked', submitted=False, daily_error='DAILY_REFERENCE_CHANGED')
            daily = decide(gate['policy'], dict(observed, reference_balance=gate['reference_balance']))
            if not daily['approved']:
                return dict(state='daily_blocked', submitted=False, daily_report=daily)
            # History can be slow. Refresh quote/order_check and revalidate the entry
            # deadline, exposure, balance and risk after that read, before any send.
            request = prepare(mt, p, None, report=report, demo=c.get('manual_demo') is True)
            funds = account(mt, c)
            empty(mt)
            final_now = time.time()
            validate(final_now < p['deadline'] and gate['window']['start'] <= final_now < gate['window']['end']
                     and abs(funds.balance - p['balance']) < .005, 'DAILY_ENTRY_CHANGED')
            daily = decide(gate['policy'], dict(observed, reference_balance=gate['reference_balance'], equity=str(funds.equity)))
            if not daily['approved']:
                return dict(state='daily_blocked', submitted=False, daily_report=daily)
            if 'risk_percent' in p:
                validate(report['estimated_loss'] <= min(funds.balance, funds.equity) * p['risk_percent'] / 100 + 1e-6,
                         'CURRENT_RISK_LIMIT')
            if 'max_loss_percent' in gate['policy']:
                remaining = number(gate['reference_balance']) * number(gate['policy']['max_loss_percent']) / 100 - number(daily['drawdown'])
                if number(report['estimated_loss']) > remaining:
                    return dict(state='daily_blocked', submitted=False, daily_error='DAILY_RISK_BUDGET')
        except Exception:
            # This branch runs before order_send. Missing or changed history is a known no-send.
            return dict(state='daily_blocked', submitted=False, daily_error='DAILY_RECHECK_FAILED')
    if guard:
        try:
            reason = time_guard_check(mt,p['symbol'],guard,origin)
            if not reason and time.time() >= p['deadline']:
                reason = 'EXPIRED'
        except Exception:
            reason = 'TIME_SAMPLE_UNAVAILABLE'
        if reason:
            return dict(state='time_blocked',submitted=False,time_error=reason)
    sent = time.time_ns() // 1000000
    send_started = time.monotonic_ns()
    response = mt.order_send(request)
    elapsed = (time.monotonic_ns() - send_started) / 1e6
    check(response is not None)
    record = dict(
        sent_ms=sent, duration_ms=elapsed, price=float(getattr(response, "price", 0)),
        quote={k: report[k] for k in ("bid", "ask", "tick_ms") if k in report},
        code=int(response.retcode),
        order_id=int(response.order),
        deal=int(response.deal),
        volume=float(response.volume),
    )
    if 'tick_read_ms' in report:
        record['tick_read_ms'] = report['tick_read_ms']
    if c.get("diagnostics") and not close:
        record.update(stop_price=request.get("sl", 0), target_price=request.get("tp", 0))
        if record["code"] == 10006 and record["order_id"] == record["deal"] == record["volume"] == 0:
            return dict(record, state="rejected")
    if response.retcode != mt.TRADE_RETCODE_DONE or response.volume != p["volume"]:
        return dict(
            record,
            state=(
                "partial"
                if response.retcode == mt.TRADE_RETCODE_DONE_PARTIAL
                or (0 < response.volume < p["volume"])
                else "unconfirmed"
            ),
        )
    if c.get("manual_demo") or c.get("diagnostics"):
        return confirm_execution(mt, c, p, request, record, close)
    try:
        account(mt, c)
        if close:
            return dict(record, **status(mt, p))
        positions = mt.positions_get()
        check(positions and len(positions) == 1)
        deals = mt.history_deals_get(position=positions[0].identifier)
        check(
            len(deals) == 1
            and deals[0].ticket == response.deal
            and deals[0].order == response.order
            and deals[0].magic == MAGIC
            and deals[0].entry == mt.DEAL_ENTRY_IN
        )
        record["position"] = int(deals[0].position_id)
        if p["role"] == "prop" or "bracket" in p or "guard_loss" in p:
            record.update(stop_price=request["sl"], target_price=request.get("tp", 0))
        check(record["position"] > 0 and record["order_id"] > 0)
        observed = status(mt, dict(p, **record))
        check(observed["state"] == "open")
        return dict(record, state="filled", side=p["side"], id=p["id"])
    except Exception:
        return dict(record, state="unconfirmed")


def process_identity(terminal, expected=None):
    try:
        observed = process_control('terminal_status', terminal, {})
        processes = observed['processes']
        validate(observed.get('state') == 'observed' and isinstance(processes, list),
                 'TERMINAL_INVENTORY_UNVERIFIED')
        validate(len(processes) == 1, 'TERMINAL_NOT_READY' if not processes else 'TERMINAL_AMBIGUOUS')
        current = processes[0]
        validate(type(current.get('pid')) is int and current['pid'] > 0
                 and isinstance(current.get('created'), str) and current['created'].isdigit()
                 and ntpath.normcase(ntpath.normpath(current['path'])) == ntpath.normcase(ntpath.normpath(terminal)),
                 'TERMINAL_IDENTITY_UNVERIFIED')
        validate(expected is None or current == expected, 'TERMINAL_ATTACHMENT_CHANGED')
        return current
    except ValidationError:
        raise
    except Exception:
        raise ValidationError('TERMINAL_INVENTORY_UNVERIFIED') from None


def verify_live_process(expected):
    """Check only the previously verified PID; never enumerate on a warm request."""
    try:
        if 'WindowsProcesses' in globals():
            api = WindowsProcesses()
        else:
            from linux_mt5.bridge.windows_process import WindowsProcesses as API
            api = API()
        current = api.read(expected['pid'])
        validate(current == expected, 'TERMINAL_ATTACHMENT_CHANGED')
    except ValidationError:
        raise
    except Exception:
        raise ValidationError('TERMINAL_INVENTORY_UNVERIFIED') from None


def verify_attachment(mt, terminal, expected, *, warm=False):
    if warm:
        verify_live_process(expected)
    else:
        process_identity(terminal, expected)
    info = mt.terminal_info()
    validate(info is not None, 'TERMINAL_OFFLINE')
    path = getattr(info, 'path', None)
    validate(isinstance(path, str) and ntpath.normcase(ntpath.normpath(path))
             == ntpath.normcase(ntpath.dirname(ntpath.normpath(terminal))), 'TERMINAL_ATTACHMENT_CHANGED')


def run(mt, terminal, c, op, p):
    try:
        expected = process_identity(terminal, c.get('expected_process')) if os.name == 'nt' or 'expected_process' in c else None
        if c.get("manual_demo"):
            try:
                initialized = mt.initialize(terminal, timeout=8000, portable=True)
            finally:
                if expected is not None:
                    process_identity(terminal, expected)
            check(initialized)
            if expected is not None:
                verify_attachment(mt, terminal, expected)
            return execute(mt, c, op, p)
        try:
            initialized = mt.initialize(
                    terminal,
                    login=int(c["login"]),
                    server=c["server"],
                    password=c["password"],
                    timeout=40000 if op == "probe" else 15000,
                    portable=True,
                )
        finally:
            if expected is not None:
                process_identity(terminal, expected)
        if initialized and expected is not None:
            verify_attachment(mt, terminal, expected)
        if op == "probe":
            if not initialized:
                code = mt.last_error()[0]
                return {"failure": "INIT", "code": code if type(code) is int else 0}
            info = mt.terminal_info()
            if not info or not info.connected:
                return {"failure": "TERMINAL_OFFLINE"}
            a = mt.account_info()
            if not a:
                return {"failure": "NO_ACCOUNT"}
            if str(a.login) != c["login"] or a.server != c["server"]:
                return {"failure": "IDENTITY_MISMATCH"}
        if not initialized and c.get("diagnostics"):
            code = mt.last_error()[0]
            return {"failure": "INIT", "code": code if type(code) is int else 0}
        check(initialized)
        return execute(mt, c, op, p)
    except ValidationError as exc:
        if c.get("diagnostics"):
            return {"failure": str(exc)}
        raise
    finally:
        mt.shutdown()


def process_control(operation, terminal, payload):
    if "terminal_lifecycle" in globals():
        return terminal_lifecycle(operation, terminal, payload)
    from linux_mt5.bridge.windows_process import terminal_lifecycle as handler
    return handler(operation, terminal, payload)


def serve():
    mt = None
    connected_identity = None
    connected_process = None
    connection_generation = 0
    for line in iter(lambda: sys.stdin.buffer.readline(32769), b""):
        if len(line) > 32768:
            raise ValueError("WORKER_INPUT")
        terminal, identity, operation, payload = json.loads(line)
        started = time.monotonic_ns()
        if operation=='open':
            if not identity.get('time_guard'):
                print(json.dumps(dict(state='time_blocked',submitted=False,time_error='CLOCK_EVIDENCE_MISSING',
                                      worker_ms=(time.monotonic_ns()-started)/1e6)),flush=True)
                continue
            identity['time_guard_required'] = True
            identity['_time_origin'] = (time.time(),time.monotonic())
        try:
            if operation in ("terminal_status", "terminal_start", "terminal_stop"):
                if operation == "terminal_stop" and mt is not None:
                    mt.shutdown()
                    connected_identity = None
                    connected_process = None
                result = process_control(operation, terminal, payload)
            else:
                guarded = os.name == 'nt' or 'expected_process' in identity
                if mt is None:
                    import MetaTrader5 as mt
                if operation == "terminal_exposure":
                    expected = process_identity(terminal, identity.get('expected_process')) if guarded else None
                    connected_identity = None
                    connected_process = None
                    try:
                        try:
                            initialized = mt.initialize(terminal, timeout=8000, portable=True)
                        finally:
                            if expected is not None:
                                process_identity(terminal, expected)
                        validate(initialized, "MT5_CONNECT")
                        if expected is not None:
                            verify_attachment(mt, terminal, expected)
                        positions, orders = mt.positions_get(), mt.orders_get()
                        validate(positions is not None and orders is not None, "EXPOSURE_UNVERIFIED")
                        result = {"state": "exposure", "positions": len(positions), "orders": len(orders)}
                    finally:
                        mt.shutdown()
                else:
                    requested = (terminal, identity["login"], identity["server"], identity["password"])
                    supplied = identity.get('expected_process')
                    same_session = connected_identity == requested and (not guarded or
                                   (connected_process is not None and (supplied is None or supplied == connected_process)))
                    info = mt.terminal_info() if same_session else None
                    warm = bool(info and info.connected)
                    if warm:
                        expected = connected_process
                    else:
                        # Reconnect only to a currently observed unique process, never
                        # initialize against a missing or changed managed identity.
                        expected = process_identity(terminal, supplied) if guarded else None
                        if connected_identity is not None:
                            mt.shutdown()
                        connected_identity = None
                        connected_process = None
                        try:
                            initialized = mt.initialize(terminal, login=int(identity["login"]), server=identity["server"],
                                                        password=identity["password"], timeout=8000, portable=True)
                        finally:
                            if expected is not None:
                                process_identity(terminal, expected)
                        validate(initialized, 'MT5_CONNECT')
                        connected_identity = requested
                        connected_process = expected
                        connection_generation += 1
                    if expected is not None:
                        verify_attachment(mt, terminal, expected, warm=warm)
                    account(mt, identity, probe=True)
                    result = execute(mt, dict(identity, connection_generation=connection_generation), operation, payload)
        except ValidationError as exc:
            result = {"failure": str(exc)}
            if (str(exc) in ('TERMINAL_OFFLINE', 'IDENTITY_MISMATCH', 'NO_ACCOUNT', 'MT5_CONNECT',
                             'TERMINAL_NOT_READY', 'TERMINAL_AMBIGUOUS', 'TERMINAL_IDENTITY_UNVERIFIED',
                             'TERMINAL_ATTACHMENT_CHANGED', 'TERMINAL_INVENTORY_UNVERIFIED') and mt is not None):
                mt.shutdown()
                connected_identity = None
                connected_process = None
        except ValueError as exc:
            result = {"failure": str(exc) if operation.startswith("terminal_") else "MT5_CALL_UNCONFIRMED"}
        except Exception:
            result = {"failure": "TERMINAL_CONTROL_UNCONFIRMED" if operation.startswith("terminal_") else "MT5_CALL_UNCONFIRMED"}
        result["worker_ms"] = round((time.monotonic_ns() - started) / 1e6, 3)
        print(json.dumps(result, allow_nan=False), flush=True)
    if mt is not None:
        mt.shutdown()


if __name__ == "__main__":
    try:
        import MetaTrader5 as mt
    except Exception:
        sys.exit(3)
    try:
        request = json.loads(sys.stdin.buffer.readline(32768))
    except Exception:
        sys.exit(4)
    try:
        response = run(mt, *request)
    except ValueError:
        sys.exit(2)
    except Exception:
        sys.exit(6)
    try:
        print(json.dumps(response, allow_nan=False), flush=True)
    except Exception:
        sys.exit(5)
