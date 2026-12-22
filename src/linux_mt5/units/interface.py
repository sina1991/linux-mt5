"""JSON dashboard snapshot. Web rendering is deliberately a separate later adapter."""
from .accounts import Accounts
from .mt5 import MT5
from .phase import Phase


def snapshot(store):
    return {"accounts": [Accounts(store).status(a["id"]) for a in Accounts(store).list()],
            "terminals": MT5(store).terminals(), "positions": MT5(store).positions(),
            "phases": [Phase(store).status(i) for i in (1, 2, 3)], "events": store.events(10),
            "presentation": "json", "web_ui_available": False}
