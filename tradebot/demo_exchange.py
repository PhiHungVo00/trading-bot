"""Read-only Binance USDⓈ-M demo connectivity checks. No order methods."""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
import getpass
import hashlib
import hmac
from http.client import HTTPException
import json
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import warnings

_HOST = "https://demo-fapi.binance.com"
_TIME, _MARK, _BALANCE = "/fapi/v1/time", "/fapi/v1/premiumIndex", "/fapi/v3/balance"
_LIMIT = 64 * 1024


class DemoError(ValueError):
    """Actionable error with no URL query, account identifiers or secrets."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise DemoError("Demo endpoint redirected; no redirect followed.")


def _get(path: str, query: str = "", api_key: str = ""):
    if path not in (_TIME, _MARK, _BALANCE) or bool(api_key) != (path == _BALANCE):
        raise DemoError("Unsupported demo request.")
    # No configurable base URL, POST method, credentials from disk, or redirect.
    headers = {"Accept": "application/json", "Cache-Control": "no-cache"}
    if api_key:
        headers["X-MBX-APIKEY"] = api_key
    req = Request(_HOST + path + ("?" + query if query else ""), headers=headers, method="GET")
    # Never forward signed reads through an environment-configured proxy.
    opener = build_opener(_NoRedirect(), *([ProxyHandler({})] if api_key else []))
    try:
        with opener.open(req, timeout=8) as response:
            if response.status != 200:
                raise DemoError("Unexpected HTTP status from demo endpoint.")
            raw = response.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            raise DemoError("Demo API response too large.")
        return json.loads(raw)
    except HTTPError as exc:
        code = exc.code
        exc.close()
        raise DemoError(f"Demo API returned HTTP {code}. No fallback to live.") from None
    except (HTTPException, URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        raise DemoError("Demo API unavailable or returned invalid JSON. No fallback to live.") from None


def _stamp(value):
    if type(value) is not int or not 0 < value < 10**14:
        raise DemoError("Invalid exchange timestamp.")
    return value


def _decimal_text(value, *, positive=False):
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,20}(\.[0-9]{1,20})?", value):
        raise DemoError("Invalid decimal in demo API response.")
    try:
        if positive and Decimal(value) <= 0:
            raise DemoError("Non-positive demo mark price.")
    except InvalidOperation:
        raise DemoError("Invalid demo decimal.") from None
    return value


def _server_time() -> int:
    payload = _get(_TIME)
    return _stamp(payload.get("serverTime") if isinstance(payload, dict) else None)


def probe_demo() -> dict:
    """Anonymous reachability check; neither balance access nor execution."""
    server_ms = _server_time()
    row = _get(_MARK, "symbol=BTCUSDT")
    if not isinstance(row, dict) or row.get("symbol") != "BTCUSDT":
        raise DemoError("Unexpected demo symbol or response shape.")
    mark_ms = _stamp(row.get("time"))
    now_ms = int(time.time() * 1000)
    recent = all(abs(a - b) <= 120_000 for a, b in ((now_ms, server_ms), (now_ms, mark_ms)))
    return {
        "environment": "binance_usdm_demo", "symbol": "BTCUSDT",
        "server_time_ms": server_ms, "mark_time_ms": mark_ms,
        "mark_price": _decimal_text(row.get("markPrice"), positive=True),
        "quote_within_2m_of_local_clock": recent, "account_checked": False,
        "orders_submitted": 0,
    }


def check_demo_balance(api_key: str, api_secret: str) -> dict:
    """Validate a user-supplied DEMO ONLY key; discard account IDs and non-USDT assets."""
    if not all(isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9_+.=/\-]{1,256}", s)
               for s in (api_key, api_secret)):
        raise DemoError("Invalid demo key format.")
    # Use the locally verified server timestamp so a stale/cached clock never signs a request.
    server_ms = _server_time()
    if abs(server_ms - int(time.time() * 1000)) > 5000:
        raise DemoError("Demo time and local clock differ by more than 5s; refusing signed read.")
    query = urlencode((("timestamp", server_ms), ("recvWindow", 5000)))
    signature = hmac.new(api_secret.encode("ascii"), query.encode("ascii"), hashlib.sha256).hexdigest()
    rows = _get(_BALANCE, query + "&signature=" + signature, api_key)
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        raise DemoError("Unexpected demo balance response.")
    matches = [r for r in rows if r.get("asset") == "USDT"]
    if len(matches) > 1:
        raise DemoError("Ambiguous USDT demo balance.")
    # An empty account may have no USDT row: null is intentionally not a fabricated zero.
    return {"environment": "binance_usdm_demo", "asset": "USDT",
            "wallet_balance": _decimal_text(matches[0].get("balance")) if matches else None,
            "account_checked": True, "orders_submitted": 0}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Binance USD-M demo check (never trades).")
    parser.add_argument("--account", action="store_true", help="Ask locally for DEMO HMAC credentials; read virtual balance only.")
    opts = parser.parse_args(argv)
    try:
        if opts.account:
            if not sys.stdin.isatty() or not sys.stderr.isatty():
                raise DemoError("Account check requires a local interactive terminal.")
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                key = getpass.getpass("Binance DEMO API key (hidden): ")
                secret = getpass.getpass("Binance DEMO HMAC secret (hidden): ")
            result = check_demo_balance(key, secret)
        else:
            result = probe_demo()
        print(json.dumps(result, ensure_ascii=False))
    except (DemoError, getpass.GetPassWarning, EOFError) as err:
        print(f"Demo check failed: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
