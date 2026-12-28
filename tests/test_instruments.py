import copy
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal, localcontext
import io
import json
from http.client import BadStatusLine
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from tradebot import instruments as inst

OBSERVED = 1798443507945
BTC = {
    "symbol": "BTCUSDT", "pair": "BTCUSDT", "status": "TRADING",
    "contractType": "PERPETUAL", "baseAsset": "BTC", "quoteAsset": "USDT",
    "marginAsset": "USDT", "onboardDate": 1567965300000, "deliveryDate": 4133404800000,
    # Precision fields are not actual trading rules; intentionally different.
    "pricePrecision": 9, "quantityPrecision": 8,
    "filters": [
        {"filterType": "PRICE_FILTER", "minPrice": "556.80", "maxPrice": "4529764", "tickSize": "0.10"},
        {"filterType": "LOT_SIZE", "minQty": "0.001", "maxQty": "1000", "stepSize": "0.001"},
        {"filterType": "MARKET_LOT_SIZE", "minQty": "0.002", "maxQty": "120", "stepSize": "0.002"},
        {"filterType": "MAX_NUM_ORDERS", "limit": 200},
        {"filterType": "MIN_NOTIONAL", "notional": "50"},
        {"filterType": "PERCENT_PRICE", "multiplierUp": "1.03", "multiplierDown": "0.97"},
    ],
}
ETH = {**BTC, "symbol": "ETHUSDT", "pair": "ETHUSDT", "baseAsset": "ETH",
       "onboardDate": 1574840700000}


def fixture():
    return {"serverTime": 1, "symbols": copy.deepcopy([BTC, ETH])}


def parse(data=None, symbol="BTCUSDT", observed=OBSERVED):
    return inst.parse_exchange_info(fixture() if data is None else data, symbol, observed_at_ms=observed)


class InstrumentTests(unittest.TestCase):
    def test_exact_identity_rules_and_provenance(self):
        item = parse()
        self.assertEqual(item.identity.symbol, "BTCUSDT")
        self.assertEqual(item.identity.venue, "binance-usdm")
        self.assertEqual(item.identity.contract_type, "PERPETUAL")
        self.assertEqual((item.identity.base_asset, item.identity.quote_asset, item.identity.margin_asset),
                         ("BTC", "USDT", "USDT"))
        self.assertEqual(item.rules.tick_size, Decimal(".10"))
        self.assertEqual(item.rules.step_size, Decimal(".001"))
        self.assertEqual(item.rules.min_qty, Decimal(".001"))
        self.assertEqual(item.rules.market_step_size, Decimal(".002"))
        self.assertEqual(item.rules.min_notional, Decimal("50"))
        self.assertEqual(item.observed_at_ms, OBSERVED)
        self.assertEqual(item.provenance, "supplied_payload")
        self.assertEqual(item.to_dict()["schema_source"], inst.EXCHANGE_INFO_URL)
        self.assertEqual(item.to_dict()["rules"]["min_notional"], "50")
        self.assertEqual(len(item.rules_version), 64)
        with self.assertRaises(FrozenInstanceError):
            item.identity.symbol = "ETHUSDT"
        with self.assertRaises(FrozenInstanceError):
            item.rules.min_qty = Decimal("10")

    def test_metadata_copy_and_digest_independent_from_original_mutation(self):
        original = fixture()
        snap = parse(original)
        first = snap.rules_version
        original["symbols"][0]["filters"][0]["tickSize"] = "0.2"
        self.assertEqual(snap.rules_version, first)
        data = snap.to_dict()
        data["rules"]["tick_size"] = "10"
        self.assertEqual(snap.rules.tick_size, Decimal(".1"))

    def test_digest_stable_for_observation_time_order_and_decimal_spelling(self):
        original = fixture()
        snap = parse(original)
        original["symbols"].reverse()
        row = original["symbols"][1]
        row["filters"][0]["tickSize"] = "00.100"
        row["filters"].reverse()
        alternative = parse(original, observed=OBSERVED + 60_000)
        self.assertEqual(snap.rules_version, alternative.rules_version)
        self.assertNotEqual(snap.observed_at_ms, alternative.observed_at_ms)
        snap.require_same_rules(alternative)

    def test_relisting_and_rules_change_guard(self):
        snap = parse()
        other = fixture()
        other["symbols"][0]["onboardDate"] += 1
        relisted = parse(other)
        with self.assertRaisesRegex(inst.InstrumentError, "identity changed"):
            snap.require_same_instrument(relisted)
        with self.assertRaises(inst.InstrumentError):
            snap.require_same_instrument(parse(symbol="ETHUSDT"))
        different = fixture()
        different["symbols"][0]["filters"][1]["stepSize"] = "0.002"
        changed = parse(different)
        snap.require_same_instrument(changed)
        with self.assertRaisesRegex(inst.InstrumentError, "rules changed"):
            snap.require_same_rules(changed)
        self.assertNotEqual(snap.rules_version, changed.rules_version)
        # Delivery date is part of the current contract/rule version.
        delayed = replace(snap, delivery_date_ms=snap.delivery_date_ms + 1)
        with self.assertRaises(inst.InstrumentError):
            snap.require_same_rules(delayed)

    def test_exact_venue_symbol_contract_and_assets(self):
        for key, value in (("contractType", "CURRENT_QUARTER"), ("contractType", "TRADIFI_PERPETUAL"),
                           ("pair", "ETHUSDT"), ("baseAsset", "ETH"), ("baseAsset", "btc"),
                           ("quoteAsset", "USDC"), ("marginAsset", "BTC"), ("status", "PENDING_TRADING")):
            broken = fixture()
            broken["symbols"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(inst.InstrumentError):
                parse(broken)
        snap = parse()
        snap.identity.require_matches("binance-usdm", "BTCUSDT")
        for venue, symbol in (("custom", "BTCUSDT"), ("binance-usdm-demo", "BTCUSDT"),
                              ("binance-usdm", "ETHUSDT"), ("binance-usdm", "btcusdt")):
            with self.subTest(venue=venue, symbol=symbol), self.assertRaises(inst.InstrumentError):
                snap.identity.require_matches(venue, symbol)

    def test_missing_duplicate_symbol_and_invalid_input_symbol(self):
        duplicate = fixture()
        duplicate["symbols"].append(copy.deepcopy(duplicate["symbols"][0]))
        with self.assertRaises(inst.InstrumentError):
            parse(duplicate)
        for symbol in ("DOGEUSDT", "btcusdt", "BTC/USD", "BTCUSDC", "BTCUSD_PERP", "BTCUSDT\n", "BTCUSDT?x=1", None):
            with self.subTest(symbol=symbol), self.assertRaises(inst.InstrumentError):
                parse(symbol=symbol)

    def test_malformed_or_missing_filters_do_not_use_precision_fields(self):
        for name in ("PRICE_FILTER", "LOT_SIZE", "MARKET_LOT_SIZE", "MIN_NOTIONAL"):
            broken = fixture()
            broken["symbols"][0]["filters"] = [f for f in broken["symbols"][0]["filters"] if f["filterType"] != name]
            with self.subTest(name=name), self.assertRaises(inst.InstrumentError):
                parse(broken)
        duplicate = fixture()
        duplicate["symbols"][0]["filters"].append(copy.deepcopy(duplicate["symbols"][0]["filters"][0]))
        with self.assertRaises(inst.InstrumentError):
            parse(duplicate)

    def test_decimal_rejects_float_bool_exponential_invalid_disabled_increments(self):
        for value in (0, False, 0.1, None, "0", "-0.1", "NaN", "Infinity", " 1", "1e-3", "1.0\n",
                      "1" * 21, "0." + "1" * 21):
            broken = fixture()
            broken["symbols"][0]["filters"][0]["tickSize"] = value
            with self.subTest(value=value), self.assertRaises(inst.InstrumentError):
                parse(broken)

    def test_lifecycle_and_bound_checks(self):
        for key, value in (("onboardDate", OBSERVED + 1), ("onboardDate", True),
                           ("deliveryDate", OBSERVED), ("deliveryDate", "4133404800000")):
            broken = fixture()
            broken["symbols"][0][key] = value
            with self.subTest(key=key), self.assertRaises(inst.InstrumentError):
                parse(broken)
        for observed in (None, True, -1, 0, 10**20):
            with self.subTest(observed=observed), self.assertRaises(inst.InstrumentError):
                parse(observed=observed)
        broken = fixture()
        broken["symbols"][0]["filters"][1]["maxQty"] = "0.0001"
        with self.assertRaises(inst.InstrumentError):
            parse(broken)

    def test_price_and_lot_grids_and_minimum_notional(self):
        snap = parse()
        snap.rules.check_limit("50000.00", "0.001")  # equality at min-notional
        snap.rules.check_limit(Decimal("50000.1"), Decimal("0.002"))
        for price, qty in (("50000.01", "0.001"), ("50000", "0.0001"), ("49999.9", "0.001"),
                           ("50000", "0.0011"), ("50000", "1001"), ("4529764.1", "0.001")):
            with self.subTest(price=price, qty=qty), self.assertRaises(inst.InstrumentError):
                snap.rules.check_limit(price, qty)
        # Market lots differ; high-precision mark need not be on LIMIT ticks.
        snap.rules.check_market("0.002", "50000.012345")
        for qty, mark in (("0.001", "50000"), ("120.002", "50000"), ("0.002", "24999.99")):
            with self.subTest(qty=qty, mark=mark), self.assertRaises(inst.InstrumentError):
                snap.rules.check_market(qty, mark)

    def test_nonzero_grid_origin_and_decimal_context_independence(self):
        sample = fixture()
        price = sample["symbols"][0]["filters"][0]
        lot = sample["symbols"][0]["filters"][1]
        price["minPrice"], price["tickSize"] = "0.03", "0.05"
        lot["minQty"], lot["stepSize"] = "0.03", "0.05"
        sample["symbols"][0]["filters"][4]["notional"] = "0.0009"
        snap = parse(sample)
        with localcontext() as ctx:
            ctx.prec = 2
            snap.rules.check_limit("0.08", "0.08")
            with self.assertRaises(inst.InstrumentError):
                snap.rules.check_limit("0.10", "0.08")
            with self.assertRaises(inst.InstrumentError):
                snap.rules.check_limit("0.08", "0.10")

    def test_huge_decimal_values_rejected_without_rendering_exponent(self):
        rules = parse().rules
        for value in (Decimal("1E+100000000"), Decimal("1E-100000000"), Decimal("NaN"), float("inf"), 50000.0):
            with self.subTest(kind=type(value).__name__), self.assertRaises(inst.InstrumentError):
                rules.check_limit(value, "0.001")


class Response(io.BytesIO):
    status = 200


class FakeOpener:
    def __init__(self, reply):
        self.reply = reply
        self.requests = []

    def open(self, req, timeout):
        self.requests.append((req, timeout))
        if isinstance(self.reply, Exception):
            raise self.reply
        return Response(self.reply)


class NetworkBoundaryTests(unittest.TestCase):
    def test_one_get_fixed_endpoint_no_auth_and_distinct_public_provenance(self):
        fake = FakeOpener(json.dumps(fixture()).encode())
        with patch.object(inst, "build_opener", return_value=fake), patch.object(inst.time, "time_ns", return_value=OBSERVED * 1_000_000):
            snap = inst.fetch_instrument("BTCUSDT", timeout=7)
        self.assertEqual(snap.provenance, "public_get")
        self.assertEqual(snap.observed_at_ms, OBSERVED)
        supplied = parse()
        self.assertEqual(snap.rules_version, supplied.rules_version)
        self.assertEqual(len(fake.requests), 1)
        req, timeout = fake.requests[0]
        self.assertEqual(req.full_url, inst.EXCHANGE_INFO_URL)
        self.assertEqual(req.get_method(), "GET")
        self.assertIsNone(req.data)
        self.assertNotIn("X-MBX-APIKEY", {k.upper() for k, _ in req.header_items()})
        self.assertEqual(timeout, 7)

    def test_bad_symbol_and_timeout_never_reach_network(self):
        with patch.object(inst, "build_opener") as build:
            for symbol, timeout in (("btcusdt", 10), ("BTCUSDT", True), ("BTCUSDT", float("nan")),
                                    ("BTCUSDT", 10**10000), ("BTCUSDT", 0), ("BTCUSDT", 61)):
                with self.assertRaises(inst.InstrumentError):
                    inst.fetch_instrument(symbol, timeout=timeout)
        build.assert_not_called()

    def test_error_no_retry_and_sanitized_exception(self):
        for error in (HTTPError(inst.EXCHANGE_INFO_URL, 403, "sensitive", {}, io.BytesIO(b"secret")),
                      BadStatusLine("malformed HTTP with arbitrary secret")):
            fake = FakeOpener(error)
            with self.subTest(kind=type(error).__name__), patch.object(inst, "build_opener", return_value=fake):
                with self.assertRaises(inst.InstrumentError) as cm:
                    inst.fetch_instrument()
                self.assertNotIn("secret", str(cm.exception))
                self.assertNotIn("sensitive", str(cm.exception))
                self.assertEqual(len(fake.requests), 1)

    def test_reject_oversized_duplicate_keys_non_finite_and_invalid_json(self):
        for raw in (b"{" * (inst._MAX_BODY + 1), b'{"symbols":[],"symbols":[]}',
                    b'{"serverTime":NaN,"symbols":[]}', b'\xff\x00'):
            fake = FakeOpener(raw)
            with self.subTest(size=len(raw)), patch.object(inst, "build_opener", return_value=fake):
                with self.assertRaises(inst.InstrumentError):
                    inst.fetch_instrument()

    def test_redirect_is_denied(self):
        with self.assertRaises(inst.InstrumentError):
            inst._NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.org/")


if __name__ == "__main__":
    unittest.main()
