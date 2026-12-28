import hashlib
import hmac
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from tradebot import demo_exchange as demo

NOW = 1770000000123
TIME = {"serverTime": NOW}
MARK = {"symbol": "BTCUSDT", "time": NOW, "markPrice": "9000.25"}


class Response(io.BytesIO):
    status = 200


class FakeHttp:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return Response(reply if isinstance(reply, bytes) else json.dumps(reply).encode())


class DemoContract(unittest.TestCase):
    def setUp(self):
        self.clock = patch.object(demo.time, "time", return_value=NOW / 1000)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def fake(self, *replies):
        fake = FakeHttp(*replies)
        ctx = patch.object(demo, "build_opener", return_value=fake)
        ctx.start()
        self.addCleanup(ctx.stop)
        return fake

    def test_public_demo_no_auth_or_orders(self):
        fake = self.fake(TIME, MARK)
        result = demo.probe_demo()
        self.assertEqual(result["mark_price"], "9000.25")
        self.assertTrue(result["quote_within_2m_of_local_clock"])
        self.assertFalse(result["account_checked"])
        self.assertEqual([r.full_url for r in fake.requests], [
            "https://demo-fapi.binance.com/fapi/v1/time",
            "https://demo-fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT"])
        for req in fake.requests:
            self.assertEqual(req.get_method(), "GET")
            self.assertNotIn("x-mbx-apikey", {k.lower() for k, _ in req.header_items()})

    def test_stale_quotes_never_reported_as_current(self):
        self.fake(TIME, {**MARK, "time": NOW - 130000})
        self.assertFalse(demo.probe_demo()["quote_within_2m_of_local_clock"])

    def test_signed_read_contract_no_mutations_or_account_ids(self):
        fake = self.fake(TIME, [{"asset": "USDT", "balance": "27.50", "accountAlias": "SECRETID"}])
        result = demo.check_demo_balance("demo-only-key", "fake-test-secret")
        self.assertEqual(result["wallet_balance"], "27.50")
        self.assertTrue(result["account_checked"])
        self.assertEqual(result["orders_submitted"], 0)
        self.assertNotIn("SECRETID", repr(result))
        req = fake.requests[1]
        payload = f"timestamp={NOW}&recvWindow=5000"
        sig = hmac.new(b"fake-test-secret", payload.encode(), hashlib.sha256).hexdigest()
        self.assertEqual(req.full_url, f"https://demo-fapi.binance.com/fapi/v3/balance?{payload}&signature={sig}")
        self.assertEqual(dict((k.lower(), v) for k, v in req.header_items())["x-mbx-apikey"], "demo-only-key")
        self.assertEqual(req.get_method(), "GET")
        self.assertIsNone(req.data)
        self.assertNotIn("fake-test-secret", req.full_url)

    def test_unavailable_currency_is_unknown_not_zero(self):
        self.fake(TIME, [])
        self.assertIsNone(demo.check_demo_balance("dummy", "dummy")["wallet_balance"])

    def test_bad_secret_missing_input_never_touches_network(self):
        fake = self.fake()
        with self.assertRaises(demo.DemoError):
            demo.check_demo_balance("demo\n", "123")
        self.assertEqual(fake.requests, [])

    def test_time_skew_prevents_key_transmission(self):
        fake = self.fake({"serverTime": NOW - 6000})
        with self.assertRaises(demo.DemoError):
            demo.check_demo_balance("dummy", "dummy")
        self.assertEqual(len(fake.requests), 1)
        self.assertNotIn("dummy", repr(fake.requests[0].header_items()))

    def test_errors_omit_server_response_keys_and_signed_url(self):
        error = HTTPError("https://demo-fapi.binance.com?signature=secret", 401,
                          "sensitive upstream detail", {}, io.BytesIO(b"upstream-secret"))
        self.fake(TIME, error)
        with self.assertRaisesRegex(demo.DemoError, "401") as raised:
            demo.check_demo_balance("dummy", "dummy")
        self.assertNotIn("secret", str(raised.exception))
        self.assertNotIn("sensitive", str(raised.exception))

    def test_redirection_is_denied_including_same_host(self):
        for new_url in ("https://fapi.binance.com/fapi/v3/balance",
                        "https://demo-fapi.binance.com/fapi/v1/order"):
            with self.subTest(new_url=new_url), self.assertRaises(demo.DemoError):
                demo._NoRedirect().redirect_request(None, None, 302, "", {}, new_url)

    def test_malformed_prices_and_oversized_payload(self):
        for value in ("NaN", "Infinity", "0"):
            with self.subTest(value=value), patch.object(demo, "build_opener", return_value=FakeHttp(TIME, {**MARK, "markPrice": value})), self.assertRaises(demo.DemoError):
                demo.probe_demo()
        self.fake(b" " * (demo._LIMIT + 1))
        with self.assertRaisesRegex(demo.DemoError, "large"):
            demo.probe_demo()

    def test_unapproved_routes_never_opened(self):
        fake = self.fake()
        for path, key in (("/fapi/v1/order", ""), ("https://fapi.binance.com", ""),
                          (demo._TIME, "secret"), (demo._BALANCE, "")):
            with self.subTest(path=path), self.assertRaises(demo.DemoError):
                demo._get(path, "", key)
        self.assertEqual(fake.requests, [])


if __name__ == "__main__":
    unittest.main()
