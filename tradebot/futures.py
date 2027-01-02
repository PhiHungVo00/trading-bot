"""Offline, single-position simulation of a linear, quote-settled perpetual.

This is *not* an exchange liquidation calculator: collateral is isolated,
there are no risk tiers, insurance-fund credits, partial liquidations, margin
top-ups, order books or volume constraints. Maintenance breach forfeits the
entire isolated balance. No order-submission API or network access.
"""
from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol

from .backtest import EquityPoint, Strategy, _History
from .models import Candle, finite_number
from .futures_lot import SyntheticContract


def _utc(ts, label):
    if not isinstance(ts, datetime) or ts.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")
    return ts.astimezone(timezone.utc)


def _amount(x):
    return finite_number("simulation amount", x)


def next_open_after(when: datetime, step: timedelta, *, origin: datetime | None = None) -> datetime:
    """First open on the given fixed-duration grid *strictly* after when.

    The paper ledger uses the UTC epoch grid; a research dataset can specify
    its first bar as the grid origin. A coincident opening timestamp is never
    assumed executable after observing the close.
    """
    when = _utc(when, "observation")
    base = datetime(1970, 1, 1, tzinfo=timezone.utc) if origin is None else _utc(origin, "origin")
    if not isinstance(step, timedelta) or step <= timedelta(0):
        raise ValueError("step must be a positive timedelta")
    return base + ((when - base) // step + 1) * step


@dataclass(frozen=True, slots=True)
class FuturesConfig:
    """Units: fees/slippage in bps; allocation, maintenance, drawdown as fractions."""
    initial_cash: float = 10_000
    leverage: float = 2
    allocation: float = .10
    fee_bps: float = 5
    slippage_bps: float = 5
    maintenance_margin: float = .005
    max_drawdown: float = .20

    def __post_init__(self):
        for name in self.__dataclass_fields__:
            object.__setattr__(self, name, finite_number(name, getattr(self, name)))
        if self.initial_cash <= 0 or not 1 <= self.leverage <= 10:
            raise ValueError("initial_cash must be positive and leverage must be 1–10")
        if not 0 < self.allocation <= 1 or not 0 < self.max_drawdown <= 1:
            raise ValueError("allocation and max_drawdown must be fractions in (0,1]")
        if not 0 <= self.fee_bps < 10_000 or not 0 <= self.slippage_bps < 10_000:
            raise ValueError("fees and slippage must be in [0,10000) bps")
        if not 0 <= self.maintenance_margin < 1 / self.leverage:
            raise ValueError("maintenance must be below the initial margin rate")
        if self.maintenance_margin + self.fee_bps / 10_000 >= 1 / self.leverage:
            raise ValueError("maintenance plus estimated exit fee exceeds initial margin rate")


class _Funding(Protocol):
    timestamp: datetime
    rate: float
    mark_price: float


@dataclass(frozen=True, slots=True)
class FundingEvent:
    """Actual settlement instant, signed decimal rate, and its reference mark."""
    timestamp: datetime
    rate: float
    mark_price: float

    def __post_init__(self):
        object.__setattr__(self, "timestamp", _utc(self.timestamp, "funding timestamp"))
        for field in ("rate", "mark_price"):
            object.__setattr__(self, field, finite_number(field, getattr(self, field)))
        if self.mark_price <= 0 or abs(self.rate) > 1:
            raise ValueError("funding mark must be positive and |rate| <= 1")


@dataclass(frozen=True, slots=True)
class FuturesFill:
    # Timestamp identifies the bar, not an observed precise intrabar fill time.
    timestamp: datetime
    action: str
    direction: int
    quantity: float
    price: float
    fee: float
    net_pnl: float | None
    reason: str


@dataclass(frozen=True, slots=True)
class FuturesResult:
    initial_cash: float
    final_equity: float
    total_return: float
    max_drawdown: float
    fees_paid: float
    funding_net: float
    liquidations: int
    closed_trades: int
    win_rate: float | None
    halted: bool
    halt_reason: str | None
    open_direction: int
    mark_source: str
    funding_events: int
    trades: tuple[FuturesFill, ...]
    equity_curve: tuple[EquityPoint, ...]
    observation_lag_seconds: float | None = None
    observation_start: datetime | None = None
    synthetic_contract: SyntheticContract | None = None
    entry_rejections: tuple[dict, ...] = ()

    def to_dict(self):
        def rows(items):
            return [{**asdict(item), "timestamp": item.timestamp.isoformat()} for item in items]
        result = {**{k: getattr(self, k) for k in self.__dataclass_fields__
                     if k not in ("trades", "equity_curve", "observation_lag_seconds", "observation_start",
                                  "synthetic_contract", "entry_rejections")},
                  "trades": rows(self.trades), "equity_curve": rows(self.equity_curve)}
        if self.observation_lag_seconds is not None:
            result.update(execution_policy="observed-lag-strict-next-open",
                          observation_lag_seconds=self.observation_lag_seconds,
                          observation_start=(self.observation_start.isoformat()
                                             if self.observation_start is not None else None))
        if self.synthetic_contract is not None:
            result.update(synthetic_contract=self.synthetic_contract.to_dict(),
                          entry_rejections=list(self.entry_rejections))
        return result


@dataclass(slots=True)
class _Position:
    side: int
    size: float  # absolute quantity
    entry: float
    collateral: float  # including accumulated funding
    budget: float  # entry margin + entry fee reserved at position creation

    def margin_equity(self, mark):
        return _amount(self.collateral + self.side * self.size * (mark - self.entry))


class _Account:
    def __init__(self, cfg: FuturesConfig, contract=None):
        self.cfg = cfg
        self.contract = contract
        self.entry_rejections = []
        self.cash = cfg.initial_cash
        self.peak = cfg.initial_cash
        self.drawdown = self.fees = self.funding_net = 0.
        self.nfund = self.liquidations = self.closed = self.wins = 0
        self.halt: str | None = None
        self.pos: _Position | None = None
        self.fills: list[FuturesFill] = []

    def enter(self, when, px, side, mark):
        c = self.cfg
        budget = self.cash * c.allocation
        fee_rate = c.fee_bps / 10_000
        price = _amount(px * (1 + side * c.slippage_bps / 10_000))
        # Size from entry notional and reserve the opening fee within the budget.
        notional = _amount(budget / (1 / c.leverage + fee_rate))
        fee = notional * fee_rate
        size = _amount(notional / price)
        if self.contract is not None:
            size = self.contract.quantity(size, mark)
            notional = size * price
            fee = notional * fee_rate
            used = notional / c.leverage + fee
            if size <= 0 or used > budget:
                self.entry_rejections.append({"timestamp": when.isoformat(),
                                              "reason": "synthetic-lot-or-notional"})
                return
            budget = used  # do not reserve unused margin after rounding down
        if size <= 0:
            raise ValueError("entry quantity out of numeric range")
        self.cash = _amount(self.cash - budget)
        self.fees = _amount(self.fees + fee)
        self.pos = _Position(side, size, price, _amount(budget - fee), budget)
        self.fills.append(FuturesFill(when, "open", side, size, price, fee, None, "signal"))

    def close(self, when, px, reason):
        p = self.pos
        if p is None:
            return
        if reason != "liquidation":
            px = _amount(px * (1 - p.side * self.cfg.slippage_bps / 10_000))
            fee = _amount(p.size * px * (self.cfg.fee_bps / 10_000))
            proceeds = _amount(p.margin_equity(px) - fee)
            if proceeds <= 0:
                # A gapped execution cannot draw from ring-fenced unallocated cash.
                reason = "liquidation"
        if reason == "liquidation":
            proceeds = fee = 0.
            self.liquidations += 1
            self.halt = "liquidation"
        self.cash = _amount(self.cash + proceeds)
        self.fees = _amount(self.fees + fee)
        pnl = _amount(proceeds - p.budget)
        self.fills.append(FuturesFill(when, "close", p.side, p.size, px, fee, pnl, reason))
        self.closed += 1
        self.wins += pnl > 0
        self.pos = None

    def check_liquidation(self, when, mark):
        p = self.pos
        if p:
            buffer = self.cfg.maintenance_margin + self.cfg.fee_bps / 10_000
            if p.margin_equity(mark) <= _amount(p.size * mark * buffer):
                self.close(when, mark, "liquidation")

    def settle(self, e):
        p = self.pos
        if p:
            signed = _amount(-p.side * p.size * e.mark_price * e.rate)
            p.collateral = _amount(p.collateral + signed)
            self.funding_net = _amount(self.funding_net + signed)
            self.nfund += 1

    def settle_and_check(self, when, event):
        # Funding reference marks can differ from the published mark stream.
        # A receipt cannot rescue a position already below maintenance there;
        # an outgoing payment can itself breach maintenance.
        if self.pos and self.pos.side * event.rate <= 0:
            self.check_liquidation(when, event.mark_price)
        self.settle(event)
        self.check_liquidation(when, event.mark_price)

    def sample_equity(self, px):
        eq = _amount(self.cash + (self.pos.margin_equity(px) if self.pos else 0.))
        self.peak = max(self.peak, eq)
        self.drawdown = max(self.drawdown, _amount((self.peak - eq) / self.peak))
        if not self.halt and self.drawdown >= self.cfg.max_drawdown:
            self.halt = "drawdown"
        return eq


def _group_funding(events, bars):
    times = [c.timestamp for c in bars]
    step = times[1] - times[0] if len(times) > 1 else None
    if step is not None and (step <= timedelta(0)
                             or any(b-a != step for a,b in zip(times, times[1:]))):
        raise ValueError("candles must be ordered and uniformly spaced, without gaps")
    groups: list[list[FundingEvent]] = [[] for _ in bars]
    prev = None
    for raw in events:
        event = FundingEvent(raw.timestamp, raw.rate, raw.mark_price)
        if prev is not None and event.timestamp <= prev:
            raise ValueError("funding settlements must be sorted and unique")
        prev = event.timestamp
        idx = bisect_right(times, prev) - 1
        if idx < 0 or (idx == len(times)-1 and prev != times[-1]
                       and (step is None or prev - times[-1] >= step)):
            raise ValueError("funding settlement outside supplied candles")
        groups[idx].append(event)
    return groups


def run_futures(
    candles: Iterable[Candle], strategy: Callable[[Sequence[Candle]], int] | Strategy,
    config: FuturesConfig | None = None, *, funding: Iterable[_Funding] = (),
    marks: Iterable[Candle] | None = None, trade_start: datetime | None = None,
    settle_at_end: bool = False, observation_lag: timedelta | None = None,
    observation_start: datetime | None = None,
    synthetic_contract: SyntheticContract | None = None,
    synthetic_entry_opens: Iterable[datetime] | None = None,
) -> FuturesResult:
    """Simulate signed target directions (+1 long, 0 flat, -1 short), no pyramids.

    Strategy only receives trade OHLCV through that bar's close; its latest
    target executes at the *next* trade open. trade_start suppresses fills
    before that instant but allows prior history for warm-up. Marks must be
    aligned; if omitted, trade OHLC is an explicitly labeled proxy. Exact open
    funding belongs to the pre-existing position. Inside a candle, intrabar
    ordering is unknown: debit funding before the adverse mark extreme, grant
    credits only if the position survives both bar extremes and an adverse
    funding-reference mark. A funding settlement reference may differ from
    published mark OHLC (the provider documents that difference), so it is
    an additional conservative maintenance check, not an OHLC equality test
    or the venue's exact liquidation calculation. Exact-open funding checks
    both the open and settlement reference before a discretionary fill.
    A breached opening gap liquidates
    before a discretionary exit/reversal. Liquidation halts all new entries;
    drawdown is sampled at closes, latches, and exits at the next available open.
    A halt is not a guaranteed loss cap. An open position is marked at the end
    unless settle_at_end=True (known simulation boundary, costed trade close).
    Price recorded on liquidation is the triggering observed mark, not a fill.

    By default preserve the idealized next-open historical research policy.
    Opt in to observation_lag (timedelta from zero up to, but strictly below,
    one bar interval): simulate one successful poll of each closed bar at
    its close + lag, then schedule its target at the first grid open strictly
    after observation, never a coincident open. At least two initial bars are
    required for warm-up. Set observation_start to the first allowed receipt
    time (the strategy sees warm-up history but is not called before then).
    This matches the paper watch's regular fresh-poll timing, not a tick feed,
    market order, or irregular/missed-poll history. A real delayed poll that
    skips observations is represented by the persisted paper intents instead.
    trade_start still gates executions and is independent of observation_start.
    """
    cfg = FuturesConfig() if config is None else config
    if not isinstance(cfg, FuturesConfig) or type(settle_at_end) is not bool:
        raise ValueError("invalid futures config or terminal-settlement flag")
    decide = getattr(strategy, "signal", strategy)
    if not callable(decide):
        raise TypeError("strategy must be callable or expose signal(history)")
    bars = list(candles)
    if not bars or not all(isinstance(bar, Candle) for bar in bars):
        raise ValueError("at least one validated Candle is required")
    mark_bars = bars if marks is None else list(marks)
    if len(mark_bars) != len(bars) or any(not isinstance(m, Candle) or m.timestamp != b.timestamp
                                          for m,b in zip(mark_bars, bars)):
        raise ValueError("mark and trade candle times must match exactly")
    groups = _group_funding(funding, bars)
    start = None if trade_start is None else _utc(trade_start, "trade_start")
    observe_from = None if observation_start is None else _utc(observation_start, "observation_start")
    step = None
    if observation_lag is not None:
        if len(bars) < 2:
            raise ValueError("observed-lag replay requires at least two completed bars")
        step = bars[1].timestamp - bars[0].timestamp
        if (not isinstance(observation_lag, timedelta) or
                not timedelta(0) <= observation_lag < step):
            raise ValueError("observation_lag must be a nonnegative timedelta below one bar interval")
    elif observe_from is not None:
        raise ValueError("observation_start requires observation_lag")
    scheduled: dict[datetime, int] = {}
    if synthetic_contract is not None and type(synthetic_contract) is not SyntheticContract:
        raise ValueError("explicit synthetic contract fixture required")
    if synthetic_entry_opens is not None and synthetic_contract is None:
        raise ValueError("entry-open guard requires a synthetic contract fixture")
    entry_opens = None if synthetic_entry_opens is None else set(synthetic_entry_opens)
    account = _Account(cfg, synthetic_contract)
    curve: list[EquityPoint] = []
    history: list[Candle] = []
    target = 0
    for i, (b, m, events) in enumerate(zip(bars, mark_bars, groups)):
        t = b.timestamp
        if t in scheduled:
            target = scheduled.pop(t)
        # First check the carry at the opening mark; a gap cannot be escaped.
        account.check_liquidation(t, m.open)
        j = 0
        if events and events[0].timestamp == t:
            account.settle_and_check(t, events[0])
            account.check_liquidation(t, m.open)
            j = 1
        if i and (start is None or t >= start):
            wanted = 0 if account.halt else target
            if account.pos and account.pos.side != wanted:
                account.close(t, b.open, account.halt or "signal")
            if (not account.halt and account.pos is None and wanted
                    and (entry_opens is None or t in entry_opens)):
                account.enter(t, b.open, wanted, m.open)
            account.check_liquidation(t, m.open)
        p = account.pos
        if p:
            later = events[j:]
            for event in later:
                if p.side * event.rate > 0:
                    account.settle_and_check(t, event)
                    if not account.pos:
                        break
            account.check_liquidation(t, m.low if p.side > 0 else m.high)
            if account.pos:
                # Unknown intrabar event order: evaluate *all* potentially
                # adverse credit-reference marks before counting any credit.
                # Treating a credit as risk-free would miss between-sample
                # liquidation when the funding mark differs from bar OHLC.
                for event in later:
                    if p.side * event.rate <= 0:
                        account.check_liquidation(t, event.mark_price)
                        if not account.pos:
                            break
            if account.pos:
                for event in later:
                    if p.side * event.rate <= 0:
                        account.settle_and_check(t, event)
        if settle_at_end and i == len(bars) - 1:
            account.close(t, b.close, "terminal")
        curve.append(EquityPoint(t, account.sample_equity(m.close)))
        history.append(b)
        if observation_lag is None:
            target = decide(_History(history))
            if type(target) is not int or target not in (-1, 0, 1):
                raise ValueError("futures strategy must give integer target -1, 0 or 1")
        elif i and not account.halt:
            assert step is not None
            observed_at = t + step + observation_lag
            if observe_from is None or observed_at >= observe_from:
                desired = decide(_History(history))
                if type(desired) is not int or desired not in (-1, 0, 1):
                    raise ValueError("futures strategy must give integer target -1, 0 or 1")
                eligible = next_open_after(observed_at, step, origin=bars[0].timestamp)
                scheduled[eligible] = desired
    final = curve[-1].equity
    return FuturesResult(cfg.initial_cash, final, _amount(final/cfg.initial_cash-1),
                         account.drawdown, account.fees, account.funding_net,
                         account.liquidations, account.closed,
                         account.wins/account.closed if account.closed else None,
                         bool(account.halt), account.halt, account.pos.side if account.pos else 0,
                         "trade-price proxy" if marks is None else "mark-price candles",
                         account.nfund, tuple(account.fills), tuple(curve),
                         observation_lag.total_seconds() if observation_lag is not None else None,
                         observe_from, synthetic_contract, tuple(account.entry_rejections))
