"""Binance USDT-M public depth snapshot + offline diff replay and taker estimate.

No order, account, credentials, subscription or private endpoint methods.
A bounded REST snapshot doesn't describe all liquidity; only prices inside its
original known per-side frontier may be estimated. Diff sequences must first
bridge the snapshot and then maintain Binance's pu/u continuity.
Sources: Binance USD-M market data / depth and local order book guidance.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urlencode

from .data import MarketDataError, _get_json
from .instruments import VENUE, InstrumentError, InstrumentSnapshot

_URL = "https://fapi.binance.com/fapi/v1/depth?"
_LIMITS = (5, 10, 20, 50, 100, 500, 1000)
_DECIMAL = re.compile(r"[0-9]{1,24}(?:\.[0-9]{1,18})?")
_BOOK_MAX = 20_000
_DIFF_MAX = 5_000
_MAX_TAPE_BYTES = 32 * 1024 * 1024
_MAX_TAPE_RECORDS = 50_000
_HEADER = '{"schema":"tradebot.depth-tape.v1"}\n'
_CTX = Context(prec=128, rounding=ROUND_HALF_EVEN)
_ZERO, _ONE = Decimal(0), Decimal(1)

Levels = tuple[tuple[Decimal, Decimal], ...]


class DepthError(ValueError):
    """Invalid or unavailable depth; never a successful simulated fill."""


def _symbol(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9]{1,24}USDT", value, re.I | re.ASCII):
        raise DepthError("expected a simple USDT symbol")
    return value.upper()


def _uint(value, label, *, minimum=0, maximum=2**63-1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise DepthError(f"invalid {label}")
    return value


def _age_limit(value):
    return _uint(value, "maximum age in ms", minimum=1, maximum=60_000)


def _ms(value):
    return _uint(value, "UTC epoch milliseconds", minimum=1, maximum=10**14-1)


def _decimal(value, *, positive=False, raw=False):
    # Do not convert floats or exponent strings into prices or quantities.
    if not raw and isinstance(value, Decimal):
        if not value.is_finite() or not -18 <= value.as_tuple().exponent <= 23:
            raise DepthError("invalid decimal")
        value = format(value, "f")
    if not isinstance(value, str) or not _DECIMAL.fullmatch(value):
        raise DepthError("expected a nonnegative fixed-point decimal string")
    result = Decimal(value)
    if positive and result <= _ZERO:
        raise DepthError("expected a positive decimal")
    return result


def _levels(rows, *, bid, diff=False, raw=False, cap=_BOOK_MAX):
    if not isinstance(rows, (list, tuple)) or len(rows) > cap:
        raise DepthError("invalid depth level count")
    prices = {}
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            raise DepthError("each depth level needs a price and quantity")
        price = _decimal(row[0], positive=True, raw=raw)
        qty = _decimal(row[1], positive=not diff, raw=raw)
        if price in prices:
            raise DepthError("duplicate price level")
        prices[price] = qty
    return tuple(sorted(prices.items(), reverse=bid))


def _valid_book(bids, asks):
    if not bids or not asks:
        raise DepthError("one side of known depth is empty")
    if bids[0][0] >= asks[0][0]:
        raise DepthError("locked or crossed depth")


def _timestamps(event, transaction, received):
    if not _ms(transaction) <= _ms(event) <= _ms(received):
        raise DepthError("future or inconsistent market timestamp")


def _fresh(event, transaction, received, decision, max_age_ms):
    _timestamps(event, transaction, received)
    age = _age_limit(max_age_ms)
    if _ms(decision) < received:
        raise DepthError("depth had not been observed at decision time")
    if decision - transaction > age:
        raise DepthError("stale depth; no estimate available")


@dataclass(frozen=True, slots=True)
class DepthSnapshot:
    symbol: str
    update_id: int
    event_ms: int
    transaction_ms: int
    received_ms: int
    bids: Levels
    asks: Levels
    provenance: str = "submitted"

    def __post_init__(self):
        object.__setattr__(self, "symbol", _symbol(self.symbol))
        _uint(self.update_id, "snapshot update id")
        _timestamps(self.event_ms, self.transaction_ms, self.received_ms)
        if self.provenance not in ("submitted", "public-rest"):
            raise DepthError("unknown snapshot provenance")
        object.__setattr__(self, "bids", _levels(self.bids, bid=True, cap=1000))
        object.__setattr__(self, "asks", _levels(self.asks, bid=False, cap=1000))
        _valid_book(self.bids, self.asks)


@dataclass(frozen=True, slots=True)
class DepthDiff:
    symbol: str
    first_id: int
    final_id: int
    previous_id: int
    event_ms: int
    transaction_ms: int
    received_ms: int
    bids: Levels
    asks: Levels

    def __post_init__(self):
        object.__setattr__(self, "symbol", _symbol(self.symbol))
        _uint(self.first_id, "U")
        _uint(self.final_id, "u")
        _uint(self.previous_id, "pu")
        if self.first_id > self.final_id or self.previous_id >= self.final_id:
            raise DepthError("invalid diff sequence")
        _timestamps(self.event_ms, self.transaction_ms, self.received_ms)
        object.__setattr__(self, "bids", _levels(self.bids, bid=True, diff=True, cap=_DIFF_MAX))
        object.__setattr__(self, "asks", _levels(self.asks, bid=False, diff=True, cap=_DIFF_MAX))


@dataclass(frozen=True, slots=True)
class StreamReset:
    """Recorded discontinuity: discard old state and require a new bridge."""
    symbol: str
    received_ms: int

    def __post_init__(self):
        object.__setattr__(self, "symbol", _symbol(self.symbol))
        _ms(self.received_ms)


@dataclass(frozen=True, slots=True)
class DepthQuote:
    symbol: str
    update_id: int
    event_ms: int
    transaction_ms: int
    received_ms: int
    bids: Levels
    asks: Levels
    provenance: str = "reconciled-replay"

    def __post_init__(self):
        object.__setattr__(self, "symbol", _symbol(self.symbol))
        _uint(self.update_id, "quote update id")
        _timestamps(self.event_ms, self.transaction_ms, self.received_ms)
        if self.provenance != "reconciled-replay":
            raise DepthError("unknown replay provenance")
        object.__setattr__(self, "bids", _levels(self.bids, bid=True))
        object.__setattr__(self, "asks", _levels(self.asks, bid=False))
        _valid_book(self.bids, self.asks)


def parse_depth_snapshot(raw, symbol, received_ms, *, provenance="submitted"):
    """Parse a Binance USD-M REST depth response; symbol comes from the request."""
    symbol = _symbol(symbol)
    if not isinstance(raw, dict) or ("symbol" in raw and raw["symbol"] != symbol):
        raise DepthError("unexpected snapshot")
    return DepthSnapshot(symbol, raw.get("lastUpdateId"), raw.get("E"), raw.get("T"),
                         received_ms, _levels(raw.get("bids"), bid=True, raw=True, cap=1000),
                         _levels(raw.get("asks"), bid=False, raw=True, cap=1000), provenance)


def parse_depth_diff(raw, received_ms):
    """Parse an offline-recorded USD-M depthUpdate (raw or combined stream)."""
    if not isinstance(raw, dict):
        raise DepthError("unexpected diff")
    stream = None
    if "stream" in raw:
        stream = raw["stream"]
        raw = raw.get("data")
        if not isinstance(stream, str) or not isinstance(raw, dict):
            raise DepthError("invalid combined depth event")
    if raw.get("e") != "depthUpdate":
        raise DepthError("not a depth update")
    symbol = _symbol(raw.get("s"))
    if stream is not None and stream not in (f"{symbol.lower()}@depth",
                                            f"{symbol.lower()}@depth@100ms",
                                            f"{symbol.lower()}@depth@250ms",
                                            f"{symbol.lower()}@depth@500ms"):
        raise DepthError("unexpected stream or depth symbol")
    return DepthDiff(symbol, raw.get("U"), raw.get("u"), raw.get("pu"),
                     raw.get("E"), raw.get("T"), received_ms,
                     _levels(raw.get("b"), bid=True, diff=True, raw=True, cap=_DIFF_MAX),
                     _levels(raw.get("a"), bid=False, diff=True, raw=True, cap=_DIFF_MAX))


def _now_ms():
    return time.time_ns() // 1_000_000


def capture_depth_snapshot(symbol="BTCUSDT", *, limit=50, timeout=10.0,
                           max_age_ms=5000) -> DepthSnapshot:
    """One fixed public GET, fresh timestamp verified; never places orders."""
    symbol = _symbol(symbol)
    _age_limit(max_age_ms)
    if type(limit) is not int or limit not in _LIMITS:
        raise DepthError("unsupported public depth limit")
    if type(timeout) not in (float, int) or not 0 < timeout <= 60 or not math.isfinite(timeout):
        raise DepthError("invalid public depth timeout")
    try:
        raw = _get_json(_URL + urlencode({"symbol": symbol, "limit": limit}), float(timeout))
    except (MarketDataError, OSError) as exc:
        raise DepthError("public depth unavailable; no fallback") from exc
    received = _now_ms()
    result = parse_depth_snapshot(raw, symbol, received, provenance="public-rest")
    if len(result.bids) > limit or len(result.asks) > limit:
        raise DepthError("public depth exceeds requested limit")
    _fresh(result.event_ms, result.transaction_ms, received, received, max_age_ms)
    return result


class BookReconciler:
    """One stream, bounded pre-snapshot buffer and known initial depth frontier.

    Terminal malformed/gap/stale states expose no quote. The caller must record
    StreamReset then buffer fresh diffs and a fresh snapshot before reuse.
    """

    def __init__(self, symbol="BTCUSDT", *, max_age_ms=5000,
                 max_buffer_events=128, max_buffer_levels=20_000,
                 max_levels=5000):
        self.symbol = _symbol(symbol)
        self.max_age_ms = _age_limit(max_age_ms)
        self.max_buffer_events = _uint(max_buffer_events, "buffer events", minimum=1, maximum=10_000)
        self.max_buffer_levels = _uint(max_buffer_levels, "buffer levels", minimum=1, maximum=100_000)
        self.max_levels = _uint(max_levels, "book levels per side", minimum=1, maximum=_BOOK_MAX)
        self._received_ms = 0
        self._clear()

    def _clear(self):
        self._buffer = []
        self._buffer_levels = 0
        self._snapshot = None
        self._prior = None
        self._quote = None
        self._bids = {}
        self._asks = {}
        self._frontier = None
        self.state = "buffering"

    def _fault(self):
        self._clear()
        self.state = "fault"

    def _apply(self, diff):
        snap = self._snapshot
        assert snap is not None and self._frontier is not None
        if self._quote is None:
            if diff.final_id < snap.update_id:
                return
            if not diff.first_id <= snap.update_id <= diff.final_id:
                raise DepthError("missing first snapshot bridge")
        elif diff.previous_id != self._quote.update_id:
            raise DepthError("diff pu/u discontinuity")

        old_bids, old_asks = self._bids, self._asks
        bids, asks = dict(old_bids), dict(old_asks)
        lo_bid, hi_ask = self._frontier
        for side, changes, keep in ((bids, diff.bids, lambda p: p >= lo_bid),
                                    (asks, diff.asks, lambda p: p <= hi_ask)):
            for price, qty in changes:
                # A zero update, even for an unknown price, is not an error.
                if qty == _ZERO:
                    side.pop(price, None)
                elif keep(price):
                    side[price] = qty
        if self._quote is None and diff.final_id == snap.update_id and (
            bids != old_bids or asks != old_asks
        ):
            raise DepthError("same-id bridge conflicts with snapshot")
        if max(len(bids), len(asks)) > self.max_levels:
            raise DepthError("known order book exceeded level bound")
        prev = self._quote or snap
        q = DepthQuote(self.symbol, diff.final_id,
                       max(prev.event_ms, diff.event_ms),
                       max(prev.transaction_ms, diff.transaction_ms),
                       max(prev.received_ms, diff.received_ms),
                       tuple(bids.items()), tuple(asks.items()))
        self._bids, self._asks, self._quote = bids, asks, q
        self.state = "ready"

    def accept(self, record):
        """Replay in receipt order. Never infer or sort missing stream events."""
        if self.state == "fault" and not isinstance(record, StreamReset):
            raise DepthError("stream fault latched; reset and resnapshot required")
        try:
            if not isinstance(record, (DepthSnapshot, DepthDiff, StreamReset)):
                raise DepthError("unknown depth record")
            if record.symbol != self.symbol or record.received_ms < self._received_ms:
                raise DepthError("depth symbol or receipt time changed unexpectedly")
            self._received_ms = record.received_ms
            if isinstance(record, StreamReset):
                self._clear()
                return
            _fresh(record.event_ms, record.transaction_ms, record.received_ms,
                   record.received_ms, self.max_age_ms)
            if isinstance(record, DepthSnapshot):
                if self._snapshot is not None:
                    raise DepthError("new snapshot requires explicit stream reset")
                if max(len(record.bids), len(record.asks)) > self.max_levels:
                    raise DepthError("snapshot exceeded known level bound")
                self._snapshot = record
                self._bids, self._asks = dict(record.bids), dict(record.asks)
                self._frontier = record.bids[-1][0], record.asks[-1][0]
                self.state = "awaiting-bridge"
                for diff in self._buffer:
                    if diff.final_id >= record.update_id:
                        # A buffered bridge is only usable if its market event
                        # is still fresh by the time the snapshot is available.
                        _fresh(diff.event_ms, diff.transaction_ms, diff.received_ms,
                               record.received_ms, self.max_age_ms)
                    self._apply(diff)
                self._buffer.clear()
                self._buffer_levels = 0
                return
            prior = self._prior
            if prior is not None and (record.previous_id != prior.final_id or
                                      record.final_id <= prior.final_id or
                                      record.event_ms < prior.event_ms or
                                      record.transaction_ms < prior.transaction_ms):
                raise DepthError("duplicate, reordered or missing diff")
            self._prior = record
            if self._snapshot is None:
                count = len(record.bids) + len(record.asks)
                if (len(self._buffer) >= self.max_buffer_events or
                        self._buffer_levels + count > self.max_buffer_levels):
                    raise DepthError("snapshot-bridge buffer exceeded bound")
                self._buffer.append(record)
                self._buffer_levels += count
                return
            self._apply(record)
        except DepthError:
            self._fault()
            raise

    def push_diff(self, raw, received_ms):
        """Parse + replay a raw diff atomically; malformed input latches fault."""
        try:
            self.accept(parse_depth_diff(raw, received_ms))
        except DepthError:
            self._fault()
            raise

    def quote(self, decision_ms) -> DepthQuote:
        if self.state != "ready" or self._quote is None:
            raise DepthError("no reconciled ready depth")
        if _ms(decision_ms) < self._quote.received_ms:
            raise DepthError("quote not yet observed at decision time")
        try:
            _fresh(self._quote.event_ms, self._quote.transaction_ms,
                   self._quote.received_ms, decision_ms, self.max_age_ms)
        except DepthError:
            self._fault()
            raise
        return self._quote


@dataclass(frozen=True, slots=True)
class MarketRuleCheck:
    """Inputs and admitted size for an instrument-checked paper estimate."""

    instrument: InstrumentSnapshot
    mark_price: Decimal
    mark_observed_ms: int
    quantity: Decimal
    round_quantity: bool


@dataclass(frozen=True, slots=True)
class TakerEstimate:
    symbol: str
    update_id: int
    provenance: str
    decision_ms: int
    received_ms: int
    side: str
    requested: Decimal
    filled: Decimal
    remaining: Decimal
    notional: Decimal
    fee: Decimal
    vwap: Decimal | None
    net_quote_cashflow: Decimal
    levels: Levels
    market_check: MarketRuleCheck | None = None

    @property
    def complete(self):
        return self.remaining == 0


def _check_market_estimate(quote, amount, instrument, mark_price, mark_observed_ms, *,
                           decision_ms, max_age_ms, round_quantity):
    if type(instrument) is not InstrumentSnapshot:
        raise DepthError("expected an immutable instrument snapshot")
    if not instrument.observed_at_ms <= decision_ms < instrument.delivery_date_ms:
        raise DepthError("instrument metadata is from the future or outside its lifecycle")
    onboard = instrument.identity.onboard_date_ms
    if quote.transaction_ms < onboard:
        raise DepthError("depth predates this instrument listing")
    mark_ms = _ms(mark_observed_ms)
    if not onboard <= mark_ms <= decision_ms or decision_ms - mark_ms > max_age_ms:
        raise DepthError("market mark is stale, from the future, or predates listing")
    mark = _decimal(mark_price, positive=True)

    try:
        instrument.identity.require_matches(VENUE, quote.symbol)
        rules = instrument.rules
        if round_quantity:
            amount = rules.round_market_quantity_down(amount)
        rules.check_market(amount, mark)
        for side_levels in (quote.bids, quote.asks):
            for price, _ in side_levels:
                rules.check_price(price)
    except InstrumentError as exc:
        raise DepthError(str(exc)) from exc
    return MarketRuleCheck(instrument, mark, mark_ms, amount, round_quantity)


def estimate_taker_fill(quote, side, quantity, *, decision_ms, fee_bps="0",
                        liquidity_fraction="1", max_age_ms=5000,
                        instrument: InstrumentSnapshot | None = None,
                        mark_price: str | Decimal | None = None,
                        mark_observed_ms: int | None = None,
                        round_quantity: bool = False) -> TakerEstimate:
    """Single hypothetical taker sweep of one already observed immutable quote.

    Supply an instrument snapshot and caller-observed mark of the same market
    to check static market lot and minimum notional before simulating. Price
    ticks are checked on recorded depth without shifting its prices.
    Opt-in rounding floors in-range requests to the market lot grid and
    leaves the discarded size in remaining. Partial executions may fall
    below order-level minima. With no metadata, preserve the depth-only model.
    """
    if not isinstance(quote, (DepthSnapshot, DepthQuote)) or side not in ("buy", "sell"):
        raise DepthError("expected immutable depth and taker side buy/sell")
    _fresh(quote.event_ms, quote.transaction_ms, quote.received_ms, decision_ms, max_age_ms)
    amount = _decimal(quantity, positive=True)
    rate = _decimal(fee_bps)
    fraction = _decimal(liquidity_fraction)
    if rate >= 10_000 or fraction > 1:
        raise DepthError("invalid fee or visible liquidity fraction")
    if type(round_quantity) is not bool:
        raise DepthError("round_quantity must be boolean")
    market_check = None
    if instrument is not None:
        market_check = _check_market_estimate(
            quote, amount, instrument, mark_price, mark_observed_ms,
            decision_ms=decision_ms, max_age_ms=max_age_ms, round_quantity=round_quantity,
        )
    elif mark_price is not None or mark_observed_ms is not None or round_quantity:
        raise DepthError("market mark and rounding require instrument metadata")

    size = market_check.quantity if market_check is not None else amount
    with localcontext(_CTX):
        remaining, notional = size, _ZERO
        consumed = []
        levels = quote.asks if side == "buy" else quote.bids
        for price, visible in levels:
            quantity_at_level = min(remaining, visible * fraction)
            if quantity_at_level > 0:
                remaining -= quantity_at_level
                notional += quantity_at_level * price
                consumed.append((price, quantity_at_level))
            if remaining == 0:
                break
        filled = size - remaining
        fee = notional * rate / 10_000
        vwap = notional / filled if filled != 0 else None
        net = (-notional if side == "buy" else notional) - fee
        unfilled = amount - filled
    return TakerEstimate(quote.symbol, quote.update_id, quote.provenance, decision_ms,
                         quote.received_ms, side, amount, filled, unfilled, notional, fee,
                         vwap, net, tuple(consumed), market_check)


def _encode(record):
    if isinstance(record, StreamReset):
        data = {"kind":"reset", "symbol":record.symbol, "received_ms":record.received_ms}
    elif isinstance(record, (DepthSnapshot, DepthDiff)):
        data = {"kind":"snapshot" if isinstance(record, DepthSnapshot) else "diff",
                "symbol":record.symbol, "received_ms":record.received_ms,
                "E":record.event_ms, "T":record.transaction_ms,
                "bids":[[format(p,"f"),format(q,"f")] for p,q in record.bids],
                "asks":[[format(p,"f"),format(q,"f")] for p,q in record.asks]}
        if isinstance(record, DepthSnapshot):
            data.update(lastUpdateId=record.update_id, provenance=record.provenance)
        else:
            data.update(U=record.first_id,u=record.final_id,pu=record.previous_id)
    else:
        raise DepthError("unsupported depth record")
    return json.dumps(data, separators=(",",":"), allow_nan=False)+"\n"


def _unique_keys(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise DepthError("duplicate JSON key in depth tape")
        result[k] = v
    return result


def _decode(raw):
    if not isinstance(raw, dict):
        raise DepthError("invalid depth tape record")
    kind = raw.get("kind")
    essential = {"kind","symbol","received_ms"}
    if kind == "reset" and set(raw) == essential:
        return StreamReset(raw["symbol"], raw["received_ms"])
    essential |= {"E","T","bids","asks"}
    if kind == "snapshot" and set(raw) == essential | {"lastUpdateId","provenance"}:
        return parse_depth_snapshot(raw,raw["symbol"],raw["received_ms"],provenance=raw["provenance"])
    if kind == "diff" and set(raw) == essential | {"U","u","pu"}:
        return parse_depth_diff(dict(e="depthUpdate", s=raw["symbol"], E=raw["E"], T=raw["T"],
                                     U=raw["U"],u=raw["u"],pu=raw["pu"],
                                     b=raw["bids"],a=raw["asks"]),raw["received_ms"])
    raise DepthError("unexpected depth tape record fields")


class DepthRecorder:
    """Bounded typed JSON-lines capture. No silent dropping or fake continuity."""

    def __init__(self, *, max_records=10_000, max_bytes=8*1024*1024):
        self.max_records = _uint(max_records, "tape records", minimum=1, maximum=_MAX_TAPE_RECORDS)
        self.max_bytes = _uint(max_bytes, "tape bytes", minimum=len(_HEADER)+1, maximum=_MAX_TAPE_BYTES)
        self._lines = []
        self._used = len(_HEADER)
        self._stamp = 0
        self._faulted = False

    def append(self, record):
        if self._faulted:
            raise DepthError("depth tape already faulted")
        try:
            line = _encode(record)
            if record.received_ms < self._stamp:
                raise DepthError("depth tape receipt time regressed")
            size = len(line.encode("utf-8"))
            if len(self._lines) >= self.max_records or self._used + size > self.max_bytes:
                raise DepthError("depth tape exceeded configured bounds")
        except DepthError:
            self._faulted = True
            raise
        self._stamp = record.received_ms
        self._used += size
        self._lines.append(line)

    def save(self, path: str | Path):
        if self._faulted or not self._lines:
            raise DepthError("refusing to save empty or faulted tape")
        temp = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n",
                                             dir=Path(path).parent, delete=False) as f:
                temp = f.name
                f.write(_HEADER)
                f.writelines(self._lines)
            os.replace(temp, path)
        finally:
            if temp is not None:
                Path(temp).unlink(missing_ok=True)


def load_tape(path: str | Path):
    """Read a bounded validated tape; provenance labels are not authenticated."""
    with Path(path).open("rb") as f:
        raw = f.read(_MAX_TAPE_BYTES+1)
    if len(raw)>_MAX_TAPE_BYTES or not raw.endswith(b"\n"):
        raise DepthError("oversized or incomplete depth tape")
    try:
        lines=raw.decode("utf-8").splitlines()
        if not 2 <= len(lines) <= _MAX_TAPE_RECORDS+1 or lines[0] != _HEADER.strip():
            raise DepthError("invalid depth tape header or count")
        result=[]
        prev=0
        for line in lines[1:]:
            rec=_decode(json.loads(line,object_pairs_hook=_unique_keys))
            if rec.received_ms < prev:
                raise DepthError("depth tape receipt time regressed")
            result.append(rec)
            prev=rec.received_ms
        return tuple(result)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise DepthError("invalid depth tape") from exc
