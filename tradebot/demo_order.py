"""Owner-run, bounded USD-M virtual-order smoke; intentionally not a trading engine."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, localcontext
import getpass
import hashlib
import hmac
from http.client import HTTPException
import json
from pathlib import Path
import re
import secrets
import sqlite3
import ssl
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener
import warnings

from .demo_exchange import DemoError, _NoRedirect

_HOST = "https://demo-fapi.binance.com"
_TIME = "/fapi/v1/time"
_RULES = "/fapi/v1/exchangeInfo"
_BOOK = "/fapi/v1/ticker/bookTicker"
_MARK = "/fapi/v1/premiumIndex"
_MODE = "/fapi/v1/positionSide/dual"
_POSITION = "/fapi/v3/positionRisk"
_OPEN = "/fapi/v1/openOrders"
_TEST = "/fapi/v1/order/test"
_ORDER = "/fapi/v1/order"
_PUBLIC = {("GET", p) for p in (_TIME, _RULES, _BOOK, _MARK)}
_SIGNED = {("GET", p) for p in (_MODE, _POSITION, _OPEN, _ORDER)} | {
    ("POST", _TEST), ("POST", _ORDER), ("DELETE", _ORDER),
}
_SYMBOL = "BTCUSDT"
_CAP = Decimal("125")
_ID = re.compile(r"tb_demo_[0-9a-f]{20}")
_TERMINAL = {"FILLED", "CANCELED", "EXPIRED", "EXPIRED_IN_MATCH", "REJECTED"}
_OPEN_STATUS = {"NEW", "PARTIALLY_FILLED"}
_LIMIT = 4 * 1024 * 1024


def _millis() -> int:
    return int(time.time() * 1000)


def _ts(value) -> int:
    if type(value) is not int or not 0 < value < 10**14:
        raise DemoError("Invalid demo timestamp.")
    return value


def _dec(value, *, positive=False) -> Decimal:
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,20}(\.[0-9]{1,20})?", value):
        raise DemoError("Invalid demo decimal.")
    result = Decimal(value)
    if positive and result <= 0:
        raise DemoError("Expected a positive demo decimal.")
    return result


def _notional(price: Decimal, quantity: Decimal) -> Decimal:
    # Each decimal accepted on the wire has at most 40 significant digits.
    with localcontext(prec=80):
        return price * quantity


@contextmanager
def _order_lock():
    """Serialize lifecycle and recovery across processes under this OS user."""
    try:
        connection = sqlite3.connect(Path.home() / ".tradebot-demo-order.lock", timeout=0)
        try:
            connection.execute("BEGIN EXCLUSIVE")
        except sqlite3.Error:
            connection.close()
            raise
    except (RuntimeError, sqlite3.Error):
        raise DemoError("Another demo order operation is running or its local lock is unavailable.") from None
    try:
        yield
    finally:
        connection.close()


def _txt(number: Decimal) -> str:
    return format(number, "f")


def _quantize(value: Decimal, step: Decimal, mode) -> Decimal:
    return (value / step).to_integral_value(rounding=mode) * step


def _require_dict(value):
    if not isinstance(value, dict):
        raise DemoError("Unexpected demo API response.")
    return value


def _require_rows(value):
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise DemoError("Unexpected demo API rows.")
    return value


def _transport(req: Request):
    # No proxy inheritance, host override, redirect, retry, or logging.
    try:
        # Build explicitly so SSLKEYLOGFILE cannot enable TLS session key logging.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_default_certs()
        opener = build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=context))
        with opener.open(req, timeout=8) as response:
            if response.status != 200:
                raise DemoError("Unexpected demo HTTP status.")
            raw = response.read(_LIMIT + 1)
        if len(raw) > _LIMIT:
            raise DemoError("Demo response is too large.")
        return json.loads(raw)
    except HTTPError as exc:
        code = exc.code
        exc.close()
        raise DemoError(f"Demo HTTP {code}; account/order state may be unknown.") from None
    except (URLError, TimeoutError, OSError, HTTPException, UnicodeError, json.JSONDecodeError, RecursionError):
        raise DemoError("Demo unavailable or invalid response; account/order state may be unknown.") from None


def _validate_params(method, path, params):
    """No alternate symbols, order types, IDs, destinations or extra fields."""
    values = dict(params)
    if len(values) != len(params):
        raise DemoError("Duplicate demo parameters.")
    if method == "POST" and path in (_ORDER, _TEST):
        expected = {"symbol": _SYMBOL, "side": "BUY", "positionSide": "BOTH",
                    "type": "LIMIT", "timeInForce": "GTX"}
        if (set(values) != set(expected) | {"price", "quantity", "newClientOrderId"}
                or any(values.get(k) != v for k, v in expected.items())):
            raise DemoError("Unsupported demo order parameters.")
        _id_params(values["newClientOrderId"])
        if _notional(_dec(values["price"], positive=True), _dec(values["quantity"], positive=True)) > _CAP:
            raise DemoError("Demo notional exceeds the cap.")
    elif path == _ORDER:
        if values.get("symbol") != _SYMBOL:
            raise DemoError("Only BTCUSDT demo orders can be queried or cancelled.")
        if set(values) == {"symbol", "origClientOrderId"}:
            _id_params(values["origClientOrderId"])
        elif set(values) == {"symbol", "orderId"}:
            _exchange_order_id(values["orderId"])
        else:
            raise DemoError("Exactly one smoke order ID is required.")
    elif path in (_MARK, _BOOK, _OPEN, _POSITION):
        if values != {"symbol": _SYMBOL}:
            raise DemoError("Only BTCUSDT demo checks are supported.")
    elif values:
        raise DemoError("Unexpected demo parameters.")


class DemoClient:
    """Private protocol helper; only the smoke harness calls this API."""
    def __init__(self, api_key: str, secret: str, *, transport=_transport):
        if not all(isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9_+.=/\-]{1,256}", s)
                   for s in (api_key, secret)):
            raise DemoError("Invalid demo credential format.")
        self._key = api_key
        self._secret = secret.encode("ascii")
        self._transport = transport

    def _request(self, method, path, params=(), *, signed=False):
        if (method, path) not in (_SIGNED if signed else _PUBLIC):
            raise DemoError("Unsupported demo method or path.")
        values = list(params)
        _validate_params(method, path, values)
        headers = {"Accept": "application/json", "Cache-Control": "no-cache"}
        if signed:
            # Recheck exchange clock for every signed operation, including cleanup.
            server = _ts(_require_dict(self._request("GET", _TIME)).get("serverTime"))
            if abs(server - _millis()) > 5000:
                raise DemoError("Demo clock is too far from local clock.")
            values.extend((("timestamp", server), ("recvWindow", 5000)))
            signature = hmac.new(self._secret, urlencode(values).encode("ascii"), hashlib.sha256).hexdigest()
            values.append(("signature", signature))
            headers["X-MBX-APIKEY"] = self._key
        encoded = urlencode(values)
        url = _HOST + path
        body = None
        if method == "POST":
            body = encoded.encode("ascii")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif encoded:
            url += "?" + encoded
        try:
            payload = self._transport(Request(url, headers=headers, data=body, method=method))
        except DemoError:
            raise
        except (URLError, OSError, HTTPException, ValueError):
            raise DemoError("Demo communication failed; never retry create automatically.") from None
        if isinstance(payload, dict) and "code" in payload:
            raise DemoError("Demo API declined the request; check state before any repeat.")
        return payload

    def public(self, path, params=()):
        return self._request("GET", path, params)

    def signed(self, method, path, params=()):
        return self._request(method, path, params, signed=True)


@dataclass(frozen=True)
class Plan:
    price: Decimal
    quantity: Decimal
    client_id: str

    @property
    def notional(self):
        return _notional(self.price, self.quantity)

    def params(self):
        return (("symbol", _SYMBOL), ("side", "BUY"), ("positionSide", "BOTH"),
                ("type", "LIMIT"), ("timeInForce", "GTX"),
                ("price", _txt(self.price)), ("quantity", _txt(self.quantity)),
                ("newClientOrderId", self.client_id))

    def public_summary(self):
        return {"environment": "binance_usdm_demo", "symbol": _SYMBOL,
                "side": "BUY", "type": "LIMIT", "time_in_force": "GTX",
                "price": _txt(self.price), "quantity": _txt(self.quantity),
                "notional_usdt_virtual": _txt(self.notional), "client_id": self.client_id}


def _quotes(client):
    symbol_param = (("symbol", _SYMBOL),)
    book = _require_dict(client.public(_BOOK, symbol_param))
    mark = _require_dict(client.public(_MARK, symbol_param))
    now = _millis()
    for row in (book, mark):
        if row.get("symbol") != _SYMBOL or abs(now - _ts(row.get("time"))) > 15_000:
            raise DemoError("Service symbol/quote is stale; no order.")
    bid = _dec(book.get("bidPrice"), positive=True)
    ask = _dec(book.get("askPrice"), positive=True)
    if bid >= ask or (ask - bid) / bid > Decimal(".01"):
        raise DemoError("Demo book has invalid spread.")
    return bid, _dec(mark.get("markPrice"), positive=True)


def _plan(client) -> Plan:
    rules = _require_dict(client.public(_RULES))
    rows = [r for r in _require_rows(rules.get("symbols")) if r.get("symbol") == _SYMBOL]
    if len(rows) != 1:
        raise DemoError("BTCUSDT missing or duplicated in demo rules.")
    row = rows[0]
    if (row.get("status") != "TRADING" or row.get("contractType") != "PERPETUAL"
            or row.get("quoteAsset") != "USDT" or not isinstance(row.get("orderTypes"), list)
            or not isinstance(row.get("timeInForce"), list) or "LIMIT" not in row["orderTypes"]
            or "GTX" not in row["timeInForce"]):
        raise DemoError("BTCUSDT post-only perpetual not reported as tradable.")
    filters = _require_rows(row.get("filters"))
    by_type = {f["filterType"]: f for f in filters if isinstance(f.get("filterType"), str)}
    if len(by_type) != len(filters) or not {"PRICE_FILTER", "LOT_SIZE", "MIN_NOTIONAL", "PERCENT_PRICE"} <= by_type.keys():
        raise DemoError("Incomplete or ambiguous demo exchange filters.")
    price_rules, lot, percent = [by_type[t] for t in ("PRICE_FILTER", "LOT_SIZE", "PERCENT_PRICE")]
    tick = _dec(price_rules.get("tickSize"), positive=True)
    minimum = _dec(by_type["MIN_NOTIONAL"].get("notional"), positive=True)
    step = _dec(lot.get("stepSize"), positive=True)
    bid, mark = _quotes(client)
    # Farther away than the current best bid, but respect percent price filters.
    price = _quantize(min(bid, mark) * Decimal(".97"), tick, ROUND_FLOOR)
    lower = max(_dec(price_rules.get("minPrice"), positive=True),
                mark * _dec(percent.get("multiplierDown"), positive=True))
    upper = min(_dec(price_rules.get("maxPrice"), positive=True),
                mark * _dec(percent.get("multiplierUp"), positive=True))
    if not lower <= price <= upper:
        raise DemoError("Candidate price violates demo price filters.")
    quantity = _quantize(max(_dec(lot.get("minQty"), positive=True),
                             minimum * Decimal("1.01") / price), step, ROUND_CEILING)
    if quantity > _dec(lot.get("maxQty"), positive=True) or not Decimal(0) < _notional(price, quantity) <= _CAP:
        raise DemoError("No valid demo order within the 125 virtual USDT notional cap.")
    return Plan(price, quantity, "tb_demo_" + secrets.token_hex(10))


def _clean_account(client):
    mode = _require_dict(client.signed("GET", _MODE))
    if mode.get("dualSidePosition") is not False:
        raise DemoError("Requires an existing one-way demo account; never changes account mode.")
    symbol = (("symbol", _SYMBOL),)
    if _require_rows(client.signed("GET", _OPEN, symbol)):
        raise DemoError("BTCUSDT demo account already has open orders; no smoke order.")
    for row in _require_rows(client.signed("GET", _POSITION, symbol)):
        if row.get("symbol") != _SYMBOL or _dec(row.get("positionAmt")) != 0:
            raise DemoError("BTCUSDT demo account not flat; no smoke order.")


def _id_params(client_id):
    if not isinstance(client_id, str) or not _ID.fullmatch(client_id):
        raise DemoError("Invalid dedicated smoke client ID.")
    return (("symbol", _SYMBOL), ("origClientOrderId", client_id))


def _exchange_order_id(value):
    if type(value) is not int or not 0 < value < 2**63:
        raise DemoError("Invalid demo exchange order ID.")
    return value


@dataclass(frozen=True)
class OrderInfo:
    order_id: int
    status: str
    executed: Decimal


def _order_info(payload, client_id, *, plan=None, expected_id=None):
    row = _require_dict(payload)
    status = row.get("status")
    if (row.get("symbol") != _SYMBOL or row.get("clientOrderId") != client_id
            or not isinstance(status, str) or status not in _TERMINAL | _OPEN_STATUS
            or row.get("side") != "BUY" or row.get("type") != "LIMIT"
            or row.get("timeInForce") != "GTX" or row.get("positionSide") != "BOTH"):
        raise DemoError("Demo order response did not match the dedicated smoke order.")
    order_id = _exchange_order_id(row.get("orderId"))
    price = _dec(row.get("price"), positive=True)
    quantity = _dec(row.get("origQty"), positive=True)
    if ((expected_id is not None and order_id != expected_id) or _notional(price, quantity) > _CAP
            or (plan is not None and (price, quantity) != (plan.price, plan.quantity))):
        raise DemoError("Demo order identity or parameters did not match.")
    executed = _dec(row.get("executedQty"))
    if (not 0 <= executed <= quantity
            or (status == "NEW" and executed != 0)
            or (status == "PARTIALLY_FILLED" and not 0 < executed < quantity)
            or (status == "FILLED" and executed != quantity)):
        raise DemoError("Invalid executed quantity.")
    return OrderInfo(order_id, status, executed)


@dataclass(frozen=True)
class Cleanup:
    status: str
    executed: Decimal
    cancel_attempted: bool
    cancel_acknowledged: bool


def cleanup_order(client, client_id, *, plan=None, created=None) -> Cleanup:
    """Cancel only the smoke order, then query its terminal status."""
    params = _id_params(client_id)
    order_id = created.order_id if created is not None else None
    executed = created.executed if created is not None else Decimal(0)
    if order_id is not None:
        params = (("symbol", _SYMBOL), ("orderId", order_id))

    try:
        payload = client.signed("GET", _ORDER, params)
    except DemoError:
        if plan is None:
            raise
        status = "UNKNOWN"
    else:
        # A contradictory response is not a communication failure. Never cancel it.
        first = _order_info(payload, client_id, plan=plan, expected_id=order_id)
        order_id, status = first.order_id, first.status
        executed = max(executed, first.executed)
        params = (("symbol", _SYMBOL), ("orderId", order_id))

    cancel_attempted = status not in _TERMINAL
    cancel_acknowledged = False
    if cancel_attempted:
        try:
            payload = client.signed("DELETE", _ORDER, params)
            cancelled = _order_info(payload, client_id, plan=plan, expected_id=order_id)
        except DemoError:
            # A cancel timeout/race is not proof of no cancellation. Query once.
            pass
        else:
            cancel_acknowledged = cancelled.status == "CANCELED"
            executed = max(executed, cancelled.executed)
            order_id = cancelled.order_id
            params = (("symbol", _SYMBOL), ("orderId", order_id))
        final = _order_info(client.signed("GET", _ORDER, params), client_id,
                            plan=plan, expected_id=order_id)
        status = final.status
        executed = max(executed, final.executed)
    if status not in _TERMINAL:
        raise DemoError("Order still open or unknown; manually reconcile on demo site.")
    return Cleanup(status, executed, cancel_attempted, cancel_acknowledged)


def smoke(client, *, lifecycle=False, approve=None):
    """Default validates but cannot reach matching engine. Lifecycle is owner-approved only."""
    _clean_account(client)
    plan = _plan(client)
    validated = client.signed("POST", _TEST, plan.params())
    _require_dict(validated)
    report = {**plan.public_summary(), "test_endpoint_validated": True,
              "create_attempted": False, "create_acknowledged": False,
              "cleanup_confirmed": False, "filled_qty": None,
              "cancel_attempted": False, "cancel_acknowledged": False}
    if not lifecycle or approve is None or not approve(dict(report)):
        return report
    with _order_lock():
        return _run_lifecycle(client, plan, report)


def _run_lifecycle(client, plan, report):
    # Confirm the exact plan remains away from the latest best bid; if not, abort.
    # Never automatically reprice or resubmit. Concurrent account uses are prohibited.
    _clean_account(client)
    bid, mark = _quotes(client)
    if (plan.price > min(bid, mark) * Decimal(".98")
            or plan.price < mark * Decimal(".96")
            or _notional(mark, plan.quantity) > _CAP):
        raise DemoError("Demo conditions moved after preview; run a new validation instead.")
    report["create_attempted"] = True
    created = None
    try:
        created = _order_info(client.signed("POST", _ORDER, plan.params()), plan.client_id, plan=plan)
        report["create_acknowledged"] = True
    except DemoError:
        # Never resend create. It may already exist even on timeout or HTTP errors.
        pass
    finally:
        try:
            outcome = cleanup_order(client, plan.client_id, plan=plan, created=created)
        except DemoError:
            report["manual_reconciliation_required"] = True
            report["terminal_status"] = "UNKNOWN"
            if created is not None and created.executed:
                report["filled_qty"] = _txt(created.executed)
            report["cancel_attempted"] = None
            report["cancel_acknowledged"] = None
        else:
            report["terminal_status"] = outcome.status
            report["filled_qty"] = _txt(outcome.executed)
            report["cleanup_confirmed"] = True
            report["cancel_attempted"] = outcome.cancel_attempted
            report["cancel_acknowledged"] = outcome.cancel_acknowledged
            # Zero-fill is the goal, not a virtual position. Unexpected fills are
            # reported honestly; never issue a second order or close someone else's.
            report["manual_reconciliation_required"] = outcome.executed != 0
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Demo-only virtual order contract check; never connects to live.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--validate-only", action="store_true", help="Use test endpoint (no matching).")
    mode.add_argument("--lifecycle", action="store_true", help="Explicitly confirm one virtual post-only order and cancel.")
    mode.add_argument("--recover", metavar="CLIENT_ID", help="Query and cancel a known dedicated smoke order.")
    options = parser.parse_args(argv)
    try:
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            raise DemoError("Requires an interactive local terminal.")
        if options.recover:
            _id_params(options.recover)
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = getpass.getpass("Binance DEMO ONLY HMAC key (hidden): ")
            secret = getpass.getpass("Binance DEMO ONLY HMAC secret (hidden): ")
        client = DemoClient(key, secret)
        if options.recover:
            # Recovery only cancels if it can first verify the matching dedicated order.
            if input("Type CANCEL DEMO to inspect/cancel that DEMO order: ") != "CANCEL DEMO":
                return 1
            with _order_lock():
                outcome = cleanup_order(client, options.recover)
            report = {"environment": "binance_usdm_demo", "client_id": options.recover,
                      "terminal_status": outcome.status, "filled_qty": _txt(outcome.executed),
                      "cancel_attempted": outcome.cancel_attempted,
                      "cancel_acknowledged": outcome.cancel_acknowledged,
                      "cleanup_confirmed": True, "manual_reconciliation_required": outcome.executed != 0}
        else:
            def confirm(preview):
                print(json.dumps(preview), file=sys.stderr, flush=True)
                return input("Type CREATE DEMO to submit ONE virtual order, then cancel: ") == "CREATE DEMO"
            report = smoke(client, lifecycle=options.lifecycle, approve=confirm)
        print(json.dumps(report, ensure_ascii=False))
        if report.get("manual_reconciliation_required") or (
            options.lifecycle and not (report.get("create_acknowledged") and report.get("cancel_attempted"))
        ) or (options.lifecycle and report.get("terminal_status") != "CANCELED"):
            return 1
        return 0
    except (DemoError, EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        print("Demo check stopped. If lifecycle was approved, verify/cancel its client ID on DEMO site before repeating.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
