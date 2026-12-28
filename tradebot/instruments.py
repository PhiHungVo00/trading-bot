"""Immutable public Binance USD-M USDT perpetual metadata for paper checks only.

ExchangeInfo describes *current* rules, not the rules at a historical candle.
No credentials, exchange account, private endpoint, or order submission.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from decimal import Context, Decimal, localcontext
import hashlib
from http.client import HTTPException
import json
import math
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .data import MarketDataError

VENUE = "binance-usdm"
CONTRACT_TYPE = "PERPETUAL"
EXCHANGE_INFO_URL = "https://fapi.binance.com/fapi/v1/exchangeInfo"
_SCHEMA = "tradebot.usdm-instrument.v1"
_MAX_BODY = 4 * 1024 * 1024
_SYMBOL = re.compile(r"[A-Z0-9]{1,24}USDT", re.ASCII)
_ASSET = re.compile(r"[A-Z0-9]{1,24}", re.ASCII)
_NUM = re.compile(r"[0-9]{1,20}(?:\.[0-9]{1,20})?", re.ASCII)
_RULES_CONTEXT = Context(prec=96)


class InstrumentError(MarketDataError):
    """Missing, ambiguous, invalid or changed instrument metadata."""


def _symbol(symbol: str) -> str:
    if type(symbol) is not str or _SYMBOL.fullmatch(symbol) is None:
        raise InstrumentError("expected an exact uppercase USDT perpetual symbol")
    return symbol


def _stamp(ms: int) -> int:
    if type(ms) is not int or not 0 < ms < 10**14:
        raise InstrumentError("invalid instrument timestamp")
    return ms


def _decimal(value: str | Decimal, *, allow_zero: bool = False) -> Decimal:
    """No floats or context-dependent rounding: bounded finite base-10 values."""
    if type(value) is Decimal:
        if not value.is_finite() or value.is_signed():
            raise InstrumentError("invalid instrument decimal")
        digits = value.as_tuple()
        # Check bounds before rendering Decimal("1e1000000000") as plain text.
        if abs(digits.exponent) > 20 or len(digits.digits) > 40:
            raise InstrumentError("instrument decimal outside supported precision")
        value = format(value, "f")
    if type(value) is not str or _NUM.fullmatch(value) is None:
        raise InstrumentError("expected a finite nonnegative decimal string or Decimal")
    number = Decimal(value)
    if number < 0 or (number == 0 and not allow_zero):
        raise InstrumentError("instrument increment, bound or notional must be positive")
    # Canonicalize harmless trailing fractional zeros, without Decimal.normalize()
    # which rounds using the active thread's decimal context.
    text = format(number, "f")
    return Decimal(text.rstrip("0").rstrip(".") if "." in text else text)


def _wire_decimal(value, *, allow_zero=False) -> Decimal:
    if type(value) is not str:
        raise InstrumentError("exchange filters must use decimal strings")
    return _decimal(value, allow_zero=allow_zero)


def _dec_text(value: Decimal) -> str:
    return format(value, "f")


def _sha(payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(body.encode("ascii")).hexdigest()


@dataclass(frozen=True, slots=True)
class InstrumentIdentity:
    venue: str
    contract_type: str
    symbol: str
    base_asset: str
    quote_asset: str
    margin_asset: str
    onboard_date_ms: int

    def __post_init__(self):
        _symbol(self.symbol)
        if (self.venue != VENUE or self.contract_type != CONTRACT_TYPE
                or self.quote_asset != "USDT" or self.margin_asset != "USDT"):
            raise InstrumentError("expected Binance USD-M linear USDT perpetual identity")
        if (type(self.base_asset) is not str or _ASSET.fullmatch(self.base_asset) is None
                or self.base_asset == self.quote_asset or self.symbol != self.base_asset + self.quote_asset):
            raise InstrumentError("base/quote assets do not match the exact symbol")
        _stamp(self.onboard_date_ms)

    def to_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @property
    def identity_version(self) -> str:
        return _sha({"schema": _SCHEMA, "identity": self.to_dict()})

    def require_matches(self, venue: str, symbol: str) -> None:
        """Reject cross-venue/symbol mixing with a market data feed."""
        if venue != self.venue or symbol != self.symbol:
            raise InstrumentError("instrument venue or symbol mismatch")


@dataclass(frozen=True, slots=True)
class InstrumentRules:
    """Conservative static subset of exchange rules; not an execution validator."""

    tick_size: Decimal
    min_price: Decimal
    max_price: Decimal
    step_size: Decimal
    min_qty: Decimal
    max_qty: Decimal
    market_step_size: Decimal
    market_min_qty: Decimal
    market_max_qty: Decimal
    min_notional: Decimal

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is not Decimal:
                raise InstrumentError("rule values must be exact Decimal values")
            # Zero PRICE_FILTER minimum is documented as disabled; a grid
            # increment, maximum, lot bounds or minimum notional of zero is
            # rejected rather than silently guessing unsupported semantics.
            object.__setattr__(self, field.name, _decimal(value, allow_zero=field.name == "min_price"))
        with localcontext(_RULES_CONTEXT):
            if (self.min_price >= self.max_price or self.tick_size > self.max_price - self.min_price
                    or self.min_qty > self.max_qty or self.market_min_qty > self.market_max_qty):
                raise InstrumentError("inconsistent instrument filter bounds")

    def to_dict(self) -> dict:
        return {f.name: _dec_text(getattr(self, f.name)) for f in fields(self)}

    def check_price(self, price: str | Decimal) -> None:
        """Check a quoted or submitted price against the reported tick grid."""
        price = _decimal(price)
        with localcontext(_RULES_CONTEXT):
            if not self.min_price <= price <= self.max_price or (price - self.min_price) % self.tick_size:
                raise InstrumentError("paper limit price is outside the reported price grid")

    def check_limit(self, price: str | Decimal, quantity: str | Decimal) -> None:
        """Reject a hypothetical paper LIMIT whose static price/lot rules fail."""
        price, quantity = _decimal(price), _decimal(quantity)
        self.check_price(price)
        with localcontext(_RULES_CONTEXT):
            self._check_qty(quantity, self.min_qty, self.max_qty, self.step_size)
            if price * quantity < self.min_notional:
                raise InstrumentError("paper limit notional is below reported minimum")

    def check_market(self, quantity: str | Decimal, mark_price: str | Decimal) -> None:
        """Check the hypothetical MARKET lot and minimum notional using a mark.

        A mark is not a submitted price and need not align to PRICE_FILTER.
        """
        quantity, mark_price = _decimal(quantity), _decimal(mark_price)
        with localcontext(_RULES_CONTEXT):
            self._check_qty(quantity, self.market_min_qty, self.market_max_qty, self.market_step_size)
            if quantity * mark_price < self.min_notional:
                raise InstrumentError("paper market notional is below reported minimum")

    def round_market_quantity_down(self, quantity: str | Decimal) -> Decimal:
        """Floor an in-range request to the MARKET_LOT_SIZE grid anchored at minQty."""
        quantity = _decimal(quantity)
        if not self.market_min_qty <= quantity <= self.market_max_qty:
            raise InstrumentError("paper quantity is outside the reported lot bounds")
        with localcontext(_RULES_CONTEXT):
            return quantity - (quantity - self.market_min_qty) % self.market_step_size

    @staticmethod
    def _check_qty(quantity: Decimal, minimum: Decimal, maximum: Decimal, increment: Decimal) -> None:
        if not minimum <= quantity <= maximum or (quantity - minimum) % increment:
            raise InstrumentError("paper quantity is outside the reported lot grid")


@dataclass(frozen=True, slots=True)
class InstrumentSnapshot:
    identity: InstrumentIdentity
    rules: InstrumentRules
    delivery_date_ms: int
    observed_at_ms: int
    provenance: str

    def __post_init__(self):
        if type(self.identity) is not InstrumentIdentity or type(self.rules) is not InstrumentRules:
            raise InstrumentError("expected immutable instrument identity and rules")
        _stamp(self.delivery_date_ms)
        _stamp(self.observed_at_ms)
        if not self.identity.onboard_date_ms <= self.observed_at_ms < self.delivery_date_ms:
            raise InstrumentError("instrument not within its stated lifecycle at observation")
        if self.provenance not in ("public_get", "supplied_payload"):
            raise InstrumentError("unknown instrument provenance")

    @property
    def rules_version(self) -> str:
        return _sha({"schema": _SCHEMA, "identity": self.identity.to_dict(),
                     "delivery_date_ms": self.delivery_date_ms, "status": "TRADING",
                     "rules": self.rules.to_dict()})

    def require_same_instrument(self, other: InstrumentSnapshot) -> None:
        if type(other) is not InstrumentSnapshot or self.identity != other.identity:
            raise InstrumentError("instrument identity changed; do not reuse paper state")

    def require_same_rules(self, other: InstrumentSnapshot) -> None:
        self.require_same_instrument(other)
        if self.rules_version != other.rules_version:
            raise InstrumentError("instrument rules changed; stop and reconcile the paper model")

    def to_dict(self) -> dict:
        """Portable observation. Digest detects changes, not forged provenance."""
        return {"schema": _SCHEMA, "identity": self.identity.to_dict(),
                "identity_version": self.identity.identity_version, "rules": self.rules.to_dict(),
                "rules_version": self.rules_version, "status": "TRADING",
                "delivery_date_ms": self.delivery_date_ms,
                "observed_at_ms": self.observed_at_ms, "provenance": self.provenance,
                "schema_source": EXCHANGE_INFO_URL}


def _object(value):
    if type(value) is not dict:
        raise InstrumentError("expected an exchangeInfo JSON object")
    return value


def _rows(value):
    if type(value) is not list or any(type(item) is not dict for item in value):
        raise InstrumentError("expected exchangeInfo object rows")
    return value


def _parse(payload, symbol: str, observed_at_ms: int, provenance: str) -> InstrumentSnapshot:
    symbol = _symbol(symbol)
    _stamp(observed_at_ms)
    body = _object(payload)
    if "code" in body:
        raise InstrumentError("exchangeInfo returned an API error object")
    rows = [row for row in _rows(body.get("symbols")) if row.get("symbol") == symbol]
    if len(rows) != 1:
        raise InstrumentError("requested instrument missing or ambiguous in exchangeInfo")
    row = rows[0]
    if row.get("pair") != symbol or row.get("status") != "TRADING":
        raise InstrumentError("instrument pair or status does not match a trading perpetual")
    identity = InstrumentIdentity(
        VENUE, row.get("contractType"), symbol, row.get("baseAsset"),
        row.get("quoteAsset"), row.get("marginAsset"), row.get("onboardDate"),
    )
    filters = {}
    for item in _rows(row.get("filters")):
        name = item.get("filterType")
        if type(name) is not str or not name or name in filters:
            raise InstrumentError("missing or duplicate instrument filter")
        filters[name] = item
    required = {"PRICE_FILTER", "LOT_SIZE", "MARKET_LOT_SIZE", "MIN_NOTIONAL"}
    if not required <= filters.keys():
        raise InstrumentError("required static instrument filter is missing")
    price, lot, market, notional = (filters[key] for key in
                                   ("PRICE_FILTER", "LOT_SIZE", "MARKET_LOT_SIZE", "MIN_NOTIONAL"))

    def read_filter(filter_row, key, *, allow_zero=False):
        return _wire_decimal(filter_row.get(key), allow_zero=allow_zero)

    rules = InstrumentRules(
        tick_size=read_filter(price, "tickSize"),
        min_price=read_filter(price, "minPrice", allow_zero=True),
        max_price=read_filter(price, "maxPrice"),
        step_size=read_filter(lot, "stepSize"),
        min_qty=read_filter(lot, "minQty"),
        max_qty=read_filter(lot, "maxQty"),
        market_step_size=read_filter(market, "stepSize"),
        market_min_qty=read_filter(market, "minQty"),
        market_max_qty=read_filter(market, "maxQty"),
        min_notional=read_filter(notional, "notional"),
    )
    return InstrumentSnapshot(identity, rules, row.get("deliveryDate"), observed_at_ms, provenance)


def parse_exchange_info(payload, symbol: str, *, observed_at_ms: int) -> InstrumentSnapshot:
    """Parse supplied fixture/response; provenance does not claim a network retrieval."""
    return _parse(payload, symbol, observed_at_ms, "supplied_payload")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise InstrumentError("instrument metadata redirected; no data accepted")


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InstrumentError("duplicate JSON keys in exchangeInfo")
        result[key] = value
    return result


def _invalid_constant(_value):
    raise InstrumentError("invalid JSON constant in exchangeInfo")


def _fetch_payload(timeout: float):
    opener = build_opener(_NoRedirect())
    req = Request(EXCHANGE_INFO_URL, method="GET",
                  headers={"Accept": "application/json", "Cache-Control": "no-cache",
                           "User-Agent": "tradebot-paper/1"})
    try:
        with opener.open(req, timeout=timeout) as response:
            if response.status != 200:
                raise InstrumentError("unexpected instrument HTTP status")
            raw = response.read(_MAX_BODY + 1)
        if len(raw) > _MAX_BODY:
            raise InstrumentError("instrument metadata response too large")
        return json.loads(raw, object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant)
    except HTTPError as exc:
        code = exc.code
        exc.close()
        raise InstrumentError(f"instrument metadata HTTP {code}; no fallback or retry") from None
    except InstrumentError:
        raise
    except (URLError, OSError, HTTPException, ValueError, RecursionError):
        raise InstrumentError("public instrument metadata unavailable or invalid") from None


def fetch_instrument(symbol: str = "BTCUSDT", *, timeout: float = 10.0) -> InstrumentSnapshot:
    """One public HTTPS GET, no credentials, retry, or different-venue fallback."""
    symbol = _symbol(symbol)
    if type(timeout) not in (int, float) or not 0 < timeout <= 60 or not math.isfinite(timeout):
        raise InstrumentError("timeout must be a positive finite number up to 60 seconds")
    payload = _fetch_payload(timeout)
    # exchangeInfo.serverTime is documented as a field to ignore, not a trusted
    # observation clock. Record local UTC receipt instead.
    return _parse(payload, symbol, time.time_ns() // 1_000_000, "public_get")
