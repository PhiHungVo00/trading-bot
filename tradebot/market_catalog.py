"""Offline catalog for closed UTC market data and causal bar aggregation."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import fsum

from .data import INTERVALS, MarketDataError
from .futures_data import FundingEvent, FuturesDataset
from .models import Candle

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_AGGREGATES = ("5m", "15m", "1h")


@dataclass(frozen=True, slots=True)
class MarketKey:
    venue: str
    symbol: str
    interval: str

    def __post_init__(self):
        for value in (self.venue, self.symbol):
            if not isinstance(value, str) or not value or any(c.isspace() for c in value):
                raise MarketDataError("venue and symbol must be explicit identifiers")
        if not isinstance(self.interval, str) or self.interval not in INTERVALS:
            raise MarketDataError("unsupported fixed catalog interval")

    @property
    def step(self) -> timedelta:
        return timedelta(seconds=INTERVALS[self.interval])


@dataclass(frozen=True, slots=True)
class Gap:
    """A missing half-open range of expected candle open times."""

    start: datetime
    end: datetime
    missing_bars: int


class CoverageError(MarketDataError):
    def __init__(self, stream: str, gaps: tuple[Gap, ...]):
        self.stream = stream
        self.gaps = gaps
        details = ", ".join(
            f"[{gap.start.isoformat()}, {gap.end.isoformat()}) ({gap.missing_bars} bars)"
            for gap in gaps[:3]
        )
        if len(gaps) > 3:
            details += f", plus {len(gaps) - 3} more gaps"
        super().__init__(f"{stream} coverage gaps: {details}")


@dataclass(frozen=True, slots=True)
class CatalogMetadata:
    key: MarketKey
    source: str
    start: datetime
    end: datetime
    closed_through: datetime
    trade_count: int
    mark_count: int | None
    funding_count: int | None
    content_sha256: str
    parent_key: MarketKey | None = None
    parent_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class ClosedBar:
    candle: Candle
    available_at: datetime


@dataclass(frozen=True, slots=True)
class MarketSnapshot:
    trades: tuple[ClosedBar, ...]
    marks: tuple[ClosedBar, ...] | None
    funding: tuple[FundingEvent, ...] | None


@dataclass(frozen=True, slots=True)
class _Entry:
    metadata: CatalogMetadata
    trades: tuple[Candle, ...]
    marks: tuple[Candle, ...] | None = None
    funding: tuple[FundingEvent, ...] | None = None


def _utc(value: datetime, name: str) -> datetime:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise MarketDataError(f"{name} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _coverage(start: datetime, end: datetime, step: timedelta) -> tuple[datetime, datetime]:
    start, end = _utc(start, "start"), _utc(end, "end")
    if start >= end:
        raise MarketDataError("coverage must be a nonempty [start, end) range")
    if (start - _EPOCH) % step or (end - _EPOCH) % step:
        raise MarketDataError("coverage boundaries are off the UTC interval grid")
    return start, end


def diagnose_gaps(key: MarketKey, candles: Iterable[Candle], *,
                  start: datetime, end: datetime) -> tuple[Gap, ...]:
    """Report leading, internal, and trailing gaps. Reject malformed candle grids."""
    step = key.step
    cursor, end = _coverage(start, end, step)
    start = cursor
    gaps = []
    seen = set()
    for candle in candles:
        if not isinstance(candle, Candle):
            raise MarketDataError("expected Candle observations")
        stamp = candle.timestamp
        if (stamp - _EPOCH) % step:
            raise MarketDataError(f"off-grid candle: {stamp.isoformat()}")
        if not start <= stamp < end:
            raise MarketDataError(f"candle outside requested coverage: {stamp.isoformat()}")
        if stamp in seen:
            raise MarketDataError(f"duplicate candle: {stamp.isoformat()}")
        if stamp < cursor:
            raise MarketDataError(f"out-of-order candle: {stamp.isoformat()}")
        if stamp > cursor:
            gaps.append(Gap(cursor, stamp, (stamp - cursor) // step))
        seen.add(stamp)
        cursor = stamp + step
    if cursor < end:
        gaps.append(Gap(cursor, end, (end - cursor) // step))
    return tuple(gaps)


def _bar_values(bars: tuple[Candle, ...] | None) -> list | None:
    if bars is None:
        return None
    return [[bar.timestamp.isoformat(), bar.open, bar.high, bar.low, bar.close, bar.volume]
            for bar in bars]


def _rollup(bars: tuple[Candle, ...], width: int) -> tuple[Candle, ...]:
    result = []
    for index in range(0, len(bars), width):
        group = bars[index:index + width]
        try:
            volume = fsum(bar.volume for bar in group)
        except OverflowError as exc:
            raise MarketDataError("aggregated volume exceeds the finite range") from exc
        result.append(Candle(group[0].timestamp, group[0].open, max(bar.high for bar in group),
                             min(bar.low for bar in group), group[-1].close, volume))
    return tuple(result)


class MarketCatalog:
    """One explicitly registered series per exact venue, symbol, and interval."""

    def __init__(self):
        self._entries: dict[MarketKey, _Entry] = {}

    def _entry(self, key: MarketKey) -> _Entry:
        try:
            return self._entries[key]
        except KeyError as exc:
            raise MarketDataError(f"market data is not registered for {key}") from exc

    def metadata(self, key: MarketKey) -> CatalogMetadata:
        return self._entry(key).metadata

    def register(self, key: MarketKey, candles: Iterable[Candle], *, source: str,
                 start: datetime, end: datetime, closed_through: datetime) -> CatalogMetadata:
        """Register one OHLCV stream with explicit expected and verified coverage."""
        return self._store(key, tuple(candles), source=source, start=start, end=end,
                           closed_through=closed_through)

    def register_futures(self, dataset: FuturesDataset, *, source: str, start: datetime,
                         end: datetime, closed_through: datetime) -> CatalogMetadata:
        """Register a validated perpetual dataset with distinct trade, mark and funding streams."""
        key = MarketKey(dataset.venue, dataset.symbol, dataset.interval)
        if any(mark.volume != 0 for mark in dataset.marks):
            raise MarketDataError("mark candles must carry zero volume")
        return self._store(key, dataset.trades, source=source, start=start, end=end,
                           closed_through=closed_through, marks=dataset.marks,
                           funding=dataset.funding)

    def _store(self, key: MarketKey, trades: tuple[Candle, ...], *, source: str,
               start: datetime, end: datetime, closed_through: datetime,
               marks: tuple[Candle, ...] | None = None,
               funding: tuple[FundingEvent, ...] | None = None,
               parent: CatalogMetadata | None = None) -> CatalogMetadata:
        if key in self._entries:
            raise MarketDataError(f"market data is already registered for {key}")
        if not isinstance(source, str) or not source.strip():
            raise MarketDataError("source identifier is required")
        start, end = _coverage(start, end, key.step)
        closed_through = _utc(closed_through, "closed_through")
        if end > closed_through:
            raise MarketDataError("requested coverage contains an unclosed bar")
        for stream, bars in (("trade", trades), ("mark", marks)):
            if bars is not None:
                gaps = diagnose_gaps(key, bars, start=start, end=end)
                if gaps:
                    raise CoverageError(stream, gaps)

        events = None if funding is None else [
            [event.timestamp.isoformat(), event.rate, event.mark_price] for event in funding
        ]
        data = ["tradebot.market-catalog.v1", key.venue, key.symbol, key.interval,
                start.isoformat(), end.isoformat(), _bar_values(trades), _bar_values(marks), events]
        digest = sha256(json.dumps(data, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        metadata = CatalogMetadata(
            key=key, source=source, start=start, end=end, closed_through=closed_through,
            trade_count=len(trades), mark_count=None if marks is None else len(marks),
            funding_count=None if funding is None else len(funding), content_sha256=digest,
            parent_key=None if parent is None else parent.key,
            parent_sha256=None if parent is None else parent.content_sha256,
        )
        self._entries[key] = _Entry(metadata, trades, marks, funding)
        return metadata

    def read(self, key: MarketKey, *, as_of: datetime) -> MarketSnapshot:
        """Return the registered prefix available at the decision timestamp."""
        entry = self._entry(key)
        as_of = _utc(as_of, "as_of")
        step = key.step
        count = max(0, (min(as_of, entry.metadata.end) - entry.metadata.start) // step)

        def closed(bars: tuple[Candle, ...]) -> tuple[ClosedBar, ...]:
            return tuple(ClosedBar(bar, bar.timestamp + step) for bar in bars[:count])

        marks = None if entry.marks is None else closed(entry.marks)
        funding = None if entry.funding is None else tuple(
            event for event in entry.funding if event.timestamp <= as_of
        )
        return MarketSnapshot(closed(entry.trades), marks, funding)

    def aggregate(self, source_key: MarketKey, interval: str, *,
                  start: datetime, end: datetime, as_of: datetime) -> CatalogMetadata:
        """Register UTC-aligned 5m, 15m, or 1h OHLCV from a complete closed 1m window."""
        if source_key.interval != "1m" or interval not in _AGGREGATES:
            raise MarketDataError("expected 1m input and a 5m, 15m, or 1h output")
        entry = self._entry(source_key)
        key = MarketKey(source_key.venue, source_key.symbol, interval)
        start, end = _coverage(start, end, key.step)
        as_of = _utc(as_of, "as_of")
        if end > as_of:
            raise MarketDataError("aggregation contains a bar that is not yet available")
        parent = entry.metadata
        if start < parent.start or end > parent.end:
            raise MarketDataError("aggregation coverage is outside registered 1m input")
        first = (start - parent.start) // source_key.step
        stop = (end - parent.start) // source_key.step
        width = key.step // source_key.step
        trades = _rollup(entry.trades[first:stop], width)
        marks = None if entry.marks is None else _rollup(entry.marks[first:stop], width)
        funding = None if entry.funding is None else tuple(
            event for event in entry.funding if start <= event.timestamp < end
        )
        return self._store(key, trades, source=parent.source, start=start, end=end,
                           closed_through=min(as_of, parent.closed_through),
                           marks=marks, funding=funding, parent=parent)
