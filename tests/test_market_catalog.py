from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from tradebot.data import MarketDataError
from tradebot.futures_data import FundingEvent, FuturesDataset
from tradebot.market_catalog import CoverageError, Gap, MarketCatalog, MarketKey, diagnose_gaps
from tradebot.models import Candle

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
KEY = MarketKey("binance-spot", "BTCUSDT", "1m")


def at(minutes):
    return START + timedelta(minutes=minutes)


def candles(count):
    return tuple(Candle(at(i), 100 + i, 103 + i, 98 + i, 102 + i, i + 1)
                 for i in range(count))


def register(catalog, bars, *, key=KEY, end=None, closed_through=None, source="fixture:v1"):
    end = end if end is not None else at(len(bars))
    return catalog.register(key, bars, source=source, start=START, end=end,
                            closed_through=closed_through if closed_through is not None else end)


class MarketCatalogTests(unittest.TestCase):
    def test_expected_coverage_reports_all_missing_ranges(self):
        bars = candles(8)
        sparse = (bars[1], bars[4], bars[5])
        expected = (Gap(at(0), at(1), 1), Gap(at(2), at(4), 2), Gap(at(6), at(8), 2))
        self.assertEqual(diagnose_gaps(KEY, sparse, start=START, end=at(8)), expected)
        self.assertEqual(diagnose_gaps(KEY, (), start=START, end=at(8)), (Gap(START, at(8), 8),))
        catalog = MarketCatalog()
        with self.assertRaises(CoverageError) as raised:
            register(catalog, sparse, end=at(8))
        self.assertEqual((raised.exception.stream, raised.exception.gaps), ("trade", expected))
        with self.assertRaisesRegex(MarketDataError, "not registered"):
            catalog.metadata(KEY)
        self.assertEqual(register(catalog, bars).trade_count, 8)

    def test_rejects_invalid_inputs(self):
        bars = candles(5)
        for candidate, end, cutoff, message in [
            ((bars[0], bars[0]), at(5), at(5), "duplicate"),
            ((bars[2], bars[1]), at(5), at(5), "out-of-order"),
            ((replace(bars[0], timestamp=at(0.5)),), at(5), at(5), "off-grid candle"),
            (bars, at(4), at(5), "outside requested coverage"),
            (bars, at(4.5), at(5), "boundaries"),
            (bars, at(5), at(4.5), "unclosed"),
            (bars, at(5), datetime(2024, 1, 1, 0, 5), "timezone-aware"),
        ]:
            with self.subTest(message=message), self.assertRaisesRegex(MarketDataError, message):
                register(MarketCatalog(), candidate, end=end, closed_through=cutoff)
        with self.assertRaisesRegex(MarketDataError, "source"):
            register(MarketCatalog(), bars, source=" ")

    def test_exact_keys_and_content_hash(self):
        catalog = MarketCatalog()
        bars = candles(5)
        metadata = register(catalog, bars)
        self.assertEqual((metadata.key, metadata.source, metadata.start, metadata.end,
                          metadata.closed_through), (KEY, "fixture:v1", START, at(5), at(5)))
        self.assertEqual(metadata.content_sha256,
                         register(MarketCatalog(), bars, source="mirror:v1").content_sha256)
        self.assertNotEqual(metadata.content_sha256, register(
            MarketCatalog(), (*bars[:-1], replace(bars[-1], volume=25))).content_sha256)
        with self.assertRaisesRegex(MarketDataError, "already registered"):
            register(catalog, bars, source="mirror:v1")
        for key in (MarketKey("other", KEY.symbol, "1m"),
                    MarketKey(KEY.venue, "ETHUSDT", "1m"),
                    MarketKey(KEY.venue, KEY.symbol, "5m"),
                    MarketKey(KEY.venue, "btcusdt", "1m")):
            with self.subTest(key=key), self.assertRaisesRegex(MarketDataError, "not registered"):
                catalog.read(key, as_of=at(5))

    def test_rollup_ohlcv_and_close_visibility(self):
        bars = list(candles(120))
        bars[1] = replace(bars[1], high=1000)
        bars[2] = replace(bars[2], low=1)
        for interval, width in (("5m", 5), ("15m", 15), ("1h", 60)):
            with self.subTest(interval=interval):
                catalog = MarketCatalog()
                parent = register(catalog, bars)
                result = catalog.aggregate(KEY, interval, start=START, end=at(2 * width),
                                           as_of=at(2 * width))
                self.assertEqual((result.parent_key, result.parent_sha256, result.source),
                                 (KEY, parent.content_sha256, parent.source))
                self.assertEqual(result.trade_count, 2)
                self.assertEqual(catalog.read(result.key, as_of=at(0)).trades, ())
                before = at(width) - timedelta(microseconds=1)
                self.assertEqual(catalog.read(result.key, as_of=before).trades, ())
                snapshot = catalog.read(result.key, as_of=at(width))
                self.assertIsNone(snapshot.marks)
                self.assertIsNone(snapshot.funding)
                (first,) = snapshot.trades
                self.assertEqual(first.available_at, at(width))
                self.assertEqual(first.candle, Candle(
                    START, bars[0].open, 1000, 1, bars[width - 1].close,
                    sum(bar.volume for bar in bars[:width])))
                self.assertEqual(len(catalog.read(result.key, as_of=at(2 * width)).trades), 2)
                self.assertEqual(len(catalog.read(KEY, as_of=before).trades), width - 1)

    def test_prefix_is_independent_of_future_rows(self):
        bars = candles(10)
        short = MarketCatalog()
        long = MarketCatalog()
        register(short, bars[:5])
        register(long, (*bars[:5], *(replace(bar, volume=1e12) for bar in bars[5:])))
        self.assertEqual(short.read(KEY, as_of=at(5)), long.read(KEY, as_of=at(5)))
        entries = [catalog.aggregate(KEY, "5m", start=START, end=at(5), as_of=at(5))
                   for catalog in (short, long)]
        self.assertEqual(entries[0].content_sha256, entries[1].content_sha256)
        self.assertNotEqual(entries[0].parent_sha256, entries[1].parent_sha256)
        self.assertEqual(short.read(entries[0].key, as_of=at(5)),
                         long.read(entries[1].key, as_of=at(5)))

    def test_aggregation_rejects_incomplete_or_unavailable_windows(self):
        catalog = MarketCatalog()
        register(catalog, candles(9))
        for start, end, now, message in [
            (at(1), at(5), at(5), "boundaries"),
            (START, at(9), at(10), "boundaries"),
            (START, at(10), at(10), "outside registered"),
            (at(-5), at(5), at(5), "outside registered"),
            (START, at(5), at(5) - timedelta(microseconds=1), "not yet available"),
        ]:
            with self.subTest(message=message), self.assertRaisesRegex(MarketDataError, message):
                catalog.aggregate(KEY, "5m", start=start, end=end, as_of=now)
        with self.assertRaisesRegex(MarketDataError, "expected 1m"):
            catalog.aggregate(KEY, "30m", start=START, end=at(30), as_of=at(30))
        result = catalog.aggregate(KEY, "5m", start=START, end=at(5), as_of=at(5))
        with self.assertRaisesRegex(MarketDataError, "expected 1m"):
            catalog.aggregate(result.key, "15m", start=START, end=at(15), as_of=at(15))
        with self.assertRaisesRegex(MarketDataError, "already registered"):
            catalog.aggregate(KEY, "5m", start=START, end=at(5), as_of=at(5))

    def test_futures_preserve_distinct_marks_and_funding(self):
        trades = candles(15)
        marks = tuple(Candle(bar.timestamp, bar.open + 20, bar.high + 20,
                             bar.low + 20, bar.close + 20, 0) for bar in trades)
        events = (FundingEvent(at(0), -0.001, 123), FundingEvent(at(5), 0.002, 125),
                  FundingEvent(at(5) + timedelta(milliseconds=3), -0.003, 127),
                  FundingEvent(at(10), 0.004, 130))
        dataset = FuturesDataset("BTCUSDT", "1m", trades, marks, events)
        catalog = MarketCatalog()
        parent = catalog.register_futures(dataset, source="fixture:perpetual",
                                          start=START, end=at(15), closed_through=at(15))
        self.assertEqual(catalog.read(parent.key, as_of=at(5)).funding, events[:2])
        result = catalog.aggregate(parent.key, "5m", start=at(5), end=at(15), as_of=at(15))
        self.assertEqual((result.mark_count, result.funding_count), (2, 3))
        before_close = catalog.read(result.key, as_of=at(5))
        self.assertEqual((before_close.marks, before_close.funding), ((), events[1:2]))
        at_close = catalog.read(result.key, as_of=at(10))
        self.assertEqual(at_close.funding, events[1:])
        (mark,) = at_close.marks
        self.assertEqual(mark.candle, Candle(at(5), 125, 132, 123, 131, 0))
        self.assertEqual(mark.available_at, at(10))
        self.assertEqual(at_close.trades[0].candle.volume, 40)

        first_window = MarketCatalog()
        first_window.register_futures(dataset, source="fixture:perpetual",
                                      start=START, end=at(15), closed_through=at(15))
        first = first_window.aggregate(parent.key, "5m", start=START, end=at(5), as_of=at(5))
        self.assertEqual(first_window.read(first.key, as_of=at(5)).funding, events[:1])
        self.assertEqual(first_window.read(first.key, as_of=at(5)).funding +
                         catalog.read(result.key, as_of=at(15)).funding, events)
        with self.assertRaisesRegex(MarketDataError, "zero volume"):
            MarketCatalog().register_futures(
                replace(dataset, marks=trades), source="fixture:perpetual",
                start=START, end=at(15), closed_through=at(15))
