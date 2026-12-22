"""Closed-M1 signal detector ported from the pinned Two Sides legacy ref.

Only pure parsing/detection functions are migrated; no network or order adapter.
"""
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
import math

class FeedPending(ValueError):
    """Retryable absence of a usable market snapshot."""


class FeedRejected(ValueError):
    """Feed response that requires operator attention."""


def parse(raw):
    if type(raw["isOpen"]) is not bool:
        raise ValueError("invalid state")
    dt = datetime.fromisoformat(raw["openTime"].replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.microsecond or dt.timestamp() % 60:
        raise ValueError("invalid M1 time")
    bar = dict(time=int(dt.timestamp()), is_open=raw["isOpen"])
    for k in ("open", "high", "low", "close"):
        if isinstance(raw[k], bool):
            raise ValueError("boolean price")
        n = float(raw[k])
        if not math.isfinite(n) or n <= 0:
            raise ValueError("invalid price")
        bar[k] = n
    if not all(bar["low"] <= bar[k] <= bar["high"] for k in ("open", "close")):
        raise ValueError("invalid range")
    return bar


def is_spike(bar, bull):
    height = bar["high"] - bar["low"]
    body = bar["close"] - bar["open"]
    edge = bar["close"] - bar["low"] if bull else bar["high"] - bar["close"]
    return height > 0 and (body if bull else -body) / height >= 0.6 and edge / height >= 0.75


def build(rows, now, strategy="immediate"):
    if strategy not in ("immediate", "spike"):
        raise ValueError("Unknown strategy")
    minutes = 1 if strategy == "spike" else 3
    if not isinstance(rows, list) or len(rows) > 31:
        raise FeedPending("M1_INVALID_BATCH")
    if len(rows) < minutes:
        raise FeedPending("M1_PENDING")
    try:
        bars = sorted(map(parse, rows), key=lambda x: x["time"])
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise FeedPending("M1_INVALID_BAR") from exc
    if len(set(c["time"] for c in bars)) != len(bars) or any(
        c["is_open"] for c in bars[:-1]
    ) or bars[-1]["time"] > now:
        raise FeedPending("M1_INCONSISTENT")
    closed = [c for c in bars if not c["is_open"]][-minutes:]
    end = int(now // 60) * 60
    if [c["time"] for c in closed] != list(range(end - 60 * minutes, end, 60)):
        raise FeedPending("M1_PENDING")
    events = []
    if strategy == "spike":
        bar = closed[0]
        bull = bar["close"] > bar["open"]
        if is_spike(bar, bull):
            events.append(dict(kind="spike", strategy=strategy, qualified=True,
                               direction="bull" if bull else "bear", confirmed_at=end,
                               impulse_time=bar["time"]))
    else:
        a, b, c = closed
        bull = c["low"] > a["high"]
        bear = c["high"] < a["low"]
        if (bull or bear) and is_spike(b, bull):
            events.append(dict(kind="p_gap", strategy=strategy, qualified=True,
                               direction="bull" if bull else "bear", confirmed_at=end,
                               first_time=a["time"], impulse_time=b["time"], third_time=c["time"]))
    return dict(strategy=strategy, candles=closed, events=events)


def signal(payload, now, strategy="immediate"):
    if strategy not in ("immediate", "spike") or payload["strategy"] != strategy:
        raise ValueError("Unexpected signal strategy")
    fields = ("impulse_time",) if strategy == "spike" else ("first_time", "impulse_time", "third_time")
    kind = "spike" if strategy == "spike" else "p_gap"
    closed = [c for c in payload["candles"] if c["is_open"] in (0, False)]
    if len(closed) < len(fields):
        return None
    stamps = [c["time"] for c in closed[-len(fields):]]
    t = stamps[-1]
    if (
        type(t) != int
        or t % 60
        or stamps != list(range(t - 60 * (len(fields) - 1), t + 60, 60))
        or not t + 60 <= now < t + 120
    ):
        return None
    matches = [
        e
        for e in payload["events"]
        if e.get("qualified") is True
        and e.get("kind", "p_gap") == kind
        and e.get("strategy", "immediate") == strategy
        and e.get("confirmed_at") == t + 60
        and [e.get(key) for key in fields] == stamps
    ]
    if len(matches) != 1:
        return None
    return t + 60, {"bull": "BUY", "bear": "SELL"}[matches[0]["direction"]]

EUROPE_OPEN = time(8)
US_CLOSE = time(17)
LONDON = ZoneInfo('Europe/London')
NEW_YORK = ZoneInfo('America/New_York')


def trading_session(timestamp):
    now = datetime.fromtimestamp(timestamp, timezone.utc)
    day = now.astimezone(LONDON).date()
    opened = datetime.combine(day, EUROPE_OPEN, LONDON)
    closed = datetime.combine(day, US_CLOSE, NEW_YORK)
    return dict(day=day.isoformat(), opens=opened.timestamp(), closes=closed.timestamp(),
                active=day.weekday() < 5 and opened <= now < closed,
                weekday=day.weekday() < 5)
