"""Public-only perpetual dataset: no account, private HTTP, or live fills."""
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import tradebot.futures_data as fd
from tradebot.data import MarketDataError


PERIOD = 3600000
FIRST = 1704067200000
UTC = timezone.utc


class FakeExchange:
    def __init__(self, count=6, events=None):
        self.count = count
        self.events = [FIRST + PERIOD + 4, FIRST + 4 * PERIOD] if events is None else events
        self.calls = []

    def __call__(self, url, timeout):
        parsed = urlsplit(url)
        assert parsed.scheme == "https" and parsed.hostname == "fapi.binance.com"
        endpoint = parsed.path.split("/")[-1]
        params = {k:v[0] for k,v in parse_qs(parsed.query).items()}
        self.calls.append((endpoint, params))
        if endpoint == "time":
            return {"serverTime": FIRST + self.count * PERIOD + 12000}
        a, b, limit = (int(params[k]) for k in ("startTime","endTime","limit"))
        if endpoint == "fundingRate":
            assert params["symbol"] == "BTCUSDT"
            return [{"symbol":"BTCUSDT", "fundingTime":x, "fundingRate":"-0.0001",
                     "markPrice":"99.5"} for x in self.events if a <= x <= b][:limit]
        if endpoint == "continuousKlines":
            assert params["pair"] == "BTCUSDT" and params["contractType"] == "PERPETUAL"
            op, volume = "100","42"
        elif endpoint == "markPriceKlines":
            assert params["symbol"] == "BTCUSDT"
            op, volume = "99","0"
        else:
            raise AssertionError(endpoint)
        return [[x,op,"110","90","103",volume,x+PERIOD-1,"0",0,"0","0","0"]
                for x in range(a,b+1,PERIOD)][:limit]


class PerpetualDataTests(unittest.TestCase):
    def fetch(self, exch=None, **kw):
        with patch.object(fd, "_get_json", side_effect=exch or FakeExchange()):
            return fd.fetch_futures(limit=kw.pop("limit",6), **kw)

    def test_public_pages_match_mark_and_traded_periods(self):
        feed=FakeExchange(); now=datetime.fromtimestamp(FIRST/1000,UTC)
        with patch.object(fd,"_BAR_PAGE",2), patch.object(fd,"_FUNDING_PAGE",1):
            ds=self.fetch(feed,start=now)
        self.assertEqual((ds.venue,ds.symbol,ds.interval),("binance-usdm","BTCUSDT","1h"))
        self.assertEqual([x.timestamp for x in ds.trades],[now+timedelta(hours=i) for i in range(6)])
        self.assertEqual([x.open for x in ds.marks],[99]*6)
        self.assertEqual(ds.funding[0].timestamp,now+timedelta(hours=1,milliseconds=4))
        self.assertEqual((ds.funding[0].rate,ds.funding[0].mark_price),(-.0001,99.5))
        self.assertEqual(sum(k=="continuousKlines" for k,p in feed.calls),3)
        self.assertEqual(sum(k=="fundingRate" for k,p in feed.calls),3)
        self.assertEqual(self.fetch().trades,ds.trades)

    def test_invalid_request_never_calls_network_except_future_check(self):
        for kwargs in ({"symbol":"BTC/USDT"},{"symbol":"BTCUSD_X"},{"interval":"1M"},
                       {"limit":0},{"limit":True},{"timeout":float("nan")},
                       {"start":datetime(2024,1,1)},{"start":datetime(2024,1,1,0,5,tzinfo=UTC)}):
            with self.subTest(kwargs=kwargs), patch.object(fd,"_get_json") as get:
                with self.assertRaises(ValueError):fd.fetch_futures(**kwargs)
                get.assert_not_called()
        feed=FakeExchange()
        with self.assertRaisesRegex(ValueError,"closed"):
            self.fetch(feed,start=datetime(2024,1,1,1,tzinfo=UTC))
        self.assertEqual([x[0] for x in feed.calls],["time"])

    def test_missing_and_malformed_responses_fail_closed(self):
        for endpoint,modify in [("continuousKlines",lambda r:r[1:]),
                                ("markPriceKlines",lambda r:r[:-1]),
                                ("markPriceKlines",lambda r:[r[1],r[0],*r[2:]]),
                                ("continuousKlines",lambda r:[r[0][:6]+[FIRST+PERIOD]+r[0][7:],*r[1:]]),
                                ("markPriceKlines",lambda r:[[r[0][0],"nan",*r[0][2:]],*r[1:]]),
                                ("fundingRate",lambda r:r+r[:1]),
                                ("fundingRate",lambda r:[dict(r[0],symbol="ETHUSDT")]),
                                ("fundingRate",lambda r:[dict(r[0],fundingTime=FIRST-1)]),
                                ("fundingRate",lambda r:[dict(r[0],markPrice="")]),
                                ("fundingRate",lambda r:[dict(r[0],fundingRate="1e999")]),
                                ("time",lambda r:{"serverTime":True})]:
            def get(url,t,feed=FakeExchange()):
                r=feed(url,t)
                return modify(r) if urlsplit(url).path.endswith("/"+endpoint) else r
            with self.subTest(endpoint=endpoint,modify=modify),self.assertRaises(ValueError):self.fetch(get)

    def test_plausibility_funding_silence_fail_long_window_not_short(self):
        self.assertEqual(self.fetch(FakeExchange(events=[])).funding,())
        with self.assertRaisesRegex(MarketDataError,"funding"):
            self.fetch(FakeExchange(30,events=[]),limit=30)

    def test_json_roundtrip_and_validation(self):
        ds=self.fetch()
        with TemporaryDirectory() as d:
            p=Path(d)/"research.json"
            fd.save_dataset(ds,p)
            self.assertEqual(fd.load_dataset(p),ds)
            pristine=json.loads(p.read_text())
            for mutate in (lambda x:x.update(schema="other"),lambda x:x.update(venue="live"),
                           lambda x:x["marks"].pop(),lambda x:x["trades"].append(x["trades"][-1]),
                           lambda x:x["funding"][0].__setitem__(1,True)):
                data=json.loads(json.dumps(pristine));mutate(data);p.write_text(json.dumps(data))
                with self.assertRaises(ValueError):fd.load_dataset(p)

    def test_short_window_does_not_force_a_fake_funding_event(self):
        ds=self.fetch(FakeExchange(events=[]),start=datetime(2024,1,1,4,tzinfo=UTC),limit=1)
        self.assertEqual(len(ds.trades),1)
        self.assertEqual(ds.funding,())
        self.assertEqual(ds.trades[0].timestamp.hour,4)

    def test_public_http_error_is_not_replaced_with_prices(self):
        with patch.object(fd, "_get_json", side_effect=MarketDataError("HTTP 451")) as get:
            with self.assertRaisesRegex(MarketDataError,"451"):
                fd.fetch_futures()
        self.assertEqual(get.call_count,1)

    def test_custom_and_synthetic_source_not_mislabelled(self):
        base=self.fetch()
        for origin in ("custom","synthetic"):
            ds=fd.FuturesDataset(base.symbol,base.interval,base.trades,base.marks,(),origin)
            with TemporaryDirectory() as d:
                path=Path(d)/"fixture.json"
                fd.save_dataset(ds,path)
                with patch.object(fd, "_get_json") as get:
                    self.assertEqual(fd.load_dataset(path).venue,origin)
                    get.assert_not_called()

    def test_out_of_range_and_duplicate_pages_rejected(self):
        feed=FakeExchange()
        for mode in ("late","repeat"):
            def get(url,timeout):
                r=feed(url,timeout)
                if "continuousKlines" in url and "startTime="+str(FIRST+2*PERIOD) in url:
                    step=1 if mode=="late" else -1
                    r[0][0]+=step*PERIOD
                    r[0][6]+=step*PERIOD
                return r
            with self.subTest(mode=mode), patch.object(fd,"_BAR_PAGE",2):
                with self.assertRaisesRegex(MarketDataError,"timestamps|gap"):
                    self.fetch(get)
