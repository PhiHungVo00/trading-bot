import hashlib
import hmac
from http.client import BadStatusLine
import json
import ssl
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPSHandler, Request

from tradebot import demo_order as order
from tradebot.demo_exchange import DemoError

NOW = 1798443507945
RULES = {"symbols": [{
    "symbol": "BTCUSDT", "status": "TRADING", "contractType": "PERPETUAL",
    "quoteAsset": "USDT", "orderTypes": ["LIMIT"], "timeInForce": ["GTX"],
    "filters": [
        {"filterType": "PRICE_FILTER", "tickSize": "0.10", "maxPrice": "809484", "minPrice": "261.10"},
        {"filterType": "LOT_SIZE", "minQty": "0.0001", "stepSize": "0.0001", "maxQty": "1000"},
        {"filterType": "MIN_NOTIONAL", "notional": "50"},
        {"filterType": "PERCENT_PRICE", "multiplierUp": "1.05", "multiplierDown": "0.95"},
    ]
}]}


class FakeDemo:
    def __init__(self):
        self.calls = []
        self.status = None
        self.fill = "0"
        self.fault = {}
        self.created = None
        self.order_id = 98765
        self.price = self.quantity = None
        self.mode = False
        self.positions = []
        self.open_orders = []
        self.bid = "48028.20"
        self.ask = "48035.70"
        self.mark = "48000.00"
        self.clock = NOW
        self.quote_time = NOW
        self.rules = RULES

    def take_fault(self, method, path):
        key = method, path
        return self.fault.pop(key, None)

    def __call__(self, req):
        url = urlsplit(req.full_url)
        assert url.scheme == "https" and url.hostname == "demo-fapi.binance.com" and url.port is None
        payload = req.data.decode("ascii") if req.data is not None else url.query
        params = {k: v[0] for k, v in parse_qs(payload).items()}
        method, path = req.get_method(), url.path
        self.calls.append((method, path, params))
        headers = {k.lower(): v for k, v in req.header_items()}
        if (method, path) in order._SIGNED:
            raw, sig = payload.rsplit("&signature=", 1)
            assert hmac.compare_digest(sig, hmac.new(b"fake-demo-secret", raw.encode(), hashlib.sha256).hexdigest())
            assert headers["x-mbx-apikey"] == "fake-demo-key"
            assert params["timestamp"] == str(self.clock)
            assert params["recvWindow"] == "5000"
        else:
            assert "x-mbx-apikey" not in headers
        if (method, path) == ("POST", order._ORDER):
            # Model an accepted request followed by unknown-response faults.
            self.created = params["newClientOrderId"]
            self.price, self.quantity = params["price"], params["quantity"]
            if self.status is None:
                self.status = "NEW"
        if (method, path) == ("DELETE", order._ORDER):
            assert (params.get("origClientOrderId") == self.created
                    or params.get("orderId") == str(self.order_id))
            if self.status in order._OPEN_STATUS:
                self.status = "CANCELED"
        fault = self.take_fault(method, path)
        if fault:
            raise fault
        if path == order._TIME:
            return {"serverTime": self.clock}
        if path == order._RULES:
            return self.rules
        if path == order._BOOK:
            return {"symbol": "BTCUSDT", "bidPrice": self.bid, "askPrice": self.ask, "time": self.quote_time}
        if path == order._MARK:
            return {"symbol": "BTCUSDT", "markPrice": self.mark, "time": self.quote_time}
        if path == order._MODE:
            return {"dualSidePosition": self.mode}
        if path == order._POSITION:
            return self.positions
        if path == order._OPEN:
            return self.open_orders
        if path == order._TEST:
            return {}
        if path == order._ORDER and self.created:
            assert params.get("origClientOrderId", self.created) == self.created
            return {"symbol": "BTCUSDT", "clientOrderId": self.created, "status": self.status,
                    "side": "BUY", "type": "LIMIT", "timeInForce": "GTX", "positionSide": "BOTH",
                    "orderId": self.order_id, "price": self.price, "origQty": self.quantity,
                    "executedQty": self.fill}
        raise DemoError("unknown order")

    def mutating(self):
        return [(m, p, args) for m, p, args in self.calls if m != "GET"]


class SmokeTests(unittest.TestCase):
    def setUp(self):
        self.demo = FakeDemo()
        self.client = order.DemoClient("fake-demo-key", "fake-demo-secret", transport=self.demo)
        self.patcher = patch.object(order, "_millis", return_value=NOW)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))

    def test_default_only_test_endpoint(self):
        result = order.smoke(self.client)
        self.assertTrue(result["test_endpoint_validated"])
        self.assertFalse(result["create_attempted"])
        self.assertFalse(result["cleanup_confirmed"])
        self.assertEqual([(m, p) for m, p, _ in self.demo.mutating()], [("POST", order._TEST)])

    def test_decline_never_creates(self):
        called = []
        result = order.smoke(self.client, lifecycle=True, approve=lambda p: called.append(p) or False)
        self.assertFalse(result["create_attempted"])
        self.assertEqual(len(called), 1)

    def test_lifecycle_approval_create_query_cancel_verify(self):
        result = order.smoke(self.client, lifecycle=True, approve=lambda plan: True)
        self.assertTrue(result["create_acknowledged"])
        self.assertTrue(result["cleanup_confirmed"])
        self.assertTrue(result["cancel_attempted"])
        self.assertTrue(result["cancel_acknowledged"])
        self.assertEqual(result["terminal_status"], "CANCELED")
        self.assertEqual(result["filled_qty"], "0")
        steps = [(m, p) for m, p, _ in self.demo.calls if p == order._ORDER]
        self.assertEqual(steps, [("POST", order._ORDER), ("GET", order._ORDER),
                                 ("DELETE", order._ORDER), ("GET", order._ORDER)])
        _, _, params = [item for item in self.demo.mutating() if item[1] == order._ORDER and item[0] == "POST"][0]
        self.assertEqual(params["type"], "LIMIT")
        self.assertEqual(params["timeInForce"], "GTX")
        self.assertLessEqual(order.Decimal(params["price"]) * order.Decimal(params["quantity"]), order._CAP)
        self.assertTrue(order._ID.fullmatch(result["client_id"]))
        self.assertNotIn("fake-demo", json.dumps(result))

    def test_create_timeout_never_retries_but_cleans_dedicated_id(self):
        self.demo.fault[("POST", order._ORDER)] = OSError("signed URL contains secret")
        result = order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        self.assertFalse(result["create_acknowledged"])
        self.assertTrue(result["cleanup_confirmed"])
        self.assertEqual(result["terminal_status"], "CANCELED")
        self.assertEqual(sum(m == "POST" and p == order._ORDER for m, p, _ in self.demo.calls), 1)

    def test_cancel_timeout_still_queries_status(self):
        self.demo.fault[("DELETE", order._ORDER)] = OSError("network down after accept")
        result = order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        self.assertTrue(result["cleanup_confirmed"])
        self.assertTrue(result["cancel_attempted"])
        self.assertFalse(result["cancel_acknowledged"])

    def test_query_timeout_attempts_scoped_cancel(self):
        self.demo.fault[("GET", order._ORDER)] = OSError("network down")
        result = order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        self.assertTrue(result["cleanup_confirmed"])

    def test_cleanup_unknown_needs_manual_reconciliation(self):
        # Simulate a GET permanently unavailable after accepted create.
        orig = self.demo.take_fault
        self.demo.take_fault = lambda m, p: OSError("offline") if p == order._ORDER and m == "GET" else orig(m, p)
        result = order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        self.assertFalse(result["cleanup_confirmed"])
        self.assertEqual(result["terminal_status"], "UNKNOWN")
        self.assertTrue(result["manual_reconciliation_required"])

    def test_unexpected_fill_reported_not_closed(self):
        self.demo.status, self.demo.fill = "FILLED", "0.0011"
        result = order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        self.assertEqual(result["filled_qty"], "0.0011")
        self.assertTrue(result["manual_reconciliation_required"])
        self.assertEqual([m for m, p, _ in self.demo.calls if p == order._ORDER], ["POST", "GET"])

    def test_partial_fill_cancel_remainder_and_report_position(self):
        self.demo.status, self.demo.fill = "PARTIALLY_FILLED", "0.0001"
        result = order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        self.assertTrue(result["manual_reconciliation_required"])
        self.assertTrue(result["cleanup_confirmed"])
        self.assertEqual(result["filled_qty"], "0.0001")

    def test_test_order_error_cannot_fall_back_to_create(self):
        self.demo.fault[("POST", order._TEST)] = BadStatusLine("potential secret")
        with self.assertRaises(DemoError) as err:
            order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        self.assertNotIn("secret", str(err.exception))
        self.assertFalse(any(m == "POST" and p == order._ORDER for m, p, _ in self.demo.calls))

    def test_hedge_existing_position_or_orders_rejected(self):
        for key, value in (("mode", True), ("positions", [{"symbol": "BTCUSDT", "positionAmt": "0.01"}]),
                           ("open_orders", [{"clientOrderId": "user-existing"}])):
            with self.subTest(key=key):
                fake = FakeDemo()
                setattr(fake, key, value)
                c = order.DemoClient("fake-demo-key", "fake-demo-secret", transport=fake)
                with self.assertRaises(DemoError):
                    order.smoke(c, lifecycle=True, approve=lambda _: True)
                self.assertFalse(fake.mutating())

    def test_stale_quote_fails_before_test(self):
        self.demo.quote_time -= 20_000
        with self.assertRaises(DemoError):
            order.smoke(self.client)
        self.assertFalse(self.demo.mutating())

    def test_market_changed_after_approval_aborts(self):
        def approve(_):
            self.demo.bid = "46300.00"
            self.demo.ask = "46301.00"
            self.demo.mark = "46300.00"
            return True
        with self.assertRaises(DemoError):
            order.smoke(self.client, lifecycle=True, approve=approve)
        self.assertEqual([(m, p) for m, p, _ in self.demo.mutating()], [("POST", order._TEST)])

    def test_high_notional_filter_rejected(self):
        self.demo.rules = json.loads(json.dumps(RULES))
        self.demo.rules["symbols"][0]["filters"][2]["notional"] = "300"
        with self.assertRaises(DemoError):
            order.smoke(self.client)
        self.assertFalse(self.demo.mutating())

    def test_bad_recovery_id_and_disallowed_paths(self):
        for m, p in (("POST", order._TIME), ("DELETE", "/fapi/v1/allOpenOrders"),
                     ("GET", "https://example.com"), ("POST", "/fapi/v1/leverage")):
            with self.subTest(m=m, p=p), self.assertRaises(DemoError):
                self.client.signed(m, p)
        with self.assertRaises(DemoError):
            order.cleanup_order(self.client, "user-order")
        self.assertFalse(self.demo.calls)

    def test_transport_rejects_market_other_symbol_excess_notional_and_extra_fields(self):
        plan = order.Plan(order.Decimal("46500"), order.Decimal("0.0011"),
                          "tb_demo_0123456789abcdef0123").params()
        for mutation in ({"type": "MARKET"}, {"symbol": "ETHUSDT"}, {"quantity": "1"},
                         {"timeInForce": "GTC"}, {"newClientOrderId": "unrelated"}, {"reduceOnly": "true"}):
            with self.subTest(mutation=mutation), self.assertRaises(DemoError):
                self.client.signed("POST", order._ORDER, tuple((dict(plan) | mutation).items()))
        self.assertFalse(self.demo.calls)

    def test_other_order_added_after_approval_aborts(self):
        def approve(_):
            self.demo.open_orders = [{"clientOrderId": "unrelated"}]
            return True
        with self.assertRaises(DemoError):
            order.smoke(self.client, lifecycle=True, approve=approve)
        self.assertEqual([(m, p) for m, p, _ in self.demo.mutating()], [("POST", order._TEST)])

    def test_second_lifecycle_cannot_submit_during_first_lifecycle(self):
        second_demo = FakeDemo()
        second_client = order.DemoClient("fake-demo-key", "fake-demo-secret", transport=second_demo)
        blocked = []

        def overlap(request):
            if urlsplit(request.full_url).path == order._ORDER and request.get_method() == "POST":
                try:
                    order.smoke(second_client, lifecycle=True, approve=lambda _: True)
                except DemoError:
                    blocked.append(True)
            return self.demo(request)

        self.client._transport = overlap
        first = order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        self.assertTrue(first["cleanup_confirmed"])
        self.assertEqual(blocked, [True])
        self.assertEqual([(m, p) for m, p, _ in second_demo.mutating()], [("POST", order._TEST)])
        sequential = order.smoke(second_client, lifecycle=True, approve=lambda _: True)
        self.assertTrue(sequential["cleanup_confirmed"])

    def test_notional_cap_is_exact_at_decimal_precision_boundary(self):
        plan = order.Plan(order.Decimal("1"), order.Decimal("1"),
                          "tb_demo_0123456789abcdef0123").params()
        params = dict(plan) | {"price": "0.00000000001", "quantity": "12500000000000.00000000000000000001"}
        with self.assertRaises(DemoError):
            self.client.signed("POST", order._ORDER, params.items())
        self.assertFalse(self.demo.calls)

    def test_transport_uses_verified_tls_without_inherited_key_logging(self):
        response = MagicMock()
        response.__enter__.return_value.status = 200
        response.__enter__.return_value.read.return_value = b"{}"
        with patch.dict("os.environ", {"SSLKEYLOGFILE": "unused-tls-test.log"}):
            with patch.object(order, "build_opener") as build:
                build.return_value.open.return_value = response
                self.assertEqual(order._transport(Request(order._HOST + order._TIME)), {})
        handlers = [h for h in build.call_args.args if isinstance(h, HTTPSHandler)]
        self.assertEqual(len(handlers), 1)
        context = handlers[0]._context
        self.assertIsNone(context.keylog_filename)
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_cleanup_cannot_cancel_replacement_that_reuses_client_id(self):
        replacement = {"status": "NEW"}

        def reuse_client_id(request):
            url = urlsplit(request.full_url)
            if url.path == order._ORDER and request.get_method() == "DELETE":
                # The verified order expired after GET, releasing its client ID.
                self.demo.status = "EXPIRED"
                if "origClientOrderId" in parse_qs(url.query):
                    replacement["status"] = "CANCELED"
            return self.demo(request)

        self.client._transport = reuse_client_id
        result = order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        delete = next(args for method, _, args in self.demo.mutating() if method == "DELETE")
        self.assertEqual(delete.get("orderId"), str(self.demo.order_id))
        self.assertEqual(replacement["status"], "NEW")
        self.assertEqual(result["terminal_status"], "EXPIRED")

    def test_same_run_mismatching_order_is_not_blindly_cancelled(self):
        def mismatched_read(request):
            result = self.demo(request)
            if urlsplit(request.full_url).path == order._ORDER and request.get_method() == "GET":
                result["price"] = "42000"
            return result

        self.client._transport = mismatched_read
        result = order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        self.assertFalse(result["cleanup_confirmed"])
        self.assertTrue(result["manual_reconciliation_required"])
        self.assertFalse(any(method == "DELETE" for method, _, _ in self.demo.mutating()))

    def test_cancel_fill_cannot_disappear_on_final_query(self):
        def inconsistent_fills(request):
            result = self.demo(request)
            if request.get_method() == "DELETE":
                result["executedQty"] = "0.0001"
            return result

        self.client._transport = inconsistent_fills
        result = order.smoke(self.client, lifecycle=True, approve=lambda _: True)
        self.assertEqual(result["filled_qty"], "0.0001")
        self.assertTrue(result["manual_reconciliation_required"])

    def test_recovery_never_blind_cancels_unverified_order(self):
        with self.assertRaises(DemoError):
            order.cleanup_order(self.client, "tb_demo_0123456789abcdef0123")
        self.assertFalse(self.demo.mutating())


if __name__ == "__main__":
    unittest.main()
