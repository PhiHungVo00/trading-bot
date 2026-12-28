"""Offline two-leg research on synchronized quotes in a single quote currency."""

from dataclasses import dataclass
from math import isfinite
from statistics import mean, pstdev
from typing import Sequence


class DataError(ValueError):
    """The supplied history cannot support the requested simulation."""


@dataclass(frozen=True)
class Quote:
    bid: float
    ask: float
    bid_size: float
    ask_size: float
    timestamp: int

    @property
    def mid(self) -> float:
        return self.bid + (self.ask - self.bid) / 2


@dataclass(frozen=True)
class Borrow:
    available: float
    interval_rate: float


@dataclass(frozen=True)
class Funding:
    rate: float
    mark: float


@dataclass(frozen=True)
class Snapshot:
    timestamp: int
    left: Quote
    right: Quote
    left_borrow: Borrow | None = None
    right_borrow: Borrow | None = None
    funding: Funding | None = None


@dataclass(frozen=True)
class Execution:
    interval_seconds: int
    units: float
    max_entry_gross: float
    max_hold_steps: int
    left_fee_bps: float
    right_fee_bps: float
    slippage_bps: float
    long_spot_interval_rate: float


@dataclass(frozen=True)
class Pairs:
    hedge_ratio: float
    lookback: int
    entry_z: float
    exit_z: float


@dataclass(frozen=True)
class Basis:
    funding_interval_seconds: int
    entry_basis: float
    exit_basis: float
    min_funding: float
    funding_offset_seconds: int = 0


@dataclass(frozen=True)
class Intent:
    signal_timestamp: int
    direction: int
    reason: str


@dataclass(frozen=True)
class Attempt:
    timestamp: int
    intent: Intent
    rejection: str | None = None
    fill_prices: tuple[float, float] | None = None
    quantities: tuple[float, float] | None = None
    fees: float = 0.0


@dataclass(frozen=True)
class Point:
    timestamp: int
    quantities: tuple[float, float]
    price_pnl: float
    funding_pnl: float
    spot_financing: float
    borrow_cost: float
    execution_cost: float
    fees: float

    @property
    def net_pnl(self) -> float:
        return (
            self.price_pnl + self.funding_pnl - self.spot_financing
            - self.borrow_cost - self.execution_cost - self.fees
        )


@dataclass(frozen=True)
class Result:
    points: tuple[Point, ...]
    attempts: tuple[Attempt, ...]
    pending: Intent | None


def _positive(value: float) -> bool:
    return _number(value) and value > 0


def _number(value: float) -> bool:
    return type(value) in (float, int) and isfinite(value)


def _nonnegative(value: float) -> bool:
    return _number(value) and value >= 0


def _integer(value: int, minimum: int) -> bool:
    return type(value) is int and value >= minimum


def _validate(
    rows: Sequence[Snapshot], strategy: Pairs | Basis, execution: Execution,
) -> None:
    step = execution.interval_seconds
    if not (
        _integer(step, 1) and _integer(execution.max_hold_steps, 1)
        and _positive(execution.units) and _positive(execution.max_entry_gross)
        and all(_nonnegative(rate) for rate in (
            execution.left_fee_bps, execution.right_fee_bps, execution.slippage_bps,
            execution.long_spot_interval_rate,
        ))
        and execution.slippage_bps < 10_000
    ):
        raise ValueError("invalid execution limits or costs")
    if isinstance(strategy, Pairs):
        if not (
            _positive(strategy.hedge_ratio) and _integer(strategy.lookback, 2)
            and _nonnegative(strategy.exit_z) and _positive(strategy.entry_z)
            and strategy.exit_z < strategy.entry_z
        ):
            raise ValueError("invalid pairs parameters")
        minimum_rows = strategy.lookback + 2
    elif isinstance(strategy, Basis):
        period = strategy.funding_interval_seconds
        offset = strategy.funding_offset_seconds
        if not (
            _integer(period, 1) and period % step == 0
            and _integer(offset, 0) and offset < period and offset % step == 0
            and _nonnegative(strategy.exit_basis) and _positive(strategy.entry_basis)
            and strategy.exit_basis < strategy.entry_basis
            and _nonnegative(strategy.min_funding)
        ):
            raise ValueError("invalid basis parameters or funding schedule")
        minimum_rows = 3
    else:
        raise ValueError("expected a Pairs or Basis strategy")
    if len(rows) < minimum_rows:
        raise DataError(f"need at least {minimum_rows} synchronized snapshots")

    previous = None
    for row in rows:
        timestamp = row.timestamp
        if not _integer(timestamp, 0) or timestamp % step:
            raise DataError(f"invalid snapshot timestamp: {timestamp}")
        if previous is not None and timestamp - previous != step:
            raise DataError(f"missing, duplicate, or out-of-order snapshot at {timestamp}")
        for quote in (row.left, row.right):
            if not isinstance(quote, Quote) or not (
                _integer(quote.timestamp, 0) and quote.timestamp == timestamp
                and _positive(quote.bid) and _positive(quote.ask) and quote.bid <= quote.ask
                and _nonnegative(quote.bid_size) and _nonnegative(quote.ask_size)
            ):
                raise DataError(f"missing, unsynchronized, or invalid quote or depth at {timestamp}")
        if isinstance(strategy, Pairs):
            for borrow in (row.left_borrow, row.right_borrow):
                if not isinstance(borrow, Borrow) or not (
                    _nonnegative(borrow.available) and _nonnegative(borrow.interval_rate)
                ):
                    raise DataError(f"missing or invalid borrow record at {timestamp}")
            if row.funding is not None:
                raise DataError("pairs expects two spot legs")
        else:
            due = (timestamp - strategy.funding_offset_seconds) % strategy.funding_interval_seconds == 0
            if due and (
                not isinstance(row.funding, Funding)
                or not _number(row.funding.rate) or not _positive(row.funding.mark)
            ):
                raise DataError(f"missing or invalid funding settlement at {timestamp}")
            if not due and row.funding is not None:
                raise DataError(f"unexpected funding settlement at {timestamp}")
        previous = timestamp

    if isinstance(strategy, Basis) and not any(row.funding is not None for row in rows[:-2]):
        raise DataError("need a funding settlement before the last two snapshots")


def _signal(
    rows: Sequence[Snapshot], index: int, strategy: Pairs | Basis, direction: int,
    latest_funding: float | None,
) -> tuple[int, str] | None:
    row = rows[index]
    if isinstance(strategy, Basis):
        basis = row.right.mid / row.left.mid - 1
        if latest_funding is None:
            return None
        if direction:
            if basis <= strategy.exit_basis or latest_funding < strategy.min_funding:
                return 0, "basis or funding exit"
        elif basis >= strategy.entry_basis and latest_funding >= strategy.min_funding:
            return 1, "basis and funding entry"
        return None

    if index < strategy.lookback:
        return None
    history = [
        past.left.mid - strategy.hedge_ratio * past.right.mid
        for past in rows[index - strategy.lookback:index]
    ]
    deviation = pstdev(history)
    if deviation == 0:
        return None
    z = (row.left.mid - strategy.hedge_ratio * row.right.mid - mean(history)) / deviation
    if direction:
        if direction * z >= -strategy.exit_z:
            return 0, "spread exit"
    elif z >= strategy.entry_z:
        return -1, "spread entry"
    elif z <= -strategy.entry_z:
        return 1, "spread entry"
    return None


def _fill(
    row: Snapshot, intent: Intent, quantities: tuple[float, float],
    hedge_ratio: float, execution: Execution, spot_pair: bool,
) -> Attempt:
    entering = intent.direction != 0
    units = intent.direction * execution.units
    changes = (units, -units * hedge_ratio) if entering else (-quantities[0], -quantities[1])
    prices = []
    fees = 0.0
    gross = 0.0
    for quantity, quote, borrow, fee_bps in zip(
        changes, (row.left, row.right), (row.left_borrow, row.right_borrow),
        (execution.left_fee_bps, execution.right_fee_bps),
    ):
        buying = quantity > 0
        capacity = quote.ask_size if buying else quote.bid_size
        if abs(quantity) > capacity:
            return Attempt(row.timestamp, intent, "insufficient displayed size")
        if entering and spot_pair and not buying:
            assert borrow is not None
            if abs(quantity) > borrow.available:
                return Attempt(row.timestamp, intent, "insufficient spot borrow")
        slip = execution.slippage_bps / 10_000
        price = quote.ask * (1 + slip) if buying else quote.bid * (1 - slip)
        prices.append(price)
        notional = abs(quantity) * price
        fees += notional * fee_bps / 10_000
        gross += notional
    if entering and gross > execution.max_entry_gross:
        return Attempt(row.timestamp, intent, "entry gross limit")
    return Attempt(row.timestamp, intent, fill_prices=(prices[0], prices[1]),
                   quantities=changes, fees=fees)


def run(
    rows: Sequence[Snapshot], strategy: Pairs | Basis, execution: Execution,
) -> Result:
    """Evaluate one predeclared spread, starting flat, with next-snapshot fills."""
    _validate(rows, strategy, execution)
    spot_pair = isinstance(strategy, Pairs)
    hedge_ratio = strategy.hedge_ratio if isinstance(strategy, Pairs) else 1.0
    points: list[Point] = []
    attempts: list[Attempt] = []
    pending = None
    latest_funding = None
    direction = 0
    entered_at = 0
    quantities = (0.0, 0.0)
    price_pnl = funding_pnl = financing = borrow_cost = execution_cost = fees = 0.0

    for index, row in enumerate(rows):
        if index:
            past = rows[index - 1]
            price_pnl += quantities[0] * (row.left.mid - past.left.mid)
            price_pnl += quantities[1] * (row.right.mid - past.right.mid)
            financing += execution.long_spot_interval_rate * max(quantities[0], 0) * past.left.mid
            if spot_pair:
                assert past.left_borrow is not None and past.right_borrow is not None
                financing += execution.long_spot_interval_rate * max(quantities[1], 0) * past.right.mid
                borrow_cost += (
                    max(-quantities[0], 0) * past.left.mid * past.left_borrow.interval_rate
                    + max(-quantities[1], 0) * past.right.mid * past.right_borrow.interval_rate
                )
        if row.funding is not None:
            funding_pnl -= quantities[1] * row.funding.mark * row.funding.rate

        if pending is not None:
            attempt = _fill(row, pending, quantities, hedge_ratio, execution, spot_pair)
            attempts.append(attempt)
            if attempt.fill_prices is not None:
                assert attempt.quantities is not None
                left_change, right_change = attempt.quantities
                execution_cost += left_change * (attempt.fill_prices[0] - row.left.mid)
                execution_cost += right_change * (attempt.fill_prices[1] - row.right.mid)
                fees += attempt.fees
                direction = pending.direction
                quantities = (left_change, right_change) if direction else (0.0, 0.0)
                entered_at = index
                pending = None
            elif pending.direction:
                pending = None
        points.append(Point(row.timestamp, quantities, price_pnl, funding_pnl, financing,
                            borrow_cost, execution_cost, fees))

        if pending is None:
            if direction and index - entered_at >= execution.max_hold_steps - 1:
                pending = Intent(row.timestamp, 0, "holding limit")
            else:
                signal = _signal(rows, index, strategy, direction, latest_funding)
                if signal is not None:
                    pending = Intent(row.timestamp, *signal)
        if row.funding is not None:
            latest_funding = row.funding.rate

    return Result(tuple(points), tuple(attempts), pending)
