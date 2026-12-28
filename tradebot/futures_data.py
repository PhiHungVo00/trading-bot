"""Closed, grid-aligned USDT linear perpetual trade/mark candles + settled funding.

Only fixed public GET endpoints; no keys, account state or order submission.
Provider contract: https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data

All ranges are half-open [start, end) UTC. Trade volume is in base units;
mark candles carry zero volume (the provider's volume field is unused).
Funding is event data, never forward-filled, inferred, or assigned a fixed
8-hour schedule. A silence beyond 24 hours is rejected for this simulator;
shorter missing events cannot always be distinguished from a schedule change.
Saved JSON is validated but not an independently authenticated price feed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlencode

from .data import INTERVALS, MarketDataError, _get_json, _numbers
from .models import Candle, finite_number


_VENUE = "binance-usdm"
_BASE = "https://fapi.binance.com/fapi/v1/"
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_INTERVALS = {key: sec for key, sec in INTERVALS.items() if key != "1s"}
_BAR_PAGE = 499  # lower public API request weight than 500+; keep calls bounded
_FUNDING_PAGE = 1000
_MAX_BARS = 50000
_MAX_EVENTS = 200000
_MAX_BYTES = 48 * 1024 * 1024
_MAX_FUNDING_SILENCE = timedelta(days=1, seconds=5)
_SCHEMA = "tradebot.perpetual-dataset.v1"


def _millis(dt: datetime) -> int:
    if not isinstance(dt,datetime) or dt.utcoffset() is None or dt.microsecond % 1000:
        raise MarketDataError("expected timezone-aware datetime with millisecond precision")
    delta = dt - _EPOCH
    result = (delta.days * 86400 + delta.seconds) * 1000 + delta.microseconds // 1000
    if result < 0:
        raise MarketDataError("negative market timestamp")
    return result


def _time(ms: int) -> datetime:
    if type(ms) is not int or ms < 0:
        raise MarketDataError("expected nonnegative exchange milliseconds")
    try:
        return _EPOCH + timedelta(milliseconds=ms)
    except OverflowError as exc:
        raise MarketDataError("exchange time out of range") from exc


def _symbol(s: str) -> str:
    if not isinstance(s,str) or not re.fullmatch(r"[A-Za-z0-9]{1,24}USDT", s,re.ASCII|re.I):
        raise MarketDataError("expected a USDT linear perpetual symbol, e.g. BTCUSDT")
    return s.upper()


def _step(interval: str) -> int:
    if not isinstance(interval,str) or interval not in _INTERVALS:
        raise MarketDataError("unsupported fixed perpetual candle interval")
    return _INTERVALS[interval] * 1000


@dataclass(frozen=True, slots=True)
class FundingEvent:
    timestamp: datetime
    rate: float      # signed decimal fraction, NOT percent
    mark_price: float

    def __post_init__(self):
        object.__setattr__(self,"timestamp",_time(_millis(self.timestamp)))
        object.__setattr__(self,"rate",finite_number("funding rate",self.rate))
        object.__setattr__(self,"mark_price",finite_number("funding mark price",self.mark_price))
        if self.mark_price <= 0:
            raise MarketDataError("funding mark price must be positive")


@dataclass(frozen=True, slots=True)
class FuturesDataset:
    symbol: str
    interval: str
    trades: tuple[Candle, ...]
    marks: tuple[Candle, ...]
    funding: tuple[FundingEvent, ...]
    venue: str = _VENUE

    def __post_init__(self):
        object.__setattr__(self,"symbol",_symbol(self.symbol))
        step = _step(self.interval)
        if self.venue not in (_VENUE, "synthetic", "custom"):
            raise MarketDataError("unknown dataset venue")
        for k in ("trades","marks","funding"):
            object.__setattr__(self,k,tuple(getattr(self,k)))
        if (not 1 <= len(self.trades) <= _MAX_BARS or len(self.trades) != len(self.marks)
                or len(self.funding) > _MAX_EVENTS):
            raise MarketDataError("invalid trade/mark/funding counts")
        if not isinstance(self.trades[0],Candle):
            raise MarketDataError("expected trade candle")
        start = _millis(self.trades[0].timestamp)
        if start % step:
            raise MarketDataError("off-grid start")
        for index,(trade,mark) in enumerate(zip(self.trades,self.marks)):
            if (not isinstance(trade,Candle) or not isinstance(mark,Candle)
                    or _millis(trade.timestamp) != start + index*step
                    or mark.timestamp != trade.timestamp):
                raise MarketDataError("trade/mark data gap, duplicate, or off-grid timestamp")
        end = _time(start + step * len(self.trades))
        previous = None
        for event in self.funding:
            if (not isinstance(event,FundingEvent) or not self.trades[0].timestamp <= event.timestamp < end
                    or previous is not None and event.timestamp <= previous):
                raise MarketDataError("duplicate, unordered, or out-of-range funding event")
            if self.venue == _VENUE and event.timestamp - (previous or self.trades[0].timestamp) > _MAX_FUNDING_SILENCE:
                raise MarketDataError("unexplained funding history gap")
            previous = event.timestamp
        if self.venue == _VENUE and end - (previous or self.trades[0].timestamp) > _MAX_FUNDING_SILENCE:
            raise MarketDataError("unexplained funding history gap")


def _bars(endpoint, symbol, interval, first, stop, step, timeout):
    result = []
    cursor = first
    while cursor < stop:
        count = min(_BAR_PAGE, (stop-cursor)//step, max(1,200*86400000//step))
        page_stop = cursor + count*step
        args = ({"pair":symbol,"contractType":"PERPETUAL"} if endpoint == "continuousKlines"
                else {"symbol":symbol})
        args.update(interval=interval, startTime=cursor, endTime=page_stop-1, limit=count)
        page = _get_json(_BASE + endpoint + "?" + urlencode(args), timeout)
        if not isinstance(page,list) or len(page) != count:
            raise MarketDataError(f"missing or unexpected {endpoint} candles at {_time(cursor).isoformat()}")
        for row in page:
            if (not isinstance(row,list) or len(row)!=12 or type(row[0]) is not int
                    or row[0]!=cursor or type(row[6]) is not int or row[6]!=cursor+step-1):
                raise MarketDataError(f"invalid {endpoint} timestamps or gap")
            try:
                values = _numbers(row[1:6] if endpoint=="continuousKlines" else row[1:5])
                result.append(Candle(_time(cursor),*values,*([0.0] if endpoint=="markPriceKlines" else [])))
            except ValueError as exc:
                raise MarketDataError(f"invalid {endpoint} OHLCV") from exc
            cursor += step
    return tuple(result)


def _funding(symbol, first, stop, timeout):
    cursor = first
    result = []
    while cursor < stop:
        params = dict(symbol=symbol,startTime=cursor,endTime=stop-1,limit=_FUNDING_PAGE)
        page = _get_json(_BASE + "fundingRate?" + urlencode(params),timeout)
        if not isinstance(page,list) or len(page)>_FUNDING_PAGE or len(result)+len(page)>_MAX_EVENTS:
            raise MarketDataError("invalid funding page size")
        for row in page:
            if (not isinstance(row,dict) or row.get("symbol")!=symbol or type(row.get("fundingTime")) is not int
                    or not cursor <= row["fundingTime"] < stop):
                raise MarketDataError("unexpected symbol, timestamp, or order in funding response")
            stamp = row["fundingTime"]
            try:
                rate, mark = _numbers([row.get("fundingRate"),row.get("markPrice")])
                result.append(FundingEvent(_time(stamp),rate,mark))
            except ValueError as exc:
                raise MarketDataError("invalid settled funding rate/mark") from exc
            cursor = stamp + 1  # provider startTime is inclusive, in milliseconds
        if len(page) < _FUNDING_PAGE:
            break
    return tuple(result)


def fetch_futures(symbol: str="BTCUSDT", interval: str="1h", limit: int=240, *,
                  start: datetime|None=None, timeout: float=10.0) -> FuturesDataset:
    """Fetch exactly limit closed bars, or fail. start=None ends at last closed bar.

    Explicit start may be an aware datetime in any zone; must lie on the UTC
    interval grid. Only the fixed first/last range is accepted; no shortening
    a request at listing boundaries or because data is unavailable.
    """
    s,step = _symbol(symbol),_step(interval)
    if type(limit) is not int or not 1 <= limit <= _MAX_BARS:
        raise MarketDataError(f"limit must be an integer from 1 to {_MAX_BARS}")
    if type(timeout) not in (int,float) or not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise MarketDataError("timeout must be finite, positive, and at most 60 seconds")
    first = None if start is None else _millis(start)
    if first is not None and first % step:
        raise MarketDataError("requested start does not align to UTC candle grid")
    clock = _get_json(_BASE + "time",timeout)
    if not isinstance(clock,dict) or type(clock.get("serverTime")) is not int or clock["serverTime"] <= 0:
        raise MarketDataError("invalid futures exchange clock")
    latest_stop = clock["serverTime"]//step*step
    if first is None:
        first = latest_stop-limit*step
    stop = first+limit*step
    if first < 0 or stop > latest_stop:
        raise MarketDataError("requested range must contain only closed candles")
    return FuturesDataset(s,interval,
        _bars("continuousKlines",s,interval,first,stop,step,timeout),
        _bars("markPriceKlines",s,interval,first,stop,step,timeout),
        _funding(s,first,stop,timeout))


def save_dataset(dataset: FuturesDataset, path: str|Path) -> None:
    """Atomically write a portable single-file dataset; all timestamps are UTC ms."""
    if not isinstance(dataset,FuturesDataset):
        raise MarketDataError("expected a validated futures dataset")
    def rows(candles):
        return [[_millis(c.timestamp),c.open,c.high,c.low,c.close,c.volume] for c in candles]
    obj = dict(schema=_SCHEMA,venue=dataset.venue,symbol=dataset.symbol,interval=dataset.interval,
               trades=rows(dataset.trades),marks=rows(dataset.marks),
               funding=[[_millis(e.timestamp),e.rate,e.mark_price] for e in dataset.funding])
    temp = None
    try:
        with tempfile.NamedTemporaryFile("w",encoding="utf-8",dir=Path(path).parent,delete=False) as f:
            temp = f.name
            json.dump(obj,f,separators=(",",":"),allow_nan=False); f.write("\n")
        os.replace(temp,path)
    finally:
        if temp is not None:
            Path(temp).unlink(missing_ok=True)


def load_dataset(path: str|Path) -> FuturesDataset:
    """Load and fully validate an offline JSON dataset, without issuing any requests."""
    with Path(path).open("rb") as f:
        raw = f.read(_MAX_BYTES+1)
    if len(raw)>_MAX_BYTES:
        raise MarketDataError("dataset exceeds size limit")
    try:
        obj = json.loads(raw)
        keys={"schema","venue","symbol","interval","trades","marks","funding"}
        if not isinstance(obj,dict) or set(obj)!=keys or obj["schema"]!=_SCHEMA:
            raise ValueError("unexpected dataset format")
        def decode(key,n,factory,cap):
            values=obj[key]
            if not isinstance(values,list) or len(values)>cap:
                raise ValueError("invalid dataset series "+key)
            out=[]
            for row in values:
                if not isinstance(row,list) or len(row)!=n:
                    raise ValueError("invalid dataset row in "+key)
                out.append(factory(_time(row[0]),*row[1:]))
            return tuple(out)
        return FuturesDataset(obj["symbol"],obj["interval"],decode("trades",6,Candle,_MAX_BARS),
                              decode("marks",6,Candle,_MAX_BARS),decode("funding",3,FundingEvent,_MAX_EVENTS),
                              obj["venue"])
    except (ValueError,TypeError,OverflowError,RecursionError) as exc:
        raise MarketDataError(f"invalid perpetual dataset: {exc}") from exc
