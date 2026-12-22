"""Identity registry, assignment ownership and simulator account monitoring."""
from ..contracts import identifier, require


class Accounts:
    def __init__(self, store):
        self.store = store

    def get(self, account):
        row = self.store.db.execute("SELECT * FROM accounts WHERE id=?", (account,)).fetchone()
        require(row is not None, "ACCOUNT_NOT_FOUND", "Unknown account.")
        return dict(row)

    def list(self):
        return [dict(row) for row in self.store.db.execute("SELECT * FROM accounts ORDER BY id")]

    def add(self, account, login, server):
        identifier(account)
        require(isinstance(login, str) and login.isdigit(), "INVALID_LOGIN", "Login must contain digits.")
        require(server == "SIM", "SIM_ONLY", "Use server SIM. Broker credentials are not accepted in v0.1.")
        with self.store.transaction():
            require(not self.store.db.execute("SELECT 1 FROM accounts WHERE id=? OR (login=? AND server=?)",
                                             (account, login, server)).fetchone(), "ACCOUNT_EXISTS", "Account already registered.")
            self.store.db.execute("INSERT INTO accounts(id,login,server) VALUES(?,?,?)", (account, login, server))
            self.store.event("account.added", {"account_id": account})
        return self.get(account)

    def idle(self, account):
        require(not self.store.db.execute("SELECT 1 FROM positions WHERE account=? AND status='open'", (account,)).fetchone(),
                "ACCOUNT_BUSY", "Account has open positions.")
        for row in self.store.db.execute("SELECT value FROM states WHERE key LIKE 'pair:%'"):
            import json
            pair = json.loads(row[0])
            require(account not in (pair.get("prop"), pair.get("personal")) or pair["status"] in ("completed", "rejected"),
                    "ACCOUNT_RESERVED", "Account belongs to an unresolved pair.")

    def remove(self, account):
        with self.store.transaction():
            self.get(account)
            self.idle(account)
            require(not self.store.db.execute("SELECT 1 FROM positions WHERE account=?", (account,)).fetchone(),
                    "ACCOUNT_HAS_HISTORY", "Retain accounts referenced by position history.")
            self.store.db.execute("DELETE FROM accounts WHERE id=?", (account,))
            self.store.event("account.removed", {"account_id": account})
        return {"account_id": account, "status": "removed"}

    def assign(self, account, terminal):
        with self.store.transaction():
            self.get(account)
            self.idle(account)
            require(self.store.db.execute("SELECT 1 FROM terminals WHERE id=?", (terminal,)).fetchone(),
                    "TERMINAL_NOT_FOUND", "Create terminal first.")
            require(not self.store.db.execute("SELECT 1 FROM accounts WHERE terminal=? AND id<>?", (terminal, account)).fetchone(),
                    "TERMINAL_ASSIGNED", "Terminal already assigned to another account.")
            self.store.db.execute("UPDATE accounts SET terminal=? WHERE id=?", (terminal, account))
            self.store.event("account.assigned", {"account_id": account, "terminal_id": terminal})
        return self.get(account)

    def unassign(self, account):
        with self.store.transaction():
            self.get(account)
            self.idle(account)
            self.store.db.execute("UPDATE accounts SET terminal=NULL WHERE id=?", (account,))
            self.store.event("account.unassigned", {"account_id": account})
        return self.get(account)

    def algo(self, account, enabled):
        with self.store.transaction():
            self.get(account)
            self.store.db.execute("UPDATE accounts SET algo=? WHERE id=?", (int(enabled), account))
            self.store.event("account.algo", {"account_id": account, "enabled": enabled})
        return self.get(account)

    def status(self, account):
        a = self.get(account)
        terminal = self.store.db.execute("SELECT running FROM terminals WHERE id=?", (a["terminal"],)).fetchone()
        return a | {"connected": bool(terminal and terminal[0]), "currency": "USD", "simulated": True,
                    "equity": a["balance"], "equity_model": "fixed_quote_no_mark_to_market"}
