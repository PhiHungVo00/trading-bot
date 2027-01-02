"""Offline receipt-time checks. No credentials, book prices, network or clock changes."""
import io
import json
from contextlib import redirect_stdout
from unittest import TestCase
from unittest.mock import MagicMock, patch
from email.message import Message

from tradebot import toobit_public as t

NOW = 1_800_000_000_000


class ReceiptClockTests(TestCase):
    def _cli(self, event, *, elapsed=150, utc_step=0, jitter_ns=0):
        start = (0, NOW, 0)
        ns = elapsed * 1_000_000
        end = (ns, NOW+elapsed+utc_step, ns+jitter_ns)
        response = MagicMock()
        response.__enter__.return_value = response
        response.geturl.return_value = t._HOST+t._DEPTH
        response.status = 200
        response.headers = Message()
        response.headers["Content-Type"] = "application/json"
        response.read1.side_effect = [json.dumps({"t":event,"b":[["1","1"]],
                                                    "a":[["2","1"]]}).encode(), b""]
        with patch.object(t, "_require_direct", return_value=None), \
             patch.object(t, "_stamp", side_effect=[start, end]), \
             patch("urllib.request.OpenerDirector.open", return_value=response) as transport, \
             redirect_stdout(io.StringIO()) as out:
            rc = t.main(["depth", "--public"])
        self.assertEqual(transport.call_count, 1)  # no clock fetch or retry
        return rc, json.loads(out.getvalue())

    def test_stamp_brackets_utc_read_with_monotonic_ticks(self):
        with patch.object(t.time, "monotonic_ns", side_effect=[9_000, 9_011]), \
             patch.object(t, "_now", return_value=NOW):
            self.assertEqual(t._stamp(), (9_000, NOW, 9_011))

    def test_single_book_negative_169_never_infers_venue_offset(self):
        rc, result = self._cli(NOW+319)
        self.assertEqual((rc, result), (2, {"status":"unavailable",
            "reason":"future book relative to local UTC; clock offset unverified"}))

    def test_rtt_cannot_turn_future_into_current(self):
        # Even a plausible half-RTT correction (-169 ms at 900 ms RTT) is not evidence.
        for rtt in (8, 900, 4_000):
            with self.subTest(rtt=rtt):
                rc, result = self._cli(NOW+rtt+169, elapsed=rtt)
                self.assertEqual(rc, 2)
                self.assertIn("clock offset unverified", result["reason"])

    def test_both_edges_require_entire_interval_to_be_fresh(self):
        for age, expected in [(-1, "uncertain book freshness"), (0,"uncertain book freshness"),
                              (1,None), (14_999,None), (15_000,"uncertain book freshness"),
                              (15_001,"uncertain book freshness"), (15_002,"stale book")]:
            with self.subTest(age=age):
                rc, result = self._cli(NOW+150-age)
                self.assertEqual(rc, 0 if expected is None else 2)
                self.assertEqual(result.get("reason"), expected)

    def test_local_steps_uncertain_sampling_and_deadline_stop(self):
        for step in (-500, 500):
            rc, result = self._cli(NOW, utc_step=step)
            self.assertEqual((rc,result["reason"]), (2,"local UTC changed during request"))
        rc, result = self._cli(NOW, jitter_ns=5_000_001)
        self.assertEqual((rc,result["reason"]), (2,"uncertain local clock sample"))
        for rtt in (-1, 5_000):
            rc, result = self._cli(NOW, elapsed=rtt)
            self.assertEqual((rc,result["reason"]), (2,"unreliable local receipt clock"))

    def test_no_time_api_or_offsets_can_be_supplied_to_transport(self):
        feed = t.PublicFeed(enabled=True)
        with patch.object(feed._opener, "open") as transport, self.assertRaises(t.Unavailable):
            feed._get("/api/v1/time")
        transport.assert_not_called()

    def test_uncertain_rtt_not_assumed_symmetric(self):
        # Neither endpoint stamp is instantaneous; floor lower, ceil upper.
        self.assertEqual(t._receipt_bounds((0,NOW,1_000_000),
                         (151_000_123,NOW+151,152_000_222)), (NOW+149,NOW+154))

class DirectPolicyTests(TestCase):
    def test_disabled_feed_never_discovers_proxy_or_opens_transport(self):
        with patch("urllib.request.getproxies", side_effect=AssertionError), \
             patch.object(t, "_require_direct", side_effect=AssertionError), \
             patch("urllib.request.OpenerDirector.open") as opened:
            with self.assertRaisesRegex(t.Unavailable, "opt-in"):
                t.PublicFeed().depth()
        opened.assert_not_called()

    def test_env_proxy_names_block_even_for_local_bypass_and_empty_value(self):
        for key in ("HTTPS_PROXY", "All_PrOxY", "socks_proxy", "http_proxy"):
            with self.subTest(key=key), patch.dict(t.os.environ,
                    {"NO_PROXY":"*",key:"fixture-secret" if key != "http_proxy" else ""},clear=True), \
                 patch("urllib.request.OpenerDirector.open") as opened:
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(t.main(["depth","--public"]),2)
                self.assertEqual(json.loads(out.getvalue()),{"status":"unavailable",
                                 "reason":"proxy policy prevents a direct request"})
                opened.assert_not_called()

    def test_no_attempt_on_windows_unknown_macos_or_linux_desktop(self):
        for platform, desktop, direct in [("win32",{},False),("win32",{},OSError("secret")),
                    ("darwin",{},None),("linux",{"XDG_CURRENT_DESKTOP":"x"},None)]:
            feed = t.PublicFeed(enabled=True)
            with self.subTest(platform=platform),patch.object(t.sys, "platform",platform), \
                 patch.dict(t.os.environ,desktop,clear=True), \
                 patch.object(t, "_windows_direct", return_value=direct, side_effect=(
                       direct if isinstance(direct,Exception) else None)), \
                 patch("urllib.request.OpenerDirector.open") as opened:
                with self.assertRaisesRegex(t.Unavailable, "^direct network policy unverified$"):
                    feed.depth()
                opened.assert_not_called()

    def test_supported_windows_and_headless_linux(self):
        for platform in ("win32","linux"):
            with patch.dict(t.os.environ,{},clear=True),patch.object(t.sys,"platform",platform), \
                 patch.object(t,"_windows_direct", return_value=True):
                self.assertIsNone(t._require_direct())

    def test_native_policy_reads_flags_only_and_frees_owned_memory(self):
        import ctypes as ct

        for auto,pac,proxy,machine_access,machine_proxy,first_ok,second_ok,expected in [
            (0,0,0,1,0,1,1,True), (1,0,0,1,0,1,1,False), (0,1,0,1,0,1,1,False),
            (0,0,2,1,0,1,1,False), (0,0,0,3,0,1,1,False), (0,0,0,1,3,1,1,False),
            (0,0,0,1,0,0,1,False),(0,0,0,1,0,1,0,False)]:
            dll, kernel = MagicMock(), MagicMock()
            def user(ptr):
                result=ptr._obj
                result.auto,result.pac,result.proxy,result.bypass=auto,pac,proxy,4
                return first_ok
            def machine(ptr):
                result=ptr._obj
                result.access,result.proxy,result.bypass=machine_access,machine_proxy,5
                return second_ok
            dll.WinHttpGetIEProxyConfigForCurrentUser.side_effect=user
            dll.WinHttpGetDefaultProxyConfiguration.side_effect=machine
            with self.subTest(auto=auto,pac=pac,proxy=proxy), \
                 patch.object(ct,"WinDLL",side_effect=[dll,kernel],create=True):
                self.assertEqual(t._windows_direct(),expected)
                self.assertEqual([c.args[0] for c in kernel.GlobalFree.call_args_list],
                    [p for p in (pac,proxy,4,machine_proxy if first_ok else 0,5 if first_ok else 0) if p])
