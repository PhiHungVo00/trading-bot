"""All data-connector tests are offline; exercise real HTTP parsing with mocked transport."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from unittest.mock import MagicMock, patch

from tradebot.data import MarketDataError, fetch_candles, load_csv, load_demo, save_csv

HEADER = "timestamp,open,high,low,close,volume\n"
ROW = "2024-01-01T00:00:00Z,10,12,9,11,12.5\n"
BASE = 1_704_067_200_000
HOUR = 3_600_000


def kline(t, **updates):
    row = [t, "10.30", "12", "9.00", "11", "0.5", t + HOUR - 1,
           "5.5", 1, "0.5", "5.5", "0"]
    for index, value in updates.items():
        row[int(index)] = value
    return row


def reply(obj):
    return io.BytesIO(json.dumps(obj).encode())


class DataCSVTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "sample.csv"

    def parse(self, body, **kwargs):
        self.path.write_text(body, encoding="utf-8")
        return load_csv(self.path, **kwargs)

    def test_synthetic_demo_is_hourly_and_roundtrips(self):
        rows = load_demo()
        self.assertEqual(len(rows), 240)
        self.assertEqual(rows[0].timestamp.isoformat(), "2024-01-01T00:00:00+00:00")
        save_csv(rows, self.path)
        self.assertEqual(load_csv(self.path, interval_seconds=3600), rows)

    def test_accepts_explicit_zero_offset(self):
        expected = self.parse(HEADER + ROW)
        self.assertEqual(self.parse(HEADER + ROW.replace("Z", "+00:00")), expected)

    def test_rejects_missing_extra_duplicate_or_reordered_columns(self):
        for header in ["open,close\n", HEADER.replace("low,close", "close,low"),
                       HEADER.replace("volume", "open"), HEADER.strip() + ",symbol\n"]:
            with self.subTest(header=header), self.assertRaises(MarketDataError):
                self.parse(header + ROW)
        for row in [ROW.strip() + ",oops\n", ROW.rsplit(",", 1)[0] + "\n", "\n"]:
            with self.subTest(row=row), self.assertRaises(MarketDataError):
                self.parse(HEADER + row)

    def test_timestamp_utc_and_ohlcv_integrity(self):
        for row in [ROW.replace("Z", ""), ROW.replace("Z", "+01:00"),
                    ROW.replace("2024-01-01", "2024-01-50"),
                    ROW.replace("12.5", "-1"), ROW.replace("12.5", "NaN"),
                    ROW.replace("12.5", "1e999"), ROW.replace(",12,", ",8,"),
                    ROW.replace(",9,", ",0,"), ROW.replace(",11,", ",13,")]:
            with self.subTest(row=row), self.assertRaises(MarketDataError):
                self.parse(HEADER + row)

    def test_rejects_empty_duplicates_out_of_order_and_gaps_without_interpolation(self):
        second = ROW.replace("T00:", "T01:")
        third = ROW.replace("T00:", "T03:")
        for body in [HEADER, HEADER + ROW + ROW, HEADER + second + ROW, HEADER + ROW + second + third]:
            with self.subTest(body=body), self.assertRaises(MarketDataError):
                self.parse(body)
        with self.assertRaises(MarketDataError):
            self.parse(HEADER + ROW + third, interval_seconds=3600)

    def test_atomic_save_preserves_good_file_if_validation_fails(self):
        self.path.write_text("existing", encoding="utf-8")
        with self.assertRaises(MarketDataError):
            save_csv(reversed(load_demo()), self.path)
        self.assertEqual(self.path.read_text(), "existing")


class PublicFeedTests(unittest.TestCase):
    def setUp(self):
        self.opener = MagicMock()
        patcher = patch("tradebot.data.build_opener", return_value=self.opener)
        patcher.start()
        self.addCleanup(patcher.stop)
        psleep = patch("tradebot.data.time.sleep")
        self.sleep = psleep.start()
        self.addCleanup(psleep.stop)

    def fetch(self, payload, now=BASE + 2 * HOUR + 500, **kwargs):
        self.opener.open.side_effect = [reply({"serverTime": now}), reply(payload)]
        return fetch_candles(**kwargs)

    def test_uses_only_public_gets_and_anchors_to_exchange_time(self):
        bars = self.fetch([kline(BASE), kline(BASE+HOUR)], symbol="btcusdt", limit=2)
        self.assertEqual(len(bars), 2)
        self.assertEqual(bars[0].volume, 0.5)
        reqs = [call.args[0] for call in self.opener.open.call_args_list]
        self.assertEqual([urlsplit(r.full_url).path for r in reqs], ["/api/v3/time", "/api/v3/klines"])
        for r in reqs:
            self.assertEqual((r.get_method(), urlsplit(r.full_url).netloc),
                             ("GET", "data-api.binance.vision"))
            self.assertFalse(any("key" in k.lower() or "auth" in k.lower() for k,_ in r.header_items()))
        self.assertEqual(parse_qs(urlsplit(reqs[-1].full_url).query),
                         {"symbol": ["BTCUSDT"], "interval": ["1h"], "limit": ["2"],
                          "endTime": [str(BASE + 2*HOUR - 1)]})

    def test_current_and_future_candles_never_returned(self):
        bars = self.fetch([kline(BASE), kline(BASE+HOUR), kline(BASE+2*HOUR)])
        self.assertEqual(len(bars), 2)

    def test_at_last_millisecond_of_forming_hour_not_yet_closed(self):
        bars = self.fetch([kline(BASE), kline(BASE+HOUR)], now=BASE+2*HOUR-1)
        self.assertEqual(len(bars), 1)
        self.assertEqual(bars[0].timestamp.hour, 0)

    def test_no_orders_or_calls_for_invalid_inputs(self):
        for kwargs in [dict(symbol="btc/test"), dict(interval="1M"), dict(limit=1001),
                       dict(limit=True), dict(limit=0), dict(timeout=0),
                       dict(timeout=float("nan")), dict(timeout=100)]:
            with self.subTest(kwargs=kwargs), self.assertRaises(MarketDataError):
                fetch_candles(**kwargs)
        self.opener.open.assert_not_called()

    def test_rejects_unknown_stale_missing_duplicate_and_unsafe_numeric_data(self):
        for payload in [[], {"error": 1}, [kline(BASE)], [kline(BASE+HOUR)] * 2,
                        [kline(BASE-HOUR), kline(BASE+HOUR)], [kline(BASE+1)],
                        [kline(BASE+HOUR, **{"6": BASE+3*HOUR-1})],
                        [kline(BASE+HOUR, **{"5": "NaN"})], [[BASE]]]:
            with self.subTest(payload=payload), self.assertRaises(MarketDataError):
                self.fetch(payload)

    def test_does_not_silently_substitute_demo_on_error(self):
        for bad in [None, True, "123", {}, {"serverTime": False}]:
            self.opener.open.side_effect = [reply(bad)]
            with self.subTest(bad=bad), self.assertRaises(MarketDataError):
                fetch_candles()
        self.opener.open.side_effect = [io.BytesIO(b"not json")]
        with self.assertRaises(MarketDataError):
            fetch_candles()

    def test_obeys_429_retry_after(self):
        limit = HTTPError("https://example.invalid", 429, "rate limited", {"Retry-After": "3"}, None)
        self.opener.open.side_effect = [limit, reply({"serverTime": BASE+HOUR}), reply([kline(BASE)])]
        self.assertEqual(len(fetch_candles()), 1)
        self.sleep.assert_called_once_with(3)

    def test_transport_retries_are_bounded(self):
        self.opener.open.side_effect = URLError("offline")
        with self.assertRaises(MarketDataError):
            fetch_candles()
        self.assertEqual(self.opener.open.call_count, 3)
        self.assertEqual([c.args for c in self.sleep.call_args_list], [(1,), (2,)])

    def test_long_rate_limit_418_block_and_redirect_no_retry(self):
        for code in (429, 418, 403, 302):
            self.opener.open.reset_mock()
            self.opener.open.side_effect = HTTPError(
                "https://example.invalid", code, "blocked", {"Retry-After": "120"}, None)
            with self.subTest(code=code), self.assertRaises(MarketDataError):
                fetch_candles()
            self.opener.open.assert_called_once()
            self.sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
