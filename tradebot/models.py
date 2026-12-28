"""Validated, immutable OHLCV observations. No network or brokerage objects."""
from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite


def finite_number(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    try:
        out = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} is out of range") from exc
    if not isfinite(out):
        raise ValueError(f"{name} must be finite")
    return out


@dataclass(frozen=True, slots=True)
class Candle:
    """One completed bar; timestamp is an aware bar identifier, normalized to UTC."""
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

    def __post_init__(self) -> None:
        if not isinstance(self.timestamp, datetime) or self.timestamp.utcoffset() is None:
            raise ValueError("timestamp must be a timezone-aware datetime")
        object.__setattr__(self, "timestamp", self.timestamp.astimezone(timezone.utc))
        for name in ("open", "high", "low", "close", "volume"):
            value = finite_number(name, getattr(self, name))
            if value < 0 or (name != "volume" and value == 0):
                raise ValueError(f"{name} is outside its allowed range")
            object.__setattr__(self, name, value)
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close):
            raise ValueError("OHLC inconsistent: open and close must be within low/high")
