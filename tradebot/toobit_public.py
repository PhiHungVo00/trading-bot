"""Bounded read-only Toobit market observations; no trading and no implicit IO."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from decimal import Decimal
from http.client import HTTPException
import json
import re
import socket
import ssl
import threading
import time
from typing import ClassVar
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

_HOST = "https://api.toobit.com"
_SYMBOL = "BTC-SWAP-USDT"
_DEPTH = "/quote/v1/depth?symbol=" + _SYMBOL + "&limit=5"
_KLINES = "/quote/v1/klines?symbol=" + _SYMBOL + "&interval=1m&limit=3"
_MINUTE = 60_000
_CAP = 32_768
_AGE = 15_000
_NUM = re.compile(r"[0-9]{1,18}(?:\.[0-9]{1,18})?")
Levels = tuple[tuple[Decimal, Decimal], ...]


class Unavailable(ValueError):
    """No usable observation; only fixed local error descriptions."""


class _BlockRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _now():
    return time.time_ns() // 1_000_000


def _ts(value):
    if type(value) is not int or not 0 < value < 10**14:
        raise Unavailable("invalid timestamp")
    return value


def _number(value, *, zero=False):
    if not isinstance(value, str) or not _NUM.fullmatch(value):
        raise Unavailable("invalid native decimal")
    number = Decimal(value)
    if not zero and number == 0:
        raise Unavailable("nonpositive price or depth")
    return number


def _side(raw, bid):
    if not isinstance(raw, list) or not 1 <= len(raw) <= 5:
        raise Unavailable("missing or excessive depth")
    levels = []
    for row in raw:
        if not isinstance(row, list) or len(row) != 2:
            raise Unavailable("malformed depth level")
        levels.append((_number(row[0]), _number(row[1])))
    if len({p for p, _ in levels}) != len(levels):
        raise Unavailable("duplicate depth level")
    return tuple(sorted(levels, reverse=bid))


@dataclass(frozen=True, slots=True)
class Book:
    event_ms: int
    received_ms: int
    bids: Levels
    asks: Levels
    provenance: str
    symbol: ClassVar[str] = _SYMBOL
    venue: ClassVar[str] = "toobit"
    market: ClassVar[str] = "linear-perpetual"
    size_unit: ClassVar[str] = "native-depth-quantity-unverified"
    sequence: ClassVar[None] = None


@dataclass(frozen=True, slots=True)
class Bar:
    open_ms: int
    received_ms: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    native_volume: Decimal
    provenance: str
    symbol: ClassVar[str] = _SYMBOL


def _book(raw, received_ms, provenance):
    if not isinstance(raw, dict):
        raise Unavailable("unexpected depth response")
    event = _ts(raw.get("t"))
    if not 0 <= _ts(received_ms) - event <= _AGE:
        raise Unavailable("future or stale book")
    bids, asks = _side(raw.get("b"), True), _side(raw.get("a"), False)
    if bids[0][0] >= asks[0][0]:
        raise Unavailable("crossed or locked book")
    return Book(event, received_ms, bids, asks, provenance)


def _bars(raw, cutoff, received_ms, provenance):
    if not isinstance(raw, list) or len(raw) != 3:
        raise Unavailable("incomplete candle window")
    if not cutoff <= _ts(received_ms) < cutoff + _MINUTE + _AGE:
        raise Unavailable("stale candle window")
    result = []
    for i, row in enumerate(raw):
        if not isinstance(row, list) or not 8 <= len(row) <= 16:
            raise Unavailable("malformed candle")
        start = _ts(row[0])
        if start != cutoff - (3 - i) * _MINUTE:
            raise Unavailable("gap, duplicate or unclosed candle")
        op, hi, lo, cl = map(_number, row[1:5])
        if not lo <= min(op, cl) <= max(op, cl) <= hi:
            raise Unavailable("invalid OHLC range")
        result.append(Bar(start, received_ms, op, hi, lo, cl, _number(row[5], zero=True), provenance))
    return tuple(result)


def _json_integer(token):
    if len(token) > 20:
        raise Unavailable("integer outside provider schema")
    return int(token)


def _nonfinite(_):
    raise Unavailable("non-finite provider JSON")


def _object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Unavailable("duplicate JSON key")
    return obj


class PublicFeed:
    """One fixed symbol; max 60 GETs per instance, >=5 s apart, no retry loop."""

    def __init__(self, *, enabled=False):
        self._enabled = enabled is True
        self._opener = build_opener(_BlockRedirect())
        self._lock = threading.Lock()
        self._next = 0.0
        self._count = 0
        self._stopped = False
        self._last_book = None

    def _get(self, route):
        # Called under lock by the two fixed operations. No public URL override.
        if route != _DEPTH and not re.fullmatch(
            re.escape(_KLINES) + r"&startTime=[0-9]{10,14}&endTime=[0-9]{10,14}", route
        ):
            raise Unavailable("unsupported public request")
        if not self._enabled:
            raise Unavailable("explicit public-data opt-in required")
        if self._stopped or self._count >= 60:
            raise Unavailable("public feed stopped")
        now = time.monotonic()
        if now < self._next:
            raise Unavailable("local rate limit")
        self._next = now + 5.0
        self._count += 1
        url = _HOST + route
        request = Request(url, headers={"Accept": "application/json"}, method="GET")
        try:
            with self._opener.open(request, timeout=4) as response:
                if response.geturl() != url or response.status != 200:
                    raise Unavailable("unexpected HTTP response")
                if response.headers.get_content_type() != "application/json":
                    raise Unavailable("expected JSON response")
                body = bytearray()
                while True:
                    if time.monotonic() - now >= 5:
                        raise Unavailable("response deadline exceeded")
                    piece = response.read1(4096)
                    if not piece:
                        break
                    body.extend(piece)
                    if len(body) > _CAP:
                        raise Unavailable("response too large")
                result = json.loads(body, object_pairs_hook=_object, parse_int=_json_integer,
                                    parse_constant=_nonfinite)
        except HTTPError as exc:
            code = exc.code
            exc.close()
            if code in {401, 403, 407, 418, 429, 451} or 300 <= code < 400:
                self._stopped = True
            raise Unavailable(f"provider HTTP {code}") from None
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            raise Unavailable("invalid provider JSON") from None
        except (URLError, HTTPException, OSError) as exc:
            cause = exc.reason if isinstance(exc, URLError) else exc
            detail = ("public DNS unavailable" if isinstance(cause, socket.gaierror)
                      else "public request timed out" if isinstance(cause, TimeoutError)
                      else "public TLS unavailable" if isinstance(cause, ssl.SSLError)
                      else "public transport unavailable")
            raise Unavailable(detail) from None
        return result, _now()

    def depth(self):
        with self._lock:
            raw, received = self._get(_DEPTH)
            book = _book(raw, received, "toobit-public-rest")
            if self._last_book is not None:
                if book.event_ms <= self._last_book:
                    raise Unavailable("duplicate or regressed matching time")
                if book.event_ms - self._last_book > _MINUTE:
                    self._stopped = True
                    raise Unavailable("observation gap; begin a new series")
            self._last_book = book.event_ms
            return book

    def candles(self):
        with self._lock:
            # 2 s settlement allowance. Specify the window: no implicit open candle.
            cutoff = (_now() - 2_000) // _MINUTE * _MINUTE
            raw, received = self._get(
                f"{_KLINES}&startTime={cutoff-3*_MINUTE}&endTime={cutoff-1}"
            )
            return _bars(raw, cutoff, received, "toobit-public-rest")


def main(argv=None):
    """Metadata-only, no raw market-price output or persisted tape."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=("depth", "candles"))
    cli.add_argument("--public", action="store_true", help="allow one public HTTPS GET")
    args = cli.parse_args(argv)
    feed = PublicFeed(enabled=args.public)
    try:
        if args.kind == "depth":
            item = feed.depth()
            result = {"kind": "depth", "age_ms": item.received_ms-item.event_ms,
                      "bids": len(item.bids), "asks": len(item.asks)}
        else:
            result = {"kind": "closed-1m-candles", "count": len(feed.candles())}
    except Unavailable as exc:
        print(json.dumps({"status": "unavailable", "reason": str(exc)}))
        return 2
    print(json.dumps({"status": "observed", "symbol": _SYMBOL, **result}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
