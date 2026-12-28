"""Target-allocation policies for closed spot candles and paper replay."""
from collections.abc import Sequence
from dataclasses import dataclass
from math import log
from statistics import pstdev
from types import MappingProxyType
from typing import Protocol

from .models import Candle, finite_number


class TargetStrategy(Protocol):
    @property
    def warmup_bars(self) -> int:
        raise NotImplementedError

    def target(self, history: Sequence[Candle]) -> float | None:
        """Return a long allocation in [0, 1], or None to leave holdings alone."""


def _positive_int(name: str, value: int) -> None:
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def _allocation(name: str, value: float) -> None:
    if not 0 < finite_number(name, value) <= 1:
        raise ValueError(f"{name} must be in (0, 1]")


@dataclass(frozen=True, slots=True)
class ChannelBreakout:
    """Enter above the prior highs and exit below the prior lows."""

    entry_bars: int = 20
    exit_bars: int = 10
    allocation: float = 0.5

    def __post_init__(self) -> None:
        _positive_int("entry_bars", self.entry_bars)
        _positive_int("exit_bars", self.exit_bars)
        _allocation("allocation", self.allocation)

    @property
    def warmup_bars(self) -> int:
        return max(self.entry_bars, self.exit_bars) + 1

    def target(self, history: Sequence[Candle]) -> float | None:
        if len(history) < self.warmup_bars:
            return None
        close = history[-1].close
        if close > max(bar.high for bar in history[-self.entry_bars - 1:-1]):
            return self.allocation
        if close < min(bar.low for bar in history[-self.exit_bars - 1:-1]):
            return 0.0
        return None


@dataclass(frozen=True, slots=True)
class VolatilityScaledMomentum:
    """Scale positive trailing momentum by recent per-bar log-return volatility."""

    momentum_bars: int = 48
    volatility_bars: int = 24
    target_volatility: float = 0.01
    max_allocation: float = 0.5

    def __post_init__(self) -> None:
        _positive_int("momentum_bars", self.momentum_bars)
        _positive_int("volatility_bars", self.volatility_bars)
        if self.volatility_bars < 2:
            raise ValueError("volatility_bars must be at least two")
        if finite_number("target_volatility", self.target_volatility) <= 0:
            raise ValueError("target_volatility must be positive")
        _allocation("max_allocation", self.max_allocation)

    @property
    def warmup_bars(self) -> int:
        return max(self.momentum_bars, self.volatility_bars) + 1

    def target(self, history: Sequence[Candle]) -> float | None:
        if len(history) < self.warmup_bars:
            return None
        if history[-1].close <= history[-self.momentum_bars - 1].close:
            return 0.0
        log_prices = [log(bar.close) for bar in history[-self.volatility_bars - 1:]]
        volatility = pstdev(b - a for a, b in zip(log_prices, log_prices[1:]))
        if volatility * self.max_allocation <= self.target_volatility:
            return self.max_allocation
        return self.target_volatility / volatility


@dataclass(frozen=True, slots=True)
class PeriodicRebalance:
    """Restore an allocation every N bars, anchored to the first input bar."""

    every_bars: int = 24
    allocation: float = 0.5

    def __post_init__(self) -> None:
        _positive_int("every_bars", self.every_bars)
        _allocation("allocation", self.allocation)

    @property
    def warmup_bars(self) -> int:
        return 1

    def target(self, history: Sequence[Candle]) -> float | None:
        if history and (len(history) - 1) % self.every_bars == 0:
            return self.allocation
        return None


SPOT_TARGET_STRATEGIES = MappingProxyType({
    "channel-breakout": ChannelBreakout,
    "volatility-momentum": VolatilityScaledMomentum,
    "periodic-rebalance": PeriodicRebalance,
})


def make_target_strategy(name: str, **params) -> TargetStrategy:
    if name not in SPOT_TARGET_STRATEGIES:
        raise ValueError(f"unknown spot allocation strategy {name!r}")
    try:
        return SPOT_TARGET_STRATEGIES[name](**params)
    except TypeError as exc:
        raise ValueError(f"invalid parameter for {name}: {exc}") from exc
