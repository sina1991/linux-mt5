"""Manual signal source for contract and pipeline testing, not an investment algorithm."""
from ..contracts import require


class Strategy:
    def signal(self, side, symbol):
        require(side in ("buy", "sell") and symbol == "EURUSD", "INVALID_SIGNAL", "Use buy/sell on simulator EURUSD.")
        return {"schema_version": "1.0", "source": "manual", "side": side, "symbol": symbol,
                "action": "entry", "execution": False}
