"""Execution gate and personal guard; this is a deliberately bounded simulator policy."""
from decimal import Decimal
from ..contracts import positive, require


def guard_limits(loss_limit=None, profit_limit=None):
    limits = {name: str(positive(value, name)) for name, value in
              (('loss_limit', loss_limit), ('profit_limit', profit_limit)) if value is not None}
    require(bool(limits), 'GUARD_POLICY', 'Provide a loss limit, profit limit, or both.')
    return limits


def guard_decision(pnl, limits):
    value = Decimal(str(pnl))
    require(value.is_finite(), 'INVALID_NUMBER', 'PnL must be finite.')
    limits = guard_limits(limits.get('loss_limit'), limits.get('profit_limit'))
    reason = ('loss_limit' if 'loss_limit' in limits and value <= -Decimal(limits['loss_limit']) else
              'profit_limit' if 'profit_limit' in limits and value >= Decimal(limits['profit_limit']) else None)
    return {'close_required': reason is not None, 'reason': reason, 'pnl': str(value)}

ENTRY = Decimal("1.10000")
CONTRACT = Decimal("100000")
STEP = Decimal("0.00001")


class Risk:
    def __init__(self, store):
        self.store = store

    def evaluate(self, intent, account):
        intent.validate()
        require(intent.symbol == "EURUSD", "UNSUPPORTED_SYMBOL", "Simulator supports EURUSD only.")
        volume = positive(intent.volume, "volume")
        require(volume <= Decimal("1") and volume % Decimal("0.01") == 0,
                "VOLUME_LIMIT", "Simulator volume must be 0.01..1.00 in steps of 0.01 lots.")
        sl, tp = positive(intent.sl, "sl"), positive(intent.tp, "tp")
        sign = Decimal(1 if intent.side == "buy" else -1)
        if intent.unit == "cash":
            stop_distance, take_distance = sl / (volume * CONTRACT), tp / (volume * CONTRACT)
        elif intent.unit == "distance":
            stop_distance, take_distance = sl, tp
        else:
            stop_distance, take_distance = (ENTRY - sl) * sign, (tp - ENTRY) * sign
        stop, take = ENTRY - sign * stop_distance, ENTRY + sign * take_distance
        require(stop_distance > 0 and take_distance > 0 and stop > 0 and take > 0,
                "BRACKET_SIDE", "SL/TP must be on the correct side of the entry.")
        require(stop % STEP == 0 and take % STEP == 0, "PRICE_GRID", "SL/TP must fit simulator tick size 0.00001.")
        loss = stop_distance * volume * CONTRACT
        require(loss <= Decimal(account["balance"]) * Decimal("0.02"), "RISK_LIMIT", "Stop loss exceeds 2% simulator balance.")
        count = self.store.db.execute("SELECT count(*) FROM positions WHERE account=? AND status='open'", (account["id"],)).fetchone()[0]
        require(count == 0, "POSITION_LIMIT", "Simulator permits one open position per account.")
        return {"approved": True, "entry": str(ENTRY), "sl_price": str(stop), "tp_price": str(take),
                "estimated_loss": str(loss), "currency": "USD", "policy": "sim-v1-fixed-quote"}

    def guard(self, account, pnl, loss_limit):
        require(Decimal(str(pnl)).is_finite(), "INVALID_NUMBER", "PnL must be finite.")
        return {"account_id": account, "close_required": Decimal(str(pnl)) <= -positive(loss_limit, "loss_limit"),
                "evaluation_only": True}


class BrokerRisk:
    """Broker policy uses account currency and observed funds, never simulator fixtures."""
    def budget(self, account, percent):
        percent = positive(percent, "risk_percent")
        require(percent <= 100, "RISK_POLICY", "risk_percent must be <=100.")
        balance = positive(account.get("balance"), "balance")
        equity = positive(account.get("equity"), "equity")
        return min(balance, equity) * percent / 100

    def approve(self, report, budget):
        require(report.get("state") == "ready", "BROKER_CHECK", "Broker preflight did not approve this order.")
        require(float(report.get("deficit", 0)) <= 0, "MARGIN_LIMIT", "Insufficient free margin.")
        loss = positive(report.get("estimated_loss"), "estimated_loss")
        require(loss <= budget, "RISK_LIMIT", "Broker-estimated SL exceeds configured risk budget.")
        return {"approved": True, "estimated_loss": str(loss), "budget": str(budget)}
