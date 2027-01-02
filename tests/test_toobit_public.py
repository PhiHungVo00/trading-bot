"""Synthetic market and transport fixtures. No public network access in these tests."""
import io
import json
from contextlib import redirect_stdout
from decimal import Decimal
from email.message import Message
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from tradebot import toobit_public as t


NOW = 1_800_000_000_000
BOOK = {"t": NOW-12, "b": [["99", "2"], ["100", "3"]], "a": [["103", "4"], ["101", "2.5"]]}
BARS = [[NOW-(3-i)*60000, "10", "12", "9", "11", "0", 0, "0"] for i in range(3)]


class Reply(io.BytesIO):
    def __init__(self, raw, url, status=200, content_type="application/json"):
        super().__init__(raw)
        self.url = url
        self.status = status
        self.headers = Message()
        self.headers["Content-Type"] = content_type

    def geturl(self):
        return self.url


class SyntheticFeedTests(TestCase):
    def setUp(self):
        # Transport fixtures have an explicitly direct synthetic network policy.
        self.enterContext(patch.object(t, "_require_direct", return_value=None))
        def stamp():
            wall = t._now()
            return wall * 1_000_000, wall, wall * 1_000_000
        self.enterContext(patch.object(t, "_stamp", side_effect=stamp))

    def test_book_contract_depth_and_timestamps(self):
        book = t._book(BOOK, NOW, "synthetic")
        self.assertEqual((book.event_ms, book.received_ms, book.sequence), (NOW-12, NOW, None))
        self.assertEqual(book.bids[0], (Decimal(100), Decimal(3)))
        self.assertEqual(book.asks[0], (Decimal(101), Decimal("2.5")))
        self.assertEqual((book.symbol, book.venue, book.market, book.provenance),
                         ("BTC-SWAP-USDT", "toobit", "linear-perpetual", "synthetic"))
        self.assertIn("unverified", book.size_unit)

    def test_unusable_books_fail_closed(self):
        for bad in [None, [], {}, *[dict(BOOK, t=ts) for ts in [NOW+1, 0, True, NOW-15001]],
                    *[dict(BOOK, b=levels) for levels in [[], {}, [["1"]], [["99", True]],
                      [["1e2", "9"]], [["NaN","1"]], [["1","0"]], [["1","2"]]*6,
                      [["2","1"],["2","3"]], [["101","1"]], [["102","1"]]]]]:
            with self.subTest(), self.assertRaises(t.Unavailable):
                t._book(bad, NOW, "synthetic")

    def test_candle_semantics_and_integrity(self):
        bars = t._bars(BARS, NOW, NOW+2000, "synthetic")
        self.assertEqual((len(bars), bars[-1].open_ms, bars[-1].close), (3, NOW-60000, Decimal(11)))
        self.assertEqual((bars[-1].native_volume, bars[-1].provenance), (0, "synthetic"))
        for bad in ([], [None]*3, BARS[::-1], [BARS[1], *BARS[1:]],
                    [*BARS[:2], [NOW, *BARS[-1][1:]]],
                    [BARS[0][:1]+["4", "3", "4", "2", "1", 0, "0"], *BARS[1:]]):
            with self.subTest(), self.assertRaises(t.Unavailable):
                t._bars(bad, NOW, NOW+2000, "synthetic")
        for received in [NOW-1, NOW+76000]:
            with self.assertRaises(t.Unavailable):
                t._bars(BARS, NOW, received, "synthetic")

    def test_public_requests_exact_only_and_sanitized_cli(self):
        expected = [t._HOST + t._DEPTH, t._HOST + t._KLINES + f"&startTime={NOW-180000}&endTime={NOW-1}"]
        with patch.object(t, "_now", return_value=NOW+2000):
            for i, kind in enumerate(["depth", "candles"]):
                def respond(req, timeout):
                    self.assertEqual(req.get_method(), "GET")
                    self.assertEqual(req.full_url, expected[i])
                    self.assertEqual(req.header_items(), [("Accept","application/json")])
                    self.assertIsNone(req.data)
                    self.assertEqual(timeout, 4)
                    return Reply(json.dumps((BOOK, BARS)[i]).encode(), req.full_url)
                with patch("urllib.request.OpenerDirector.open", side_effect=respond):
                    buf = io.StringIO()
                    with redirect_stdout(buf):
                        self.assertEqual(t.main([kind, "--public"]), 0)
                    obj = json.loads(buf.getvalue())
                    self.assertEqual(obj["status"], "observed")
                    self.assertEqual(set(obj), ({"symbol","kind","status","bids","asks","age_ms"},
                                                 {"symbol","kind","status","count"})[i])

    def test_default_off_and_forbidden_path_send_nothing(self):
        with patch("urllib.request.OpenerDirector.open") as transport:
            with redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(t.main(["depth"]), 2)
                self.assertIn("opt-in", buf.getvalue())
            with self.assertRaises(t.Unavailable):
                t.PublicFeed(enabled=True)._get("/unauthorized/path")
            transport.assert_not_called()

    def test_transport_denials_latched_and_privacy(self):
        for code in [301, 401, 403, 407, 418, 429, 451, 503]:
            with self.subTest(code=code):
                feed = t.PublicFeed(enabled=True)
                error = HTTPError("https://invalid.invalid", code, "PRIVATE-DIAGNOSTIC", {}, io.BytesIO())
                with patch.object(feed._opener, "open", side_effect=error) as transport:
                    with self.assertRaisesRegex(t.Unavailable, f"^provider HTTP {code}$"):
                        feed.depth()
                    with self.assertRaisesRegex(t.Unavailable, "rate limit" if code == 503 else "stopped"):
                        feed.depth()
                    self.assertEqual(transport.call_count, 1)
        self.assertIsNone(t._BlockRedirect().redirect_request(None, None, 302, "", {}, "https://elsewhere.invalid"))

    def test_bad_provider_responses(self):
        url = t._HOST + t._DEPTH
        for reply in [Reply(b"9"*5000, url), Reply(b"NaN", url), Reply(b"x", url), Reply(b'{"a":1,"a":2}', url),
                      Reply(b"1"*(t._CAP+1), url), Reply(b"{}",url,content_type="text/html"),
                      Reply(b"{}",url,status=201), Reply(b"{}",url+"other")]:
            feed = t.PublicFeed(enabled=True)
            with patch.object(feed._opener, "open", return_value=reply):
                with self.assertRaises(t.Unavailable):
                    feed.depth()
        feed = t.PublicFeed(enabled=True)
        with patch.object(feed._opener, "open", side_effect=URLError("PRIVATE-DIAGNOSTIC")):
            with self.assertRaisesRegex(t.Unavailable, "^public transport unavailable$"):
                feed.depth()
        for cause, expected in [(t.socket.gaierror(), "DNS"), (TimeoutError(), "timed out"),
                                (t.ssl.SSLError(), "TLS")]:
            f = t.PublicFeed(enabled=True)
            with patch.object(f._opener, "open", side_effect=URLError(cause)), self.assertRaisesRegex(t.Unavailable, expected):
                f.depth()
        with patch.object(feed._opener, "open", return_value=Reply(b"{}",url)), \
             patch.object(t.time, "monotonic", side_effect=[1e6, 1e6+6]):
            with self.assertRaisesRegex(t.Unavailable, "deadline"):
                feed.depth()

    def test_matching_time_replays_and_gaps_not_emitted(self):
        feed = t.PublicFeed(enabled=True)
        next_time = NOW + 70000
        with patch.object(feed, "_get", side_effect=[(BOOK,NOW), (BOOK,NOW),
                (dict(BOOK,t=NOW-1000),NOW), (dict(BOOK,t=next_time),next_time)]):
            feed.depth()
            for _ in range(2):
                with self.assertRaisesRegex(t.Unavailable, "duplicate or regressed"):
                    feed.depth()
            with self.assertRaisesRegex(t.Unavailable, "observation gap"):
                feed.depth()
        with self.assertRaisesRegex(t.Unavailable,"stopped"):
            feed.depth()
        feed = t.PublicFeed(enabled=True)
        feed._count = 60
        with self.assertRaisesRegex(t.Unavailable,"stopped"):
            feed.depth()
