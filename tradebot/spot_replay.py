"""Cost-aware allocation replay using next-open spot fills and cash only."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from math import fsum, isclose

from .backtest import EquityPoint, Trade, _checked_amount, _History
from .models import Candle, finite_number
from .spot_strategies import TargetStrategy


@dataclass(frozen=True, slots=True)
class SpotReplayConfig:
    initial_cash: float = 10_000.0
    fee_bps: float = 10.0
    slippage_bps: float = 5.0
    min_notional: float = 0.0

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            object.__setattr__(self, name, finite_number(name, getattr(self, name)))
        if self.initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        if not (0 <= self.fee_bps < 10_000 and 0 <= self.slippage_bps < 10_000):
            raise ValueError("fees and slippage must be in [0,10000) basis points")
        if self.min_notional < 0:
            raise ValueError("min_notional must not be negative")


@dataclass(frozen=True, slots=True)
class SpotReplayResult:
    initial_cash: float
    final_equity: float
    cash: float
    quantity: float
    total_return: float
    max_drawdown: float
    total_fees: float
    total_slippage: float
    traded_notional: float
    trades: tuple[Trade, ...]
    equity_curve: tuple[EquityPoint, ...]


def _fill_target(
    bar: Candle, signal_time: datetime, target: float, cash: float,
    quantity: float, cfg: SpotReplayConfig,
) -> tuple[float, float, Trade | None, float]:
    exposure = _checked_amount(quantity * bar.open)
    equity = _checked_amount(cash + exposure)
    desired = target * equity
    if target > 0 and isclose(desired, exposure, rel_tol=1e-12, abs_tol=0):
        return cash, quantity, None, 0.0
    if exposure == desired and (target != 0 or quantity == 0):
        return cash, quantity, None, 0.0

    buy = desired > exposure
    slip = cfg.slippage_bps / 10_000
    fee_rate = cfg.fee_bps / 10_000
    price_factor = 1 + slip if buy else 1 - slip
    price = _checked_amount(bar.open * price_factor)
    if price == 0:
        raise ValueError("execution price is below the finite numeric range")
    friction = slip + price_factor * fee_rate
    # Solve for the trade at the open reference price, including the reduction
    # in portfolio value from both fee and slippage.
    if buy:
        at_open = min((desired - exposure) / (1 + target * friction),
                      cash / (1 + friction))
        units = _checked_amount(at_open / bar.open)
    elif target == 0:
        units = quantity
    else:
        at_open = min((exposure - desired) / (1 - target * friction), exposure)
        units = min(quantity, at_open / bar.open)

    notional = _checked_amount(units * price)
    if notional == 0 or notional < cfg.min_notional:
        return cash, quantity, None, 0.0
    fee = notional * fee_rate
    slippage = units * bar.open * slip
    if buy:
        cash = max(0.0, cash - notional - fee)
        quantity = _checked_amount(quantity + units)
    else:
        cash = _checked_amount(cash + (notional - fee))
        quantity -= units
    fill = Trade(signal_time, bar.timestamp, "buy" if buy else "sell",
                 price, units, fee, cash)
    return cash, quantity, fill, slippage


def run_spot_replay(
    candles: Iterable[Candle], strategy: TargetStrategy,
    config: SpotReplayConfig | None = None,
) -> SpotReplayResult:
    """Replay one contiguous series of completed bars in time order."""
    cfg = SpotReplayConfig() if config is None else config
    if not isinstance(cfg, SpotReplayConfig):
        raise TypeError("config must be SpotReplayConfig")
    warmup = strategy.warmup_bars
    if type(warmup) is not int or warmup < 1:
        raise ValueError("strategy warmup_bars must be a positive integer")

    cash, quantity = cfg.initial_cash, 0.0
    peak, drawdown = cash, 0.0
    history: list[Candle] = []
    trades: list[Trade] = []
    marks: list[EquityPoint] = []
    slippage_costs: list[float] = []
    interval = None
    pending = None
    for bar in candles:
        if not isinstance(bar, Candle):
            raise ValueError("expected completed Candle instances")
        if history:
            gap = bar.timestamp - history[-1].timestamp
            if gap.total_seconds() <= 0 or (interval is not None and gap != interval):
                raise ValueError("candles must be contiguous and strictly increasing")
            interval = gap
            if pending is not None:
                cash, quantity, fill, slippage = _fill_target(
                    bar, history[-1].timestamp, pending, cash, quantity, cfg
                )
                if fill is not None:
                    trades.append(fill)
                    slippage_costs.append(slippage)

        equity = _checked_amount(cash + quantity * bar.close)
        marks.append(EquityPoint(bar.timestamp, equity))
        peak = max(peak, equity)
        drawdown = max(drawdown, (peak - equity) / peak)
        history.append(bar)
        if len(history) >= warmup:
            pending = strategy.target(_History(history))
            if pending is not None:
                pending = finite_number("target allocation", pending)
                if not 0 <= pending <= 1:
                    raise ValueError("target allocation must be in [0, 1]")

    if not marks:
        raise ValueError("at least one completed candle is required")
    final_equity = marks[-1].equity
    try:
        fees = fsum(trade.fee for trade in trades)
        slippage = fsum(slippage_costs)
        notional = fsum(trade.price * trade.quantity for trade in trades)
    except OverflowError as exc:
        raise ValueError("simulation exceeds finite numeric range") from exc
    return SpotReplayResult(
        cfg.initial_cash, final_equity, cash, quantity,
        _checked_amount(final_equity / cfg.initial_cash - 1), drawdown,
        fees, slippage, notional, tuple(trades), tuple(marks),
    )
