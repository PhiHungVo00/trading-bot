"""Depth replay must never turn missing or future liquidity into a fill."""
from decimal import Decimal, localcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tradebot.orderbook import (
    BookReconciler, DepthDiff, DepthError, DepthRecorder, StreamReset,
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
