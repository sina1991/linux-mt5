"""Recoverable non-atomic two-account coordinator for the simulator."""
from dataclasses import replace
from ..contracts import require
from .accounts import Accounts
from .mt5 import MT5


class Pair:
    def __init__(self, store):
        self.store, self.mt5 = store, MT5(store)

    def status(self, request_id):
        result = self.store.state("pair:" + request_id)
        require(result is not None and result.get("protocol") != 2, "PAIR_NOT_FOUND", "Unknown pair.")
        return result

    def run(self, intent, personal, *, fault="none", dry_run=False):
        require(intent.account_id != personal, "SAME_ACCOUNT", "Pair accounts must differ.")
        require(len(intent.request_id) <= 100, "INVALID_ID", "Pair request IDs must be <=100 characters.")
        prop_order = replace(intent, request_id=intent.request_id + ":prop")
        personal_order = replace(intent, request_id=intent.request_id + ":personal", account_id=personal,
                                 side="sell" if intent.side == "buy" else "buy")
        require(intent.unit != "price", "PAIR_PRICE_UNSUPPORTED", "Opposite pair needs separate price brackets; use cash or distance for this MVP.")
        payload = {"intent": intent.payload(), "personal": personal, "fault": fault}
        key = "pair:" + intent.request_id
        old = self.store.state(key)
        if old:
            require(old.get("protocol") != 2 and old["payload"] == payload, "REQUEST_CONFLICT", "Pair ID reused with different payload.")
            if old["status"] == "opening" and not dry_run:
                with self.store.transaction():
                    old.update(status="review", reason="interrupted_pair_no_automatic_replay")
                    self.store.set_state(key, old)
            return old | {"replayed": True}
        # Preflight both legs before reserving/submitting; execution rechecks under lock.
        self.mt5.execute(prop_order, dry_run=True)
        self.mt5.execute(personal_order, dry_run=True)
        if dry_run:
            return {"status": "validated", "submitted": False, "request_id": intent.request_id}
        state = {"request_id": intent.request_id, "prop": intent.account_id, "personal": personal,
                 "status": "opening", "payload": payload}
        with self.store.transaction():
            from .emergency import allow_entry
            allow_entry(self.store)
            require(self.store.state(key) is None, "PAIR_EXISTS", "Concurrent pair request; inspect status.")
            Accounts(self.store).idle(intent.account_id)
            Accounts(self.store).idle(personal)
            self.store.set_state(key, state)
            self.store.event("pair.reserved", {"request_id": intent.request_id})
        try:
            prop = self.mt5.execute(prop_order, pair_id=intent.request_id)
            state["prop_result"] = prop
            if prop["status"] == "filled":
                other = self.mt5.execute(personal_order, fault=fault, pair_id=intent.request_id)
                state["personal_result"] = other
                state["status"] = "paired" if other["status"] == "filled" else "review"
            else:
                state["status"] = "rejected" if prop["status"] == "rejected" else "review"
        except Exception:
            state.update(status="review", reason="execution_interrupted")
            with self.store.transaction():
                self.store.set_state(key, state)
                self.store.event("pair.review", {"request_id": intent.request_id})
            raise
        with self.store.transaction():
            self.store.set_state(key, state)
            self.store.event("pair." + state["status"], {"request_id": intent.request_id})
        return state

    def reconcile(self, request_id):
        state = self.status(request_id)
        legs = {role: self.mt5.positions(state[role]) for role in ("prop", "personal")}
        return {"state": state, "positions": legs, "automatic_replay": False}

    def close(self, request_id):
        state = self.status(request_id)
        require(state["status"] in ("paired", "review", "completed"), "PAIR_TRANSITION", "Inspect interrupted opening before closing.")
        for role in ("prop", "personal"):
            expected = "SIM:" + request_id + ":" + role
            for position in self.mt5.positions(state[role]):
                require(position["ticket"] == expected, "POSITION_MISMATCH", "Unexpected position; inspect before closing.")
                self.mt5.close_position(state[role], expected, request_id + ":close:" + role)
        # No observed position is not proof of no execution for unknown broker outcomes.
        unknown = any(state.get(role + "_result", {}).get("status") not in ("filled", "partial", "rejected")
                      for role in ("prop", "personal"))
        state["status"] = "review" if unknown else "completed"
        with self.store.transaction():
            self.store.set_state("pair:" + request_id, state)
            self.store.event("pair." + state["status"], {"request_id": request_id})
        return state
