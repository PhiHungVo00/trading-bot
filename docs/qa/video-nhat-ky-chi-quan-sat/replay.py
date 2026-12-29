"""Offline QA wrapper for PR 95. Never starts a live collector or contacts a venue.
Requires the exact PR-95 source and tests on PYTHONPATH.
"""
import contextlib
import io
import json
import socket
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from tradebot import forward_l1 as journal, toobit_forward as bridge, toobit_public as provider
sys.path.insert(0, str(Path.cwd() / "tests"))
from test_toobit_forward import Clock
from test_toobit_receipt_policy import ReceiptClockTests, NOW

def denied(*args, **kwargs):
    raise AssertionError("network disabled in this recording")

def main():
    with patch.object(socket.socket, "connect", denied), patch.object(socket, "getaddrinfo", denied):
        if sys.argv[1:] == ["clock"]:
            # The actual adapter CLI; the test harness supplies a canned HTTP response.
            rc, payload = ReceiptClockTests()._cli(NOW + 319, elapsed=150)
            assert rc == 2
            print("status:", payload["status"])
            print("reason:", payload["reason"])
            print("exit code:", rc)
            return
        if sys.argv[1:] != ["journal"]:
            raise SystemExit("replay.py [clock|journal]")
        clock = Clock()
        origin = bridge.record
        def canned(feed, path):
            assert feed._enabled and path == provider._DEPTH
            return {"t":clock.now()-41, "b":[["1","1"]], "a":[["2","1"]]}, clock.now()
        def controlled(*args, **kwargs):
            return origin(*args, **kwargs, clock=clock.now, monotonic=clock.monotonic, sleep=clock.wait)
        with tempfile.TemporaryDirectory() as private:
            path = Path(private)/"synthetic.sqlite"
            with patch.object(provider.PublicFeed,"_get",canned), patch.object(bridge,"record",controlled), contextlib.redirect_stdout(io.StringIO()) as capture:
                rc = bridge.main([str(path),"--public","--slots","3","--cadence","5"])
            summary=json.loads(capture.getvalue())
            history=journal.session(path,"history",clock=clock.now)
            assert rc==0 and len(history)==3
            print("mode:",summary["mode"])
            for k in ("observed_slots","missing_slots","paper_roundtrips","venue_orders","win_rate"):
                print(k+":",json.dumps(summary[k]))
            assert all(row["action"]=="observe-only" for row in history)
            print("journal rows:", len(history))
            print("two clocks per row:",all("received_ms" in row["book"] and "event_ms" in row["book"] for row in history))
if __name__=="__main__": main()
