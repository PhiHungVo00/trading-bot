"""Single-instrument, long-only research simulation; there is no order-submission API."""
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from math import fsum, isfinite
from operator import index as as_index
from typing import Protocol

from .models import Candle, finite_number


class Strategy(Protocol):
    def signal(self, history: Sequence[Candle]) -> int: ...


class _History(Sequence[Candle]):
    """Fixed-length read-only prefix. Slicing copies only the requested window."""
    __slots__ = ("_bars", "_end")

    def __init__(self, bars: list[Candle]) -> None:
        self._bars = bars
        self._end = len(bars)

    def __len__(self):
        return self._end

    def __getitem__(self, i):
        if isinstance(i, slice):
            return tuple(self._bars[j] for j in range(*i.indices(self._end)))
        j = as_index(i)
        if j < 0:
            j += self._end
        if not 0 <= j < self._end:
            raise IndexError(i)
        return self._bars[j]


@dataclass(frozen=True, slots=True)
class BacktestConfig:
    initial_cash: float = 10_000.0
    fee_bps: float = 10.0
    slippage_bps: float = 5.0
    allocation: float = 0.25
    min_notional: float = 0.0

    def __post_init__(self):
        for name in self.__dataclass_fields__:
            object.__setattr__(self, name, finite_number(name, getattr(self, name)))
        if self.initial_cash <= 0 or not 0 < self.allocation <= 1:
            raise ValueError("initial_cash must be positive; allocation must be in (0,1]")
        if not (0 <= self.fee_bps < 10_000 and 0 <= self.slippage_bps < 10_000):
            raise ValueError("fees and slippage must be in [0,10000) basis points")
        if self.min_notional < 0:
            raise ValueError("min_notional must not be negative")


@dataclass(frozen=True, slots=True)
class Trade:
    signal_timestamp: datetime
    timestamp: datetime
    side: str
    price: float
    quantity: float
    fee: float
    cash_after: float


@dataclass(frozen=True, slots=True)
class EquityPoint:
    timestamp: datetime
    equity: float


@dataclass(frozen=True, slots=True)
class BacktestResult:
    initial_cash: float
    final_equity: float
    cash: float
    quantity: float
    total_return: float
    max_drawdown: float
    total_fees: float
    closed_trades: int
    trades: tuple[Trade, ...]
    equity_curve: tuple[EquityPoint, ...]

    def to_dict(self) -> dict:
        """JSON-ready; returns and drawdown are fractions, not percentage points."""
        def row(obj):
            return {
                k: v.isoformat() if isinstance(v, datetime) else v
                for k, v in asdict(obj).items()
            }
        return {
            **{k: getattr(self, k) for k in self.__dataclass_fields__
               if k not in ("trades", "equity_curve")},
            "trades": [row(t) for t in self.trades],
            "equity_curve": [row(p) for p in self.equity_curve],
        }


def _checked_amount(x: float) -> float:
    if not isfinite(x):
        raise ValueError("simulation exceeds finite numeric range")
    return x


def simulate_fill(
    bar: Candle, signal_timestamp: datetime, pending: int,
    cash: float, quantity: float, cfg: BacktestConfig,
) -> tuple[float, float, Trade | None]:
    """Apply at most one simulated spot fill to validated portfolio state.

    Use only with a signal from an earlier bar. Fees are charged on notional
    and included in the buy allocation. No order is ever sent to a broker.
    """
    if type(pending) is not int or pending not in (-1, 0, 1):
        raise ValueError("invalid pending signal")
    if signal_timestamp >= bar.timestamp:
        raise ValueError("signal must precede the execution bar")
    cash = finite_number("cash", cash)
    quantity = finite_number("quantity", quantity)
    if cash < 0 or quantity < 0:
        raise ValueError("spot portfolio balances cannot be negative")
    rate, slip = cfg.fee_bps / 10_000, cfg.slippage_bps / 10_000
    if pending == 1 and quantity == 0:
        price = _checked_amount(bar.open * (1 + slip))
        budget = cash * cfg.allocation
        notional = budget / (1 + rate)
        units = _checked_amount(notional / price)
        if units > 0 and notional >= cfg.min_notional:
            new_cash = cash - budget
            fill = Trade(signal_timestamp, bar.timestamp, "buy", price, units,
                         notional * rate, new_cash)
            return new_cash, units, fill
    elif pending == -1 and quantity > 0:
        price = _checked_amount(bar.open * (1 - slip))
        notional = _checked_amount(quantity * price)
        if notional > 0 and notional >= cfg.min_notional:
            fee = notional * rate
            new_cash = _checked_amount(cash + (notional - fee))
            fill = Trade(signal_timestamp, bar.timestamp, "sell", price, quantity,
                         fee, new_cash)
            return new_cash, 0.0, fill
    return cash, quantity, None


def run_backtest(
    candles: Iterable[Candle],
    strategy: Callable[[Sequence[Candle]], int] | Strategy,
    config: BacktestConfig | None = None,
) -> BacktestResult:
    """Evaluate closed bars; execute signals at the following bar's open only.

    +1 opens a fractional long when flat; -1 sells an existing long; 0 holds.
    No pyramiding, leverage or shorting. Fees are in quote currency; allocation
    includes entry fees. Open quotes are assumed executable; final volume is not
    known at open, so it does not gate fills. No intrabar liquidity model. An
    order below min_notional or a final-bar signal cannot fill or be carried.
    Equity/drawdown use closing marks; an open position is not force-liquidated.
    Both trade timestamps identify bars, not observed wall-clock execution times.
    """
    cfg = BacktestConfig() if config is None else config
    if not isinstance(cfg, BacktestConfig):
        raise TypeError("config must be BacktestConfig")
    decide = getattr(strategy, "signal", strategy)
    if not callable(decide):
        raise TypeError("strategy must be callable or expose signal(history)")
    cash, quantity = cfg.initial_cash, 0.0
    peak, drawdown, pending = cash, 0.0, 0
    history: list[Candle] = []
    trades: list[Trade] = []
    marks: list[EquityPoint] = []
    for bar in candles:
        if not isinstance(bar, Candle):
            raise ValueError("candles must contain Candle instances")
        if history and bar.timestamp <= history[-1].timestamp:
            raise ValueError("candles must have strictly increasing, unique timestamps")
        if history:
            cash, quantity, fill = simulate_fill(
                bar, history[-1].timestamp, pending, cash, quantity, cfg
            )
            if fill is not None:
                trades.append(fill)
        equity = _checked_amount(cash + quantity * bar.close)
        marks.append(EquityPoint(bar.timestamp, equity))
        peak = max(peak, equity)
        drawdown = max(drawdown, (peak - equity) / peak)
        history.append(bar)
        pending = decide(_History(history))
        if type(pending) is not int or pending not in (-1, 0, 1):
            raise ValueError("strategy must return integer -1 (sell), 0 (hold), or 1 (buy)")
    if not marks:
        raise ValueError("at least one completed candle is required")
    equity = marks[-1].equity
    return BacktestResult(
        cfg.initial_cash, equity, cash, quantity,
        _checked_amount(equity / cfg.initial_cash - 1), drawdown,
        fsum(t.fee for t in trades), sum(t.side == "sell" for t in trades),
        tuple(trades), tuple(marks),
    )
