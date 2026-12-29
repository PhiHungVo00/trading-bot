"""Bounded read-only Toobit market observations; no trading and no implicit IO."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from decimal import Decimal
from http.client import HTTPException
import json
import os
import sys
import re
import socket
import ssl
import threading
import time
from typing import ClassVar
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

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


def _windows_direct():
    """Read policy flags only (never resolve a PAC, fetch WPAD, or decode a URL)."""
    import ctypes as ct

    class Current(ct.Structure):
        _fields_ = [("auto", ct.c_int), ("pac", ct.c_void_p), ("proxy", ct.c_void_p),
                    ("bypass", ct.c_void_p)]

    class Machine(ct.Structure):
        _fields_ = [("access", ct.c_uint32), ("proxy", ct.c_void_p), ("bypass", ct.c_void_p)]

    winhttp = ct.WinDLL("winhttp", winmode=0x800)  # system32
    free = ct.WinDLL("kernel32", winmode=0x800).GlobalFree
    free.argtypes, free.restype = [ct.c_void_p], ct.c_void_p
    current, machine = Current(), Machine()
    user_config = winhttp.WinHttpGetIEProxyConfigForCurrentUser
    default_config = winhttp.WinHttpGetDefaultProxyConfiguration
    for function, kind in ((user_config, Current), (default_config, Machine)):
        function.argtypes, function.restype = [ct.POINTER(kind)], ct.c_int
    try:
        if not user_config(ct.byref(current)) or not default_config(ct.byref(machine)):
            return False
        return (not current.auto and not current.pac and not current.proxy
                and machine.access == 1 and not machine.proxy)  # WINHTTP_ACCESS_TYPE_NO_PROXY
    finally:
        for ptr in (current.pac, current.proxy, current.bypass, machine.proxy, machine.bypass):
            if ptr:
                free(ptr)


def _require_direct():
    # A bypass/no_proxy exception is not permission to ignore a configured proxy.
    # Look at key names only; don't materialize potentially credential-bearing values.
    if any(key.lower().endswith("_proxy") and key.lower() != "no_proxy" for key in os.environ):
        raise Unavailable("proxy policy prevents a direct request")
    if sys.platform == "win32":
        try:
            if _windows_direct():
                return
        except (OSError, AttributeError):
            pass
    elif sys.platform.startswith("linux") and not any(
        name in os.environ for name in ("XDG_CURRENT_DESKTOP", "DESKTOP_SESSION", "DISPLAY",
                                        "WAYLAND_DISPLAY")
    ):
        # Headless Linux urllib's effective proxy source is its process environment.
        return
    # Other desktops may have PAC/WPAD policies that urllib cannot enumerate.
    raise Unavailable("direct network policy unverified")


def _now():
    return time.time_ns() // 1_000_000


_NS_PER_MS = 1_000_000


def _stamp():
    # Bracket the UTC sample: if the thread is descheduled during this read, the
    # resulting interval must get wider or fail closed, never more precise.
    before = time.monotonic_ns()
    return before, _now(), time.monotonic_ns()


def _receipt_bounds(start, end):
    a, utc_a, b = start
    c, utc_b, d = end
    _ts(utc_a)
    _ts(utc_b)
    if not a <= b <= c <= d or d - a >= 5_000 * _NS_PER_MS:
        raise Unavailable("unreliable local receipt clock")
    if max(b-a, d-c) > 5 * _NS_PER_MS:
        raise Unavailable("uncertain local clock sample")
    # Integer UTC reads truncate to ms. Project the first onto the final sample
    # using bounded monotonic elapsed time. A 1 ms drift budget over this <=5 s
    # request is for detecting local clock movement, NOT a venue grace period.
    low = utc_a + (c-b) // _NS_PER_MS - 1
    high = utc_a + (d-a+_NS_PER_MS-1) // _NS_PER_MS + 1
    if not low <= utc_b <= high:
        raise Unavailable("local UTC changed during request")
    return low, high


def _check_book_age(event, low, high):
    # The whole plausible age interval must be in [0, _AGE]. Neither one RTT,
    # midpoint assumptions nor the event's own timestamp synchronizes clocks.
    if event > high:
        raise Unavailable("future book relative to local UTC; clock offset unverified")
    if low - event > _AGE:
        raise Unavailable("stale book")
    if event > low or high - event > _AGE:
        raise Unavailable("uncertain book freshness")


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
    received_ms = _ts(received_ms)
    _check_book_age(event, received_ms, received_ms)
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
        # Do not discover proxy URLs as a side effect of constructing a disabled feed.
        # Explicit handler is used only with the preflight below; never bypass a refusal.
        self._opener = build_opener(_BlockRedirect(), ProxyHandler({}))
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
        _require_direct()
        self._next = now + 5.0
        self._count += 1
        url = _HOST + route
        request = Request(url, headers={"Accept": "application/json"}, method="GET")
        start = _stamp()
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
                # Stamp the last byte, not JSON parse or context-manager teardown.
                end = _stamp()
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
        low, high = _receipt_bounds(start, end)
        if route == _DEPTH and isinstance(result, dict):
            _check_book_age(_ts(result.get("t")), low, high)
        return result, end[1]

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
