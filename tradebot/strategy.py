"""Causal, educational spot-strategy signals for paper simulations.

Call with *completed* bars in time order, ending at the decision close. A signal
is an event, not a target position: +1 suggests an entry, -1 an exit (never a
short), and 0 does nothing. Fills/risk belong to the simulator, not here. No
strategy is assumed to have positive expected returns.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum
from types import MappingProxyType

from .models import Candle, finite_number


def _positive_int(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")


class Strategy:
    __slots__ = ()

    def signal(self, history: Sequence[Candle]) -> int:
        raise NotImplementedError

    def __call__(self, history: Sequence[Candle]) -> int:
        return self.signal(history)


@dataclass(frozen=True, slots=True)
class BuyAndHold(Strategy):
    """One entry at the first close; never repeatedly add to the position."""

    def signal(self, history: Sequence[Candle]) -> int:
        return int(len(history) == 1)

    def activation_signal(self, history: Sequence[Candle]) -> int:
        """Start a new paper observation after warming up on past bars.

        The simulator calls this exactly once at its first eligible close; the
        ordinary signal stays a one-shot event, even as history grows.
        """
        return int(bool(history))


@dataclass(frozen=True, slots=True)
class SMACrossover(Strategy):
    """Fast average crossing above/below slow; needs slow+1 completed bars."""

    fast: int = 5
    slow: int = 20

    def __post_init__(self) -> None:
        _positive_int("fast", self.fast)
        _positive_int("slow", self.slow)
        if self.fast >= self.slow:
            raise ValueError("fast must be smaller than slow")

    def signal(self, history: Sequence[Candle]) -> int:
        if len(history) <= self.slow:
            return 0
        closes = [bar.close for bar in history[-(self.slow + 1):]]
        # Compare recent and preceding segments. Their ordering is the same as
        # the fast vs. slow mean, with no overlapping terms to cancel. A common
        # scale keeps summation finite even when all input prices are very large.
        def direction(window: list[float]) -> int:
            scale = max(window)
            recent = fsum(x / scale for x in window[-self.fast:]) / self.fast
            older = fsum(x / scale for x in window[:-self.fast]) / (self.slow - self.fast)
            return (recent > older) - (recent < older)

        before, now = direction(closes[:-1]), direction(closes[1:])
        return now if (before <= 0 < now or before >= 0 > now) else 0


@dataclass(frozen=True, slots=True)
class RSIMeanReversion(Strategy):
    """Re-cross a threshold using Cutler RSI, *not* Wilder-smoothed RSI.

    Buy when RSI recovers above oversold, exit when it drops below overbought.
    A flat window is neutral (50). Two complete RSI values require period+2
    closes. Defaults are teaching examples, not optimized recommendations.
    """

    period: int = 14
    oversold: float = 30.0
    overbought: float = 70.0

    def __post_init__(self) -> None:
        _positive_int("period", self.period)
        lo = finite_number("oversold", self.oversold)
        hi = finite_number("overbought", self.overbought)
        if not 0 <= lo < hi <= 100:
            raise ValueError("thresholds must satisfy 0 <= oversold < overbought <= 100")

    @staticmethod
    def _rsi(deltas: list[float]) -> float:
        scale = max(abs(value) for value in deltas)
        if not scale:
            return 50.0
        gains = fsum(value / scale for value in deltas if value > 0)
        losses = fsum(-value / scale for value in deltas if value < 0)
        return 100 * (gains / (gains + losses))

    def signal(self, history: Sequence[Candle]) -> int:
        if len(history) < self.period + 2:
            return 0
        closes = [bar.close for bar in history[-(self.period + 2):]]
        changes = [b - a for a, b in zip(closes, closes[1:])]
        previous, current = self._rsi(changes[:-1]), self._rsi(changes[1:])
        if previous <= self.oversold < current:
            return 1
        if previous >= self.overbought > current:
            return -1
        return 0


STRATEGIES = MappingProxyType({
    "buy-and-hold": BuyAndHold,
    "sma": SMACrossover,
    "rsi": RSIMeanReversion,
})


def make_strategy(name: str, **params) -> Strategy:
    """Construct a named paper strategy; reject misspelled or invalid options."""
    if name not in STRATEGIES:
        raise ValueError(f"unknown strategy {name!r}; choose from {', '.join(STRATEGIES)}")
    try:
        return STRATEGIES[name](**params)
    except TypeError as exc:
        raise ValueError(f"invalid parameter for {name}: {exc}") from exc
