"""Spot OHLCV data for simulation. No account, credentials or brokerage calls.

Schema and time semantics:
https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints
https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only
https://developers.binance.com/docs/binance-spot-api-docs/rest-api/limits
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
import tempfile
import time
from collections.abc import Iterable
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path
from typing import TextIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .models import Candle


FIELDS = ("timestamp", "open", "high", "low", "close", "volume")
INTERVALS = {"1s": 1, "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
             "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600,
             "8h": 28800, "12h": 43200, "1d": 86400}
_HOST = "https://data-api.binance.vision/api/v3/"
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)")
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_MAX_BODY = 2 * 1024 * 1024


class MarketDataError(ValueError):
    """Input data is unavailable, malformed, stale, or not a continuous series."""


def _numbers(values):
    if any(not isinstance(v, str) or not _NUMBER.fullmatch(v) for v in values):
        raise ValueError("expected decimal strings for OHLCV")
    return [float(v) for v in values]


def _continuous(rows: list[Candle], interval_seconds: int | None) -> list[Candle]:
    if interval_seconds is not None and (type(interval_seconds) is not int or interval_seconds < 1):
        raise MarketDataError("interval_seconds must be a positive integer")
    if not rows:
        raise MarketDataError("no candles")
    expected = interval_seconds
    for prev, row in zip(rows, rows[1:]):
        gap = (row.timestamp - prev.timestamp).total_seconds()
        if gap <= 0:
            raise MarketDataError(f"duplicate or out-of-order timestamp: {row.timestamp.isoformat()}")
        if expected is None:
            expected = gap
        elif gap != expected:
            raise MarketDataError(f"non-contiguous timestamps at {row.timestamp.isoformat()}: "
                                  f"expected {expected}s, found {gap}s")
    return rows


def _read_csv(stream: TextIO, interval_seconds: int | None) -> list[Candle]:
    reader = csv.reader(stream, strict=True)
    rows = []
    try:
        if next(reader, None) != list(FIELDS):
            raise ValueError("expected header " + ",".join(FIELDS))
        for values in reader:
            if len(values) != len(FIELDS) or not _TIMESTAMP.fullmatch(values[0]):
                raise ValueError("expected UTC ISO timestamp (Z/+00:00) and 5 OHLCV fields")
            timestamp = datetime.fromisoformat(values[0].replace("Z", "+00:00"))
            rows.append(Candle(timestamp, *_numbers(values[1:])))
    except (ValueError, csv.Error) as exc:
        raise MarketDataError(f"CSV line {reader.line_num}: {exc}") from exc
    return _continuous(rows, interval_seconds)


def load_csv(path: str | Path, *, interval_seconds: int | None = None) -> list[Candle]:
    """Read one fixed-cadence series of *closed* bars; never sort, fill or dedupe.

    Supply interval_seconds to detect missing bars on a known cadence; otherwise
    cadence is inferred from the first pair (uniformly undersampled data cannot
    be detected). CSVs have no close-time column; their author must exclude
    incomplete bars. Timestamps identify UTC open times. No market opens/closes
    or holiday schedules are inferred.
    """
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return _read_csv(stream, interval_seconds)


def save_csv(candles: Iterable[Candle], path: str | Path) -> None:
    """Validate before atomically replacing a CSV, even if writing fails."""
    rows = _continuous(list(candles), None)
    target = Path(path)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                         dir=target.parent, delete=False) as stream:
            tmp_path = stream.name
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(FIELDS)
            for c in rows:
                writer.writerow([c.timestamp.isoformat().replace("+00:00", "Z"),
                                 c.open, c.high, c.low, c.close, c.volume])
        os.replace(tmp_path, target)
    finally:
        if tmp_path is not None:
            Path(tmp_path).unlink(missing_ok=True)


def load_demo() -> list[Candle]:
    """Load 240 hourly SYNTHETIC candles, never actual or live market prices."""
    with files("tradebot").joinpath("resources", "demo.csv").open(
        "r", encoding="utf-8", newline=""
    ) as stream:
        return _read_csv(stream, 3600)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _get_json(url: str, timeout: float):
    opener = build_opener(_NoRedirect())
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "tradebot-paper/1"})
    for attempt in range(3):
        delay = 2 ** attempt
        try:
            with opener.open(request, timeout=timeout) as response:
                raw = response.read(_MAX_BODY + 1)
            if len(raw) > _MAX_BODY:
                raise MarketDataError("public market data response is too large")
            try:
                return json.loads(raw)
            except (ValueError, RecursionError) as exc:
                raise MarketDataError("invalid market data JSON") from exc
        except HTTPError as exc:
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            exc.close()
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise MarketDataError(f"public market data HTTP {exc.code}; no data imported") from exc
            if retry_after is not None:
                if not re.fullmatch(r"[0-9]{1,3}", retry_after) or int(retry_after) > 8:
                    raise MarketDataError(f"HTTP {exc.code}; respect Retry-After before retrying") from exc
                delay = max(delay, int(retry_after))
        except (TimeoutError, URLError, ConnectionError) as exc:
            if attempt == 2:
                raise MarketDataError("public market data request failed after 3 attempts") from exc
        time.sleep(delay)
    raise AssertionError("retry loop exhausted")  # pragma: no cover


def fetch_candles(symbol: str = "BTCUSDT", interval: str = "1h", limit: int = 100,
                  *, timeout: float = 10.0) -> list[Candle]:
    """Fetch up to 1000 closed spot candles, using exchange time, not local time.

    Read-only fixed HTTPS host. A new listing can yield fewer than requested.
    Reject stale, missing intermediate or out-of-order data. No redirects,
    private routes, credentials or fallback to fabricated prices.
    """
    if not isinstance(symbol, str) or not re.fullmatch(r"[A-Za-z0-9]{2,30}", symbol, re.ASCII):
        raise MarketDataError("expected a simple spot symbol such as BTCUSDT")
    if interval not in INTERVALS:
        raise MarketDataError("unsupported interval; use " + ", ".join(INTERVALS))
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise MarketDataError("limit must be an integer from 1 to 1000")
    if (type(timeout) not in (float, int) or not math.isfinite(timeout)
            or not 0 < timeout <= 60):
        raise MarketDataError("timeout must be greater than 0 and at most 60 seconds")
    clock = _get_json(_HOST + "time", timeout)
    now = clock.get("serverTime") if isinstance(clock, dict) else None
    if type(now) is not int or now < 1:
        raise MarketDataError("invalid exchange time")
    period = INTERVALS[interval] * 1000
    end = now // period * period - 1
    query = urlencode({"symbol": symbol.upper(), "interval": interval, "endTime": end, "limit": limit})
    payload = _get_json(_HOST + "klines?" + query, timeout)
    if not isinstance(payload, list) or len(payload) > limit:
        raise MarketDataError("unexpected market data response shape")
    candles = []
    last_close = None
    for row in payload:
        if not isinstance(row, list) or len(row) != 12:
            raise MarketDataError("invalid market data candle shape")
        start, close = row[0], row[6]
        if (type(start) is not int or type(close) is not int or start < 0 or
                start % period != 0 or close != start + period - 1):
            raise MarketDataError("invalid interval or candle timestamps")
        if close > end:
            continue
        try:
            dt = datetime.fromtimestamp(start // 1000, timezone.utc)
            candles.append(Candle(dt, *_numbers(row[1:6])))
        except (ValueError, OverflowError, OSError) as exc:
            raise MarketDataError("invalid exchange OHLCV or timestamp") from exc
        last_close = close
    _continuous(candles, INTERVALS[interval])
    if last_close != end:
        raise MarketDataError("latest closed candle is missing; refusing stale data")
    return candles
