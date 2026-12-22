"""Versioned domain contracts. No broker or shell dependencies."""
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
import re
import time

SCHEMA_VERSION = "1.0"


class TradeError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(message)


def require(condition, code, message):
    if not condition:
        raise TradeError(code, message)


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value),
            "INVALID_ID", "Use 1-128 letters, digits, dot, colon, dash or underscore.")
    return value


def positive(value, name):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise TradeError("INVALID_NUMBER", f"{name} must be a positive finite number.") from None
    require(number.is_finite() and number > 0, "INVALID_NUMBER", f"{name} must be positive and finite.")
    return number


@dataclass(frozen=True)
class OrderIntent:
    request_id: str
    account_id: str
    symbol: str
    side: str
    volume: str
    sl: str
    tp: str
    unit: str
    expires_at: float
    schema_version: str = SCHEMA_VERSION

    def validate(self, now=None):
        identifier(self.request_id)
        identifier(self.account_id)
        require(self.schema_version == SCHEMA_VERSION, "SCHEMA_VERSION", "Unsupported contract version.")
        require(self.side in ("buy", "sell"), "INVALID_SIDE", "Side must be buy or sell.")
        require(isinstance(self.symbol, str) and 0 < len(self.symbol) <= 128 and all(ord(c) >= 32 for c in self.symbol), "INVALID_SYMBOL", "Invalid broker symbol.")
        require(self.unit in ("cash", "price", "distance"), "INVALID_UNIT", "Use cash, price or distance.")
        for name in ("volume", "sl", "tp"):
            positive(getattr(self, name), name)
        require(isinstance(self.expires_at, (int, float)) and 0 < self.expires_at < float("inf"),
                "INVALID_EXPIRY", "expires_at must be finite Unix seconds.")
        require(self.expires_at > (time.time() if now is None else now), "EXPIRED", "Order expired.")
        return self

    def payload(self):
        result = asdict(self)
        for key in ("volume", "sl", "tp"):
            result[key] = str(positive(result[key], key).normalize())
        return result
