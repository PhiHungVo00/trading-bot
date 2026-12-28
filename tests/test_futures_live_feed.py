"""Deterministic closed-bar polling tests; no authenticated requests or orders."""
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from tradebot.data import MarketDataError
from tradebot.futures_data import FundingEvent, FuturesDataset
from tradebot.futures_feed import ClosedBarFeed
from tradebot.models import Candle


STEP = timedelta(minutes=1)
UTC = timezone.utc
T0 = datetime(2026, 1, 1, 0, 10, 5, tzinfo=UTC)


def dataset(start, count=3, *, prices=None, marks=None, events=(), **kwargs):
    bars = tuple(Candle(start + i*STEP, 100, 102, 98,
                        100 if prices is None else prices[i], 10)
                 for i in range(count))
    refs = tuple(Candle(bar.timestamp, 100, 102, 98,
                        100 if marks is None else marks[i], 0)
                 for i, bar in enumerate(bars))
    return FuturesDataset(kwargs.pop("symbol", "BTCUSDT"), "1m",
                          bars, refs, tuple(events), **kwargs)


class Clock:
    def __init__(self, now=T0):
        self.now = now
        self.elapsed = 0.0

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)
        self.elapsed += seconds


class FakeFetcher:
    def __init__(self):
        self.calls = []
        self.mutate = lambda data: data

    def __call__(self, symbol, interval, limit, *, start, timeout):
        self.calls.append((symbol, interval, limit, start, timeout))
        return self.mutate(dataset(start, limit))


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.fetch = FakeFetcher()
        self.feed = ClosedBarFeed(interval="1m", lookback=3,
                                  fetcher=self.fetch,
                                  wall_clock=lambda: self.clock.now,
                                  monotonic_clock=lambda: self.clock.elapsed)

    def poll(self, expect):
        result = self.feed.poll()
        self.assertEqual(result.status, expect)
        if expect not in ("warming", "unchanged", "updated"):
            self.assertIsNone(result.dataset)
            self.assertEqual(result.new_open_times, ())
        return result

    def test_warmup_no_retroactive_bars_and_duplicate_poll_is_safe(self):
        first = self.poll("warming")
        self.assertEqual(first.new_open_times, ())
        self.assertEqual(first.observed_at, T0)
        self.assertEqual(first.last_good_end, T0-timedelta(seconds=5))
        self.assertEqual(self.fetch.calls[0],
                         ("BTCUSDT", "1m", 3, first.last_good_end-3*STEP, 10.0))
        self.assertEqual(self.poll("unchanged").new_open_times, ())
        self.clock.advance(60)
        next_ = self.poll("updated")
        self.assertEqual(next_.new_open_times, (first.last_good_end,))
        self.assertEqual(next_.last_good_end, first.last_good_end+STEP)
        self.clock.advance(60)
        self.assertEqual(self.poll("updated").new_open_times,
                         (first.last_good_end+STEP,))

    def test_settlement_delay_excludes_recently_closed_bar(self):
        self.clock.now -= timedelta(seconds=1)
        prior = self.poll("warming")
        self.assertEqual(prior.last_good_end, T0-timedelta(seconds=65))
        self.clock.advance(1)
        self.assertEqual(self.poll("updated").new_open_times,
                         (prior.last_good_end,))

    def test_outage_backoff_no_overwrites_and_contiguous_recovery(self):
        base = self.poll("warming")
        self.clock.advance(60)

        def unavailable(_):
            raise MarketDataError("public market data HTTP 503; no data imported")
        self.fetch.mutate = unavailable
        a = self.poll("error")
        self.assertEqual((a.failure_count, a.retry_in, a.last_good_end),
                         (1,1.0,base.last_good_end))
        calls = len(self.fetch.calls)
        self.assertEqual(self.poll("backoff").retry_in,1.0)
        self.assertEqual(len(self.fetch.calls), calls)
        self.clock.advance(1)
        b = self.poll("error")
        self.assertEqual((b.failure_count,b.retry_in),(2,2.0))
        self.clock.advance(2)
        self.fetch.mutate = lambda ds: ds
        good = self.poll("updated")
        self.assertEqual(good.failure_count,0)
        self.assertEqual(good.new_open_times,(base.last_good_end,))

    def test_bounded_backoff_with_no_busy_loop(self):
        self.feed = ClosedBarFeed(interval="1m", lookback=2, backoff_initial=2,
                                  backoff_cap=5, fetcher=self.fetch,
                                  wall_clock=lambda: self.clock.now,
                                  monotonic_clock=lambda: self.clock.elapsed)
        def fail(_):
            raise TimeoutError("not exposed")
        self.fetch.mutate = fail
        for wait in (2,4,5,5,5):
            r = self.poll("error")
            self.assertEqual(r.retry_in,wait)
            self.assertNotIn("not exposed",r.detail)
            self.clock.advance(wait)

    def test_stale_or_future_provider_dataset_rejected(self):
        base = self.poll("warming")
        self.clock.advance(60)
        for offset in (-STEP, STEP):
            self.fetch.mutate = lambda ds: dataset(ds.trades[0].timestamp + offset)
            r = self.poll("stale")
            self.assertEqual(r.last_good_end,base.last_good_end)
            self.clock.advance(r.retry_in)
        self.fetch.mutate = lambda ds: ds
        self.assertEqual(self.poll("updated").new_open_times, (base.last_good_end,))

    def test_fetch_crossing_a_close_boundary_is_not_published(self):
        base = self.poll("warming")

        def slow(ds):
            self.clock.advance(61)
            return ds
        self.fetch.mutate = slow
        r = self.poll("stale")
        self.assertEqual(r.last_good_end,base.last_good_end)
        self.assertEqual(r.observed_at,self.clock.now)
        self.fetch.mutate = lambda ds: ds
        self.clock.advance(r.retry_in)
        self.assertEqual(self.poll("updated").new_open_times, (base.last_good_end,))

    def test_local_clock_regression_rejected(self):
        base = self.poll("warming")
        self.clock.now -= STEP
        calls = len(self.fetch.calls)
        r = self.poll("stale")
        self.assertEqual(r.last_good_end,base.last_good_end)
        self.assertEqual(len(self.fetch.calls),calls)

    def test_gap_latches_no_implicit_reset(self):
        base = self.poll("warming")
        self.clock.advance(180)  # next window is adjacent: cannot verify overlap
        self.assertEqual(self.poll("gap").last_good_end,base.last_good_end)
        calls = len(self.fetch.calls)
        self.clock.advance(60)
        self.poll("gap")
        self.assertEqual(len(self.fetch.calls),calls)

    def test_change_of_trade_mark_or_funding_in_overlap_latches_revision(self):
        for field in ("trade","mark","funding"):
            with self.subTest(field=field):
                self.setUp()
                base = self.poll("warming")
                self.clock.advance(60)

                def revised(ds):
                    start = ds.trades[0].timestamp
                    if field=="trade":
                        return dataset(start,prices=[101,100,100])
                    if field=="mark":
                        return dataset(start,marks=[101,100,100])
                    return dataset(start,events=[FundingEvent(start, .001,100)])
                self.fetch.mutate = revised
                self.assertEqual(self.poll("revision").last_good_end,base.last_good_end)
                calls = len(self.fetch.calls)
                self.fetch.mutate = lambda ds: ds
                self.clock.advance(60)
                self.poll("revision")
                self.assertEqual(len(self.fetch.calls),calls)

    def test_no_fake_or_other_symbol_datasets_accepted(self):
        for overrides in ({"venue":"synthetic"},{"symbol":"ETHUSDT"}):
            self.fetch.mutate = lambda ds: dataset(ds.trades[0].timestamp, **overrides)
            r = self.poll("error")
            self.clock.advance(r.retry_in)

    def test_geographic_denial_or_retry_after_latches_blocked(self):
        for message in ("public market data HTTP 451; no data imported",
                        "public market data HTTP 403; no data imported",
                        "public market data HTTP 418; no data imported",
                        "HTTP 429; respect Retry-After before retrying"):
            with self.subTest(message=message):
                self.setUp()
                def denied(_):
                    raise MarketDataError(message)
                self.fetch.mutate = denied
                self.poll("blocked")
                self.clock.advance(120)
                self.poll("blocked")
                self.assertEqual(len(self.fetch.calls),1)

    def test_constructor_rejects_bad_config_before_fetch(self):
        for kwargs in ({"lookback":1},{"lookback":True},{"lookback":5001},
                       {"settlement_delay":60},{"settlement_delay":-1},
                       {"settlement_delay":float("inf")},{"backoff_cap":.1},
                       {"backoff_initial":0},{"timeout":False},
                       {"interval":"1s"},{"symbol":"BTC/USDT"}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                ClosedBarFeed(**kwargs)

    def test_actual_public_adapter_integration_never_uses_open_or_private_data(self):
        from urllib.parse import parse_qs, urlsplit
        from tradebot.futures_data import fetch_futures

        requests=[]
        def get(url, timeout):
            q = urlsplit(url)
            params = parse_qs(q.query)
            requests.append(q.path)
            self.assertEqual((q.scheme,q.netloc),("https","fapi.binance.com"))
            now_ms = int(self.clock.now.timestamp()*1000)
            if q.path.endswith("/time"):
                return {"serverTime":now_ms}
            a,b,count=(int(params[k][0]) for k in ("startTime","endTime","limit"))
            if q.path.endswith("/fundingRate"):
                return []
            self.assertLess(b,now_ms)
            return [[ts,"100","102","98","100","0",ts+59999,"0",0,"0","0","0"]
                    for ts in range(a,b+1,60000)][:count]

        self.feed = ClosedBarFeed(interval="1m",lookback=3,fetcher=fetch_futures,
                                  wall_clock=lambda: self.clock.now,
                                  monotonic_clock=lambda: self.clock.elapsed)
        with patch("tradebot.futures_data._get_json",side_effect=get):
            self.poll("warming")
            self.clock.advance(60)
            self.poll("updated")
        self.assertEqual(set(requests),{"/fapi/v1/time","/fapi/v1/continuousKlines",
                                        "/fapi/v1/markPriceKlines","/fapi/v1/fundingRate"})
