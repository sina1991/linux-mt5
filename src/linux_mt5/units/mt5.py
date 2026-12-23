"""Terminal and position operations against the persistent simulator only."""
import json
from . import latency
from decimal import Decimal
from ..contracts import TradeError, identifier, require
from .accounts import Accounts
from .data import encode
from .risk import Risk


class MT5:
    def __init__(self, store):
        self.store, self.accounts, self.risk = store, Accounts(store), Risk(store)

    def terminals(self):
        return [dict(row) for row in self.store.db.execute("SELECT * FROM terminals ORDER BY id")]

    def terminal(self, action, terminal):
        identifier(terminal)
        with self.store.transaction():
            row = self.store.db.execute("SELECT * FROM terminals WHERE id=?", (terminal,)).fetchone()
            if action == "create":
                require(row is None, "TERMINAL_EXISTS", "Terminal exists.")
                self.store.db.execute("INSERT INTO terminals(id) VALUES(?)", (terminal,))
            else:
                require(row is not None, "TERMINAL_NOT_FOUND", "Unknown terminal.")
                if action == "remove":
                    require(not self.store.db.execute("SELECT 1 FROM accounts WHERE terminal=?", (terminal,)).fetchone(),
                            "TERMINAL_ASSIGNED", "Unassign the terminal before removal.")
                    self.store.db.execute("DELETE FROM terminals WHERE id=?", (terminal,))
                else:
                    require(action in ("start", "stop", "restart"), "INVALID_ACTION", "Unsupported terminal action.")
                    if action in ("stop", "restart"):
                        for account in self.store.db.execute("SELECT id FROM accounts WHERE terminal=?", (terminal,)):
                            self.accounts.idle(account[0])
                    self.store.db.execute("UPDATE terminals SET running=? WHERE id=?", (int(action != "stop"), terminal))
            self.store.event("terminal." + action, {"terminal_id": terminal})
        return {"terminal_id": terminal, "action": action, "simulated": True}

    def connected(self, account):
        a = self.accounts.status(account)
        require(a["connected"], "TERMINAL_OFFLINE", "Assign and start the simulator terminal first.")
        return a

    def positions(self, account=None, history=False):
        if account:
            self.accounts.get(account)
        sql, params = "SELECT * FROM positions WHERE status=?", ["closed" if history else "open"]
        if account:
            sql += " AND account=?"
            params.append(account)
        return [dict(row) for row in self.store.db.execute(sql + " ORDER BY ticket", params)]

    def execute(self, intent, *, dry_run=False, fault="none", pair_id=None):
        require(fault in ("none", "reject", "timeout", "lost-response", "partial"), "INVALID_FAULT", "Unknown simulator fault.")
        payload = encode({"intent": intent.payload(), "fault": fault, "pair_id": pair_id})
        # Simulator state and request receipts share one atomic transaction. A real broker adapter
        # MUST reserve/commit before I/O, then reconcile unknown outcomes; see docs/contracts.md.
        with self.store.transaction():
            existing = self.store.db.execute("SELECT * FROM requests WHERE id=?", (intent.request_id,)).fetchone()
            if existing:
                require(existing["payload"] == payload, "REQUEST_CONFLICT", "Request ID reused with different payload.")
                return json.loads(existing["result"]) | {"replayed": True}
            intent.validate()
            account = self.connected(intent.account_id)
            require(account["algo"], "ALGO_DISABLED", "Enable simulator algo trading first.")
            for pair in self.store.active_pairs():
                if intent.account_id in (pair.get("prop"), pair.get("personal")) and pair["status"] not in ("completed", "rejected"):
                    require(pair.get("request_id") == pair_id, "ACCOUNT_RESERVED", "Account reserved by an unresolved pair.")
            risk_start = latency.monotonic_ns()
            check = self.risk.evaluate(intent, account)
            latency.risk(risk_start)
            if dry_run:
                return {"status": "validated", "submitted": False, "request_id": intent.request_id, "risk": check}
            from .emergency import allow_entry
            allow_entry(self.store)
            result = {"status": "filled", "request_id": intent.request_id, "account_id": intent.account_id, "risk": check}
            if fault == "reject":
                result.update(status="rejected", code="SIM_BROKER_REJECTED")
            elif fault == "timeout":
                result.update(status="unknown", code="SIM_TIMEOUT", retry_allowed=False)
            else:
                volume = Decimal(intent.volume)
                if fault == "partial":
                    require(volume >= Decimal("0.02") and volume % Decimal("0.02") == 0,
                            "FAULT_VOLUME", "Partial-fill scenario needs an even number of 0.01 lots.")
                    volume /= 2
                    result.update(status="partial", filled_volume=str(volume), retry_allowed=False)
                ticket = "SIM:" + intent.request_id
                self.store.db.execute("INSERT INTO positions(ticket,account,symbol,side,volume,entry,sl,tp,request_id) VALUES(?,?,?,?,?,?,?,?,?)",
                                      (ticket, intent.account_id, intent.symbol, intent.side, str(volume), check["entry"], check["sl_price"], check["tp_price"], intent.request_id))
                if fault == "lost-response":
                    result.update(status="unknown", code="SIM_RESPONSE_LOST", retry_allowed=False)
                else:
                    result["ticket"] = ticket
            self.store.db.execute("INSERT INTO requests VALUES(?,?,?)", (intent.request_id, payload, encode(result)))
            self.store.event("order." + result["status"], result)
            return result

    def close_position(self, account, ticket, request_id):
        identifier(request_id)
        payload = encode({"action": "close", "account_id": account, "ticket": ticket})
        with self.store.transaction():
            existing = self.store.db.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
            if existing:
                require(existing["payload"] == payload, "REQUEST_CONFLICT", "Request ID conflict.")
                return json.loads(existing["result"]) | {"replayed": True}
            self.connected(account)
            row = self.store.db.execute("SELECT * FROM positions WHERE ticket=? AND account=?", (ticket, account)).fetchone()
            require(row is not None, "POSITION_NOT_FOUND", "Ticket does not belong to this account.")
            require(row["status"] == "open", "POSITION_CLOSED", "Position already closed.")
            # Exit stays possible with simulator algo disabled. Fixed quote means zero simulated PnL.
            self.store.db.execute("UPDATE positions SET status='closed' WHERE ticket=?", (ticket,))
            result = {"status": "closed", "ticket": ticket, "account_id": account, "request_id": request_id, "pnl": "0"}
            self.store.db.execute("INSERT INTO requests VALUES(?,?,?)", (request_id, payload, encode(result)))
            self.store.event("position.closed", result)
            return result

    def reconcile(self, request_id):
        row = self.store.db.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
        require(row is not None, "REQUEST_NOT_FOUND", "Unknown request.")
        result = json.loads(row["result"])
        position = self.store.db.execute("SELECT * FROM positions WHERE request_id=?", (request_id,)).fetchone()
        return {"request": result, "position": dict(position) if position else None,
                "resolution": "position_observed" if position else "unresolved", "resend": False}
