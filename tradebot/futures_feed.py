"""Public closed-bar monitor for simulated perpetual futures only.

This does not create trading signals, execute orders, or manage a paper ledger.
The feed validates the exact window of closed trade/mark/funding data against
a local synchronized UTC clock, keeps an in-memory observation watermark, and
never silently moves past a missing or revised part of history. A durable
paper consumer must independently reconcile its own persisted watermark on
restart. First observation is warmup, not retroactively executed fills.

Polls deliberately wait for a settlement delay after a bar closes. Late funding
or other historical corrections within the overlapping window trigger a latched
revision alert. This cannot prove that the server published every funding event,
prevent later revisions outside the overlap, or compensate for a badly skewed
local clock. Keep UTC system time synchronized. No credentials, private routes,
different-venue fallback, or network activity until an explicit poll.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
import re
from time import monotonic

from .data import MarketDataError
from .futures_data import FuturesDataset, _step, _symbol, fetch_futures

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_MS = timedelta(milliseconds=1)
_SUCCESS = frozenset(("warming", "updated", "unchanged"))
_TERMINAL = frozenset(("gap", "revision", "blocked"))
_HTTP_ERROR = re.compile(r"public market data HTTP (\d{3}); no data imported")
_RETRY_AFTER_ERROR = re.compile(r"HTTP (\d{3}); respect Retry-After before retrying")


@dataclass(frozen=True, slots=True)
class FeedPoll:
    """One poll outcome; an error never includes a dataset or new timestamps.

    A successful result carries the entire overlap window and UTC observation
    finish. The caller, not this monitor, decides which forward-only observations
    can be consumed by a paper ledger. retry_in is an outer minimum sleep hint;
    the adapter may already have performed bounded internal GET retries.
    """
    status: str
    dataset: FuturesDataset | None
    new_open_times: tuple[datetime, ...]
    observed_at: datetime
    last_good_end: datetime | None
    retry_in: float
    failure_count: int
    detail: str

    @property
    def ok(self) -> bool:
        return self.status in _SUCCESS

    @property
    def terminal(self) -> bool:
        return self.status in _TERMINAL


def _finite(name: str, val: float) -> float:
    if type(val) not in (int, float):
        raise ValueError(f"{name} must be a finite number")
    try:
        f = float(val)
    except OverflowError as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(f):
        raise ValueError(f"{name} must be a finite number")
    return f


def _utc(clock: Callable[[], datetime]) -> datetime:
    stamp = clock()
    if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
        raise ValueError("clock must provide an aware datetime")
    return stamp.astimezone(timezone.utc)


class ClosedBarFeed:
    """Single-consumer, synchronous public market monitor (one symbol/interval).

    Each call may fetch the same exact bounded lookback window. Use an external
    polling interval (e.g. five seconds minimum) AND honor the returned
    retry_in. Terminal gaps, revisions, and explicit provider blocks latch
    until a new monitor is deliberately initialized. They are never auto-skipped.

    fetcher and clocks are documented deterministic test seams, not CLI
    configuration, credentials, or user-supplied endpoints.
    """

    def __init__(
        self, symbol: str = "BTCUSDT", interval: str = "1m", *,
        lookback: int = 120, settlement_delay: float = 5.0,
        backoff_initial: float = 1.0, backoff_cap: float = 60.0,
        timeout: float = 10.0,
        fetcher: Callable[..., FuturesDataset] | None = None,
        wall_clock: Callable[[], datetime] | None = None,
        monotonic_clock: Callable[[], float] | None = None,
    ) -> None:
        self.symbol = _symbol(symbol)
        self.interval = interval
        self._step_ms = _step(interval)
        self._period = timedelta(milliseconds=self._step_ms)
        if type(lookback) is not int or not 2 <= lookback <= 5000:
            raise ValueError("lookback must be an integer from 2 to 5000")
        self.lookback = lookback
        self.settlement_delay = _finite("settlement_delay", settlement_delay)
        self.backoff_initial = _finite("backoff_initial", backoff_initial)
        self.backoff_cap = _finite("backoff_cap", backoff_cap)
        self.timeout = _finite("timeout", timeout)
        if not 0 <= self.settlement_delay < self._period.total_seconds():
            raise ValueError("settlement_delay must be nonnegative and below one bar")
        if not 0 < self.backoff_initial <= self.backoff_cap <= 3600:
            raise ValueError("backoff bounds must satisfy 0 < initial <= cap <= 3600")
        if not 0 < self.timeout <= 60:
            raise ValueError("timeout must be positive and at most 60 seconds")

        self._fetch = fetcher if fetcher is not None else fetch_futures
        self._wall = wall_clock if wall_clock is not None else lambda: datetime.now(timezone.utc)
        self._mono = monotonic_clock if monotonic_clock is not None else monotonic
        self._snapshot: FuturesDataset | None = None
        self._last_good_end: datetime | None = None
        self._failures = 0
        self._next_allowed: float | None = None
        self._latched: tuple[str, str] | None = None

    def _settled_end(self, now: datetime) -> datetime:
        eligible = now - timedelta(seconds=self.settlement_delay)
        count = ((eligible - _EPOCH) // _MS) // self._step_ms
        return _EPOCH + count * self._period

    def _bad(self, status: str, detail: str, now: datetime) -> FeedPoll:
        self._failures += 1
        if status in _TERMINAL:
            self._latched = (status, detail)
            self._next_allowed = None
            delay = 0.0
        else:
            delay = min(self.backoff_cap,
                        self.backoff_initial * (2.0 ** min(self._failures - 1, 64)))
            self._next_allowed = self._mono() + delay
        return FeedPoll(status, None, (), now, self._last_good_end,
                        delay, self._failures, detail)

    def _fetch_error(self, exc: Exception, now: datetime) -> FeedPoll:
        # No arbitrary server body, traceback, headers, credential-like text or
        # user-supplied exception message goes into the monitor status.
        if isinstance(exc, MarketDataError):
            retry = _RETRY_AFTER_ERROR.fullmatch(str(exc))
            match = _HTTP_ERROR.fullmatch(str(exc))
            if retry:
                return self._bad("blocked", f"provider HTTP {retry[1]}; respect Retry-After",
                                 now)
            if match:
                code = match[1]
                status = "blocked" if code in ("401", "403", "418", "451") else "error"
                return self._bad(status, f"provider HTTP {code}; no data accepted", now)
        return self._bad("error", "public dataset unavailable or invalid; no data accepted", now)

    def poll(self) -> FeedPoll:
        """Make one observation or report backoff/terminal alert without a GET."""
        start_receipt = _utc(self._wall)
        if self._latched is not None:
            status, detail = self._latched
            return FeedPoll(status, None, (), start_receipt, self._last_good_end,
                            0.0, self._failures, detail)
        now_mono = self._mono()
        if self._next_allowed is not None and now_mono < self._next_allowed:
            return FeedPoll("backoff", None, (), start_receipt, self._last_good_end,
                            self._next_allowed - now_mono, self._failures,
                            "waiting before another public-data attempt")
        end = self._settled_end(start_receipt)
        start = end - self.lookback * self._period
        if start < _EPOCH or (self._last_good_end is not None and end < self._last_good_end):
            return self._bad("stale", "local settled-bar cutoff regressed", start_receipt)
        try:
            data = self._fetch(self.symbol, self.interval, self.lookback,
                               start=start, timeout=self.timeout)
        except (ValueError, OSError) as exc:
            return self._fetch_error(exc, _utc(self._wall))
        observed = _utc(self._wall)
        # Never publish a snapshot already one or more settled bars behind
        # the current clock because a request or provider clock lagged.
        if observed < start_receipt or self._settled_end(observed) != end:
            return self._bad("stale", "settled-bar cutoff changed during retrieval", observed)
        if (not isinstance(data, FuturesDataset) or data.venue != "binance-usdm"
                or data.symbol != self.symbol or data.interval != self.interval):
            return self._bad("error", "unexpected venue, symbol or interval", observed)
        if (len(data.trades) != self.lookback or data.trades[0].timestamp != start
                or data.trades[-1].timestamp + self._period != end):
            return self._bad("stale", "provider window does not match settled cutoff", observed)

        old = self._snapshot
        new_times: tuple[datetime, ...] = ()
        if old is None:
            status = "warming"
        else:
            assert self._last_good_end is not None
            overlap_start = max(old.trades[0].timestamp, start)
            overlap_end = self._last_good_end
            if overlap_start >= overlap_end:
                return self._bad("gap", "no overlapping observations; restart with verified history",
                                 observed)
            old_offset = (overlap_start - old.trades[0].timestamp) // self._period
            new_offset = (overlap_start - start) // self._period
            n = (overlap_end - overlap_start) // self._period
            for prior, current in ((old.trades, data.trades), (old.marks, data.marks)):
                if prior[old_offset:old_offset+n] != current[new_offset:new_offset+n]:
                    return self._bad("revision", "overlapping trade or mark history changed",
                                     observed)
            def funding_overlap(dataset: FuturesDataset):
                return tuple(f for f in dataset.funding
                             if overlap_start <= f.timestamp < overlap_end)
            if funding_overlap(old) != funding_overlap(data):
                return self._bad("revision", "overlapping funding history changed", observed)
            new_times = tuple(c.timestamp for c in data.trades
                              if c.timestamp >= self._last_good_end)
            status = "updated" if new_times else "unchanged"

        self._snapshot = data
        self._last_good_end = end
        self._failures = 0
        self._next_allowed = None
        messages = {"warming": "first public sample; history only, no retroactive fills",
                    "updated": "new settled bars with verified overlap",
                    "unchanged": "same settled bars; no new observations"}
        return FeedPoll(status, data, new_times, observed, end, 0.0, 0,
                        messages[status])
