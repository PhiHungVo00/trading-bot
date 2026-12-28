"""Depth replay must never turn missing or future liquidity into a fill."""
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal, localcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tradebot.instruments import parse_exchange_info
from tradebot.orderbook import (
    BookReconciler, DepthError, DepthRecorder, StreamReset,
    capture_depth_snapshot, estimate_taker_fill, load_tape,
    parse_depth_diff, parse_depth_snapshot,
)

D = Decimal
BASE = 1767225600000


def snap(seq=100, recv=BASE + 100, **overrides):
    raw = {"lastUpdateId": seq, "E": recv - 5, "T": recv - 6,
           "bids": [["99", "2"], ["98", "3"]],
           "asks": [["101", "1"], ["102", "2"]]}
    raw.update(overrides)
    return parse_depth_snapshot(raw, "BTCUSDT", recv)


def event(first, final, prior, recv, *, bids=(), asks=(), **overrides):
    raw = {"e": "depthUpdate", "s": "BTCUSDT", "E": recv - 5,
           "T": recv - 6, "U": first, "u": final, "pu": prior,
           "b": [list(row) for row in bids], "a": [list(row) for row in asks]}
    raw.update(overrides)
    return parse_depth_diff(raw, recv)


class ReconcilerTests(unittest.TestCase):
    def test_bootstrap_drops_old_buffer_and_requires_bridge(self):
        book = BookReconciler("BTCUSDT")
        book.accept(event(90, 95, 89, BASE + 10))
        book.accept(event(96, 103, 95, BASE + 20, asks=[("101", "2")]))
        book.accept(event(104, 106, 103, BASE + 30, bids=[("99", "1")]))
        book.accept(snap())
        q = book.quote(BASE + 100)
        self.assertEqual(q.update_id, 106)
        self.assertEqual(q.received_ms, BASE + 100)
        self.assertEqual(q.asks[0], (D("101"), D("2")))
        self.assertEqual(q.bids[0], (D("99"), D("1")))
        self.assertEqual(book.state, "ready")

    def test_no_quote_until_snapshot_and_first_bridge(self):
        book = BookReconciler("BTCUSDT")
        with self.assertRaises(DepthError):book.quote(BASE)
        book.accept(snap())
        with self.assertRaises(DepthError):book.quote(BASE+100)
        book.accept(event(90,95,89,BASE+110))
        with self.assertRaises(DepthError):book.quote(BASE+110)
        book.accept(event(96,101,95,BASE+120))
        self.assertEqual(book.quote(BASE+120).update_id,101)

    def test_atomic_updates_zero_unknown_delete_and_frontier(self):
        book=BookReconciler("BTCUSDT")
        book.accept(snap())
        book.accept(event(100,101,99,BASE+120,asks=[("101","0"),("200","99"),("300","0")],
                          bids=[("99","0"),("97","900")]))
        q=book.quote(BASE+120)
        self.assertEqual(q.bids,((D("98"),D("3")),))
        self.assertEqual(q.asks,((D("102"),D("2")),))
        filled=estimate_taker_fill(q,"buy","5",decision_ms=BASE+120)
        self.assertEqual((filled.filled,filled.remaining),(D("2"),D("3")))
        book.accept(event(102,104,101,BASE+130,bids=[("100","1")]))
        self.assertEqual(book.quote(BASE+130).bids[0],(D("100"),D("1")))

    def test_duplicate_reorder_gap_crossed_empty_and_identity_latch(self):
        for type_ in ("duplicate","old","gap","cross","empty","symbol"):
            with self.subTest(type_=type_):
                book=BookReconciler("BTCUSDT")
                book.accept(snap())
                first=event(100,101,99,BASE+120)
                book.accept(first)
                bad={
                    "duplicate":first,
                    "old":event(99,100,98,BASE+130),
                    "gap":event(106,107,105,BASE+130),
                    "cross":event(102,103,101,BASE+130,bids=[("103","1")]),
                    "empty":event(102,103,101,BASE+130,bids=[("99","0"),("98","0")]),
                    "symbol":event(102,103,101,BASE+130,s="ETHUSDT"),
                }[type_]
                with self.assertRaises(DepthError):book.accept(bad)
                self.assertEqual(book.state,"fault")
                with self.assertRaises(DepthError):book.quote(BASE+130)
                with self.assertRaises(DepthError):book.accept(event(102,103,101,BASE+140))
                book.accept(StreamReset("BTCUSDT",BASE+150))
                with self.assertRaises(DepthError):book.quote(BASE+150)
                book.accept(snap(200,BASE+160))
                book.accept(event(200,201,199,BASE+170))
                self.assertEqual(book.quote(BASE+170).update_id,201)

    def test_missing_bridge_and_overflow_fail_closed(self):
        book=BookReconciler("BTCUSDT")
        book.accept(snap())
        with self.assertRaises(DepthError):book.accept(event(102,105,101,BASE+120))
        self.assertEqual(book.state,"fault")
        book=BookReconciler("BTCUSDT",max_buffer_events=1)
        book.accept(event(90,95,89,BASE+10))
        with self.assertRaises(DepthError):book.accept(event(96,103,95,BASE+20))
        self.assertEqual(book.state,"fault")

    def test_stale_and_future_and_out_of_order_time(self):
        book=BookReconciler("BTCUSDT",max_age_ms=100)
        book.accept(snap())
        book.accept(event(100,101,99,BASE+120))
        with self.assertRaises(DepthError):book.quote(BASE+119)
        with self.assertRaises(DepthError):book.quote(BASE+1000)
        self.assertEqual(book.state,"fault")
        book=BookReconciler("BTCUSDT",max_age_ms=50)
        with self.assertRaises(DepthError):book.accept(snap(E=BASE+1,T=BASE))
        self.assertEqual(book.state,"fault")
        book=BookReconciler("BTCUSDT")
        book.accept(snap())
        book.accept(event(100,101,99,BASE+120))
        with self.assertRaises(DepthError):book.accept(event(102,103,101,BASE+119))

    def test_snapshot_and_diff_input_validation(self):
        for overrides in ({"bids":[["99","0"]]}, {"asks":[["101","NaN"]]},
                          {"bids":[["99","1"],["99.0","4"]]},
                          {"bids":[["103","1"]]}, {"lastUpdateId":True},
                          {"E":BASE+150},{"T":BASE+1000}, {"symbol":"ETHUSDT"},
                          {"bids":[]},{"asks":[[101,"1"]]}):
            with self.subTest(overrides=overrides),self.assertRaises(DepthError):
                snap(**overrides)
        for overrides in ({"b":[["99","-1"]]},{"u":99},{"pu":102},{"E":True},{"T":BASE+500},
                          {"s":"BTC/USDT"},{"e":"trade"},{"a":[["100","1"],["100.0","0"]]}):
            with self.subTest(overrides=overrides),self.assertRaises(DepthError):
                event(100,101,99,BASE+120,**overrides)

    def test_raw_bad_message_latches(self):
        book=BookReconciler("BTCUSDT")
        book.accept(snap())
        with self.assertRaises(DepthError):book.push_diff({"e":"trade"},BASE+120)
        self.assertEqual(book.state,"fault")


class EstimatorTests(unittest.TestCase):
    def test_buy_sell_partial_calc_and_immutability(self):
        s=snap()
        buy=estimate_taker_fill(s,"buy","4",decision_ms=s.received_ms,fee_bps="10")
        self.assertEqual((buy.filled,buy.remaining,buy.notional,buy.fee),
                         (D("3"),D("1"),D("305"),D(".305")))
        self.assertEqual(buy.net_quote_cashflow,D("-305.305"))
        self.assertIsNone(buy.market_check)
        self.assertFalse(buy.complete)
        self.assertEqual(buy.levels,((D("101"), D("1")),(D("102"),D("2"))))
        sell=estimate_taker_fill(s,"sell","4",decision_ms=s.received_ms,fee_bps="10")
        self.assertEqual((sell.filled,sell.remaining,sell.notional,sell.vwap),
                         (D(4),D(0),D(394),D("98.5")))
        self.assertEqual(sell.net_quote_cashflow,D("393.606"))
        self.assertEqual(sell,estimate_taker_fill(s,"sell","4",decision_ms=s.received_ms,fee_bps="10"))
        self.assertEqual(s.asks[0][1],D("1"))

    def test_no_future_liquidity_and_adverse_haircut(self):
        s=snap()
        for stamp in (s.received_ms-1,s.received_ms+5001):
            with self.assertRaises(DepthError):
                estimate_taker_fill(s,"buy","1",decision_ms=stamp,max_age_ms=5000)
        fill=estimate_taker_fill(s,"buy","5",decision_ms=s.received_ms,
                                 liquidity_fraction="0.5")
        self.assertEqual((fill.filled,fill.remaining,fill.notional),
                         (D("1.5"),D("3.5"),D("152.5")))
        none=estimate_taker_fill(s,"buy","1",decision_ms=s.received_ms,
                                 liquidity_fraction="0")
        self.assertEqual(none.filled,D(0));self.assertIsNone(none.vwap)

    def test_fixed_decimal_context_and_input_bounds(self):
        s=snap()
        with localcontext() as ctx:
            ctx.prec=3
            fill=estimate_taker_fill(s,"buy","3",decision_ms=s.received_ms)
        with localcontext() as ctx:
            ctx.prec=50
            self.assertEqual(fill,estimate_taker_fill(s,"buy","3",decision_ms=s.received_ms))
        for kw in ({"quantity":"0"},{"quantity":1.1},{"quantity":"Infinity"},
                   {"fee_bps":"-1"},{"fee_bps":"10000"},{"liquidity_fraction":"1.1"},
                   {"side":"maker"},{"decision_ms":True}):
            args=dict(side="buy",quantity="1",decision_ms=s.received_ms)
            args.update(kw)
            with self.subTest(kw=kw),self.assertRaises(DepthError):
                estimate_taker_fill(s,**args)


class InstrumentEstimatorTests(unittest.TestCase):
    def setUp(self):
        self.quote = snap()
        self.decision = self.quote.received_ms
        self.instrument = self.parse_instrument()

    def parse_instrument(self, symbol="BTCUSDT", *, onboard=BASE - 1000,
                         observed=None, delivery=BASE + 1000):
        row = {
            "symbol": symbol, "pair": symbol, "baseAsset": symbol.removesuffix("USDT"),
            "quoteAsset": "USDT", "marginAsset": "USDT", "contractType": "PERPETUAL",
            "status": "TRADING", "onboardDate": onboard, "deliveryDate": delivery,
            "filters": [
                {"filterType": "PRICE_FILTER", "minPrice": "0.5", "maxPrice": "150", "tickSize": "0.5"},
                {"filterType": "LOT_SIZE", "minQty": "0.2", "maxQty": "10", "stepSize": "0.2"},
                {"filterType": "MARKET_LOT_SIZE", "minQty": "0.15", "maxQty": "2.18", "stepSize": "0.10"},
                {"filterType": "MIN_NOTIONAL", "notional": "25.075"},
            ],
        }
        return parse_exchange_info(
            {"symbols": [row]}, symbol, observed_at_ms=self.decision if observed is None else observed,
        )

    def estimate(self, quantity="0.25", *, quote=None, **overrides):
        inputs = {
            "decision_ms": self.decision, "instrument": self.instrument,
            "mark_price": "100.3", "mark_observed_ms": self.decision,
        }
        inputs.update(overrides)
        return estimate_taker_fill(self.quote if quote is None else quote, "buy", quantity, **inputs)

    def test_market_grid_and_minimum_notional_boundaries(self):
        # 0.25 is valid on the MARKET grid and exactly meets MIN_NOTIONAL
        # with the off-tick mark. LOT_SIZE would reject this quantity.
        exact = self.estimate()
        self.assertTrue(exact.complete)
        self.assertEqual((exact.filled, exact.notional), (D("0.25"), D("25.25")))
        minimum = self.estimate("0.15", mark_price="170")
        self.assertEqual(minimum.filled, D("0.15"))
        for quantity, mark, expected in (
            ("0.149999", "200", "lot grid"),
            ("0.250001", "100.3", "lot grid"),
            ("0.25", "100.299999", "notional"),
            ("2.25", "100.3", "lot grid"),
        ):
            with self.subTest(quantity=quantity, mark=mark), self.assertRaisesRegex(DepthError, expected):
                self.estimate(quantity, mark_price=mark)

    def test_rounding_floors_from_minimum_without_clipping_or_raising_size(self):
        with localcontext() as ctx:
            ctx.prec = 1
            rounded = self.estimate("0.349999", round_quantity=True)
        self.assertEqual(rounded, self.estimate("0.349999", round_quantity=True))
        self.assertEqual((rounded.requested, rounded.market_check.quantity, rounded.filled,
                          rounded.remaining), (D("0.349999"), D("0.25"), D("0.25"), D("0.099999")))
        self.assertFalse(rounded.complete)
        self.assertTrue(rounded.market_check.round_quantity)
        top = self.estimate("2.18", round_quantity=True)
        self.assertEqual(top.filled, D("2.15"))
        for quantity, expected in (
            ("0.149999", "lot bounds"),
            ("2.180001", "lot bounds"),
            ("0.249999", "notional"),  # Must recheck after reducing size to 0.15.
        ):
            with self.subTest(quantity=quantity), self.assertRaisesRegex(DepthError, expected):
                self.estimate(quantity, round_quantity=True)

    def test_tick_checked_at_observed_levels_without_repricing(self):
        for quote in (
            snap(asks=[["101.1", "1"]]),
            snap(asks=[["151", "1"]]),
            snap(bids=[["98.1", "1"]]),
        ):
            with self.subTest(quote=quote), self.assertRaisesRegex(DepthError, "price grid"):
                self.estimate(quote=quote)

    def test_haircut_preserves_observed_prices_and_leaves_missing_depth_unfilled(self):
        quote = snap(asks=[["101", "0.21"], ["102", "0.19"]])
        fill = self.estimate("0.371", quote=quote, round_quantity=True,
                             liquidity_fraction="0.5", fee_bps="10")
        self.assertEqual(fill.market_check.quantity, D("0.35"))
        self.assertEqual((fill.filled, fill.remaining), (D("0.200"), D("0.171")))
        self.assertEqual(fill.levels, ((D("101"), D("0.105")), (D("102"), D("0.095"))))
        self.assertEqual((fill.notional, fill.vwap, fill.fee, fill.net_quote_cashflow),
                         (D("20.295"), D("101.475"), D("0.020295"), D("-20.315295")))
        none = self.estimate(quote=quote, liquidity_fraction="0")
        self.assertEqual((none.filled, none.remaining, none.levels, none.vwap),
                         (D("0"), D("0.25"), (), None))

    def test_provenance_records_both_inputs_and_instrument_version(self):
        fill = self.estimate()
        checked = fill.market_check
        self.assertEqual((fill.provenance, fill.update_id, fill.received_ms),
                         ("submitted", self.quote.update_id, self.quote.received_ms))
        self.assertEqual((checked.mark_price, checked.mark_observed_ms), (D("100.3"), self.decision))
        self.assertEqual(checked.instrument.provenance, "supplied_payload")
        self.assertEqual(checked.instrument.observed_at_ms, self.decision)
        instrument_record = checked.instrument.to_dict()
        self.assertEqual(instrument_record["identity_version"], self.instrument.identity.identity_version)
        self.assertEqual(instrument_record["rules_version"], self.instrument.rules_version)
        public = replace(self.instrument, provenance="public_get")
        self.assertEqual(self.estimate(instrument=public).market_check.instrument.provenance, "public_get")
        with self.assertRaises(FrozenInstanceError):
            checked.quantity = D("1")

    def test_reject_inconsistent_metadata_or_unobserved_marks(self):
        for inputs, expected in (
            ({"instrument": {}}, "immutable instrument"),
            ({"instrument": self.parse_instrument("ETHUSDT")}, "symbol mismatch"),
            ({"instrument": self.parse_instrument(observed=self.decision + 1)}, "future"),
            ({"instrument": self.parse_instrument(observed=BASE, delivery=self.decision)}, "lifecycle"),
            ({"instrument": self.parse_instrument(onboard=self.decision)}, "depth predates"),
            ({"mark_observed_ms": self.decision + 1}, "mark is stale"),
            ({"mark_observed_ms": self.decision - 7, "max_age_ms": 6}, "mark is stale"),
            ({"mark_observed_ms": BASE - 1001}, "predates listing"),
            ({"mark_observed_ms": None}, "invalid UTC epoch"),
            ({"mark_price": None}, "fixed-point decimal"),
            ({"round_quantity": 1}, "must be boolean"),
            ({"instrument": None}, "require instrument"),
            ({"instrument": None, "mark_price": None, "mark_observed_ms": None,
              "round_quantity": True}, "require instrument"),
        ):
            with self.subTest(inputs=inputs), self.assertRaisesRegex(DepthError, expected):
                self.estimate(**inputs)


class CaptureTapeTests(unittest.TestCase):
    def test_readonly_capture_exact_url_and_timestamp(self):
        raw={"lastUpdateId":100,"E":BASE,"T":BASE,
             "bids":[["99","1"]],"asks":[["101","1"]]}
        with patch("tradebot.orderbook._get_json",return_value=raw) as get, \
                patch("tradebot.orderbook._now_ms",return_value=BASE+100):
            s=capture_depth_snapshot("btcusdt",limit=50)
        get.assert_called_once_with("https://fapi.binance.com/fapi/v1/depth?symbol=BTCUSDT&limit=50",10.0)
        self.assertEqual(s.provenance,"public-rest")
        self.assertEqual(s.received_ms,BASE+100)
        with patch("tradebot.orderbook._get_json",return_value=raw), \
                patch("tradebot.orderbook._now_ms",return_value=BASE+6000):
            with self.assertRaises(DepthError):capture_depth_snapshot()

    def test_capture_validation_no_network(self):
        for kw in ({"symbol":"https://bad.example"},{"limit":1},{"timeout":True},
                   {"max_age_ms":0}):
            with self.subTest(kw=kw),patch("tradebot.orderbook._get_json") as get:
                with self.assertRaises(DepthError):capture_depth_snapshot(**kw)
                get.assert_not_called()

    def test_tape_roundtrip_chronology_and_reconnect(self):
        tape=DepthRecorder()
        records=[event(90,95,89,BASE+10),snap(),
                 event(96,101,95,BASE+120),StreamReset("BTCUSDT",BASE+130),
                 snap(200,BASE+160),event(200,201,199,BASE+170)]
        for record in records:tape.append(record)
        with TemporaryDirectory() as d:
            p=Path(d)/"depth.jsonl"
            tape.save(p)
            loaded=load_tape(p)
            self.assertEqual(loaded,tuple(records))
            book=BookReconciler("BTCUSDT")
            for record in loaded:book.accept(record)
            self.assertEqual(book.quote(BASE+170).update_id,201)
            with p.open("ab") as fp:fp.write(b'{"kind":"bad"}\n')
            with self.assertRaises(DepthError):load_tape(p)

    def test_tape_size_count_and_time_bounds(self):
        tape=DepthRecorder(max_records=1)
        tape.append(snap())
        with self.assertRaises(DepthError):tape.append(event(100,101,99,BASE+110))
        with TemporaryDirectory() as d:
            with self.assertRaises(DepthError):tape.save(Path(d)/"partial.jsonl")
        tape=DepthRecorder(max_bytes=200)
        with self.assertRaises(DepthError):tape.append(snap())
        tape=DepthRecorder()
        tape.append(snap())
        with self.assertRaises(DepthError):tape.append(event(100,101,99,BASE+99))

class ExtraAdversarialTests(unittest.TestCase):
    def test_same_id_bridge_is_allowed_if_idempotent_not_if_conflicting(self):
        book=BookReconciler("BTCUSDT")
        book.accept(snap())
        book.accept(event(98,100,97,BASE+120,bids=[("99","2"),("90","0")]))
        self.assertEqual(book.quote(BASE+120).update_id,100)
        book=BookReconciler("BTCUSDT")
        book.accept(snap())
        with self.assertRaises(DepthError):
            book.accept(event(98,100,97,BASE+120,bids=[("99","4")]))

    def test_valid_old_event_cannot_bridge_stale_snapshot_receipt(self):
        book=BookReconciler("BTCUSDT",max_age_ms=50)
        book.accept(event(96,103,95,BASE+20))
        with self.assertRaises(DepthError):book.accept(snap())
        self.assertEqual(book.state,"fault")

    def test_buffer_level_and_known_book_level_caps(self):
        book=BookReconciler("BTCUSDT",max_buffer_levels=1)
        with self.assertRaises(DepthError):
            book.accept(event(96,103,95,BASE+20,bids=[("99","2"),("98","4")]))
        book=BookReconciler("BTCUSDT",max_levels=2)
        book.accept(snap())
        with self.assertRaises(DepthError):
            book.accept(event(100,101,99,BASE+120,bids=[("99.5","1")]))
        self.assertEqual(book.state,"fault")

    def test_wire_combined_stream_and_invalid_paths(self):
        raw={"e":"depthUpdate","s":"BTCUSDT","E":BASE+115,"T":BASE+114,
             "U":100,"u":102,"pu":99,"b":[["99","0"]],"a":[]}
        valid=parse_depth_diff({"stream":"btcusdt@depth@100ms","data":raw},BASE+120)
        self.assertEqual(valid.bids,((D(99),D(0)),))
        with self.assertRaises(DepthError):
            parse_depth_diff({"stream":"ethusdt@depth","data":raw},BASE+120)

    def test_returned_quote_is_immutable_and_does_not_change_with_new_diff(self):
        book=BookReconciler("BTCUSDT")
        book.accept(snap())
        book.accept(event(100,101,99,BASE+120))
        old=book.quote(BASE+120)
        book.accept(event(102,104,101,BASE+130,asks=[("101","3")]))
        self.assertEqual(old.asks[0][1],D(1))
        self.assertEqual(book.quote(BASE+130).asks[0][1],D(3))
