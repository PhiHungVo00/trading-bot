"""Bounded, foreground Toobit depth recorder. Never submits any kind of order."""
import argparse
import json
import os
import sqlite3
import time

from . import forward_l1 as journal
from .toobit_public import Book, PublicFeed, Unavailable

IDENTITY = dict(venue="toobit", market="linear-perpetual", symbol="BTC-SWAP-USDT",
                provenance="toobit-public-rest", size_unit="native-unknown")


def options(slots, cadence):
    journal.integer(slots, 3, 60)
    journal.integer(cadence, 5, 60)
    if slots * cadence > 900:
        raise ValueError("observation window exceeds 15 minutes")


def safe_summary(result, reason, observed):
    s = result["state"]
    return dict(mode="observation-only", stop_reason=reason, phase=s["phase"],
                receipt_sha256=result["receipt_sha256"], accounted_slots=s["next"],
                observed_slots=observed, missing_slots=s["next"] - observed,
                paper_roundtrips=s["roundtrips"], win_rate=result["observed_win_rate"][0],
                venue_orders=result["venue_orders"])


def record(path, *, public=False, slots=3, cadence=10, clock=journal.time_ms,
           monotonic=time.monotonic, sleep=time.sleep):
    """Caller must opt in. Always creates a fresh private journal; never resumes/replays."""
    if public is not True:
        raise ValueError("pass --public to allow public market-data requests")
    options(slots, cadence)
    # Do not overwrite or attach to an existing experiment, symlink, or trade ledger.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    start_wall, start_mono = clock(), monotonic()
    start = start_wall + 2000
    def run(action, data=None):
        return journal.session(path, action, data, clock=clock)
    run("register", {**IDENTITY, "start_ms": start, "slots": slots,
                     "cadence_ms": cadence * 1000, "max_age_ms": min(15000, cadence * 1000),
                     "latency_ms": 500, "hold_slots": 1, "threshold_bps": 25,
                     "fee_bps": 10, "slip_bps": 5})
    result = run("start")
    reason = "window-complete"
    try:
        feed = PublicFeed(enabled=True)
        next_request = start_mono
        for i in range(slots):
            if i < result["state"]["next"]:
                continue
            slot_start = start + i * cadence * 1000
            target = start_mono + (slot_start - start_wall) / 1000 + cadence / 2
            # A late poll never creates a burst: skipped slots remain missing.
            target = max(target, next_request)
            now_mono = monotonic()
            if now_mono < target:
                sleep(target - now_mono)
            wall = clock()
            if abs((wall - start_wall) - (monotonic() - start_mono)*1000) > 1000:
                reason = "local-clock-discontinuity"
                break
            if wall >= slot_start + cadence * 1000:
                continue
            next_request = monotonic() + 5.001
            try:
                book = feed.depth()
            except Unavailable:
                # Denials, rate limits and malformed/future data never trigger a retry or fallback.
                result = run("observe")
                reason = "provider-unavailable"
                break
            if (type(book) is not Book or book.venue != IDENTITY["venue"]
                    or book.market != IDENTITY["market"] or book.symbol != IDENTITY["symbol"]
                    or book.provenance != IDENTITY["provenance"]
                    or book.size_unit != "native-depth-quantity-unverified"):
                result = run("observe")
                reason = "unrecognized-source"
                break
            # Real event/receipt times preserved verbatim; never stamp or fill a missing quote.
            arrived_in_slot = slot_start <= clock() < slot_start + cadence * 1000
            result = run("observe", journal.book_input(book) if arrived_in_slot else None)
            if result["state"]["phase"] != "running":
                break
    except KeyboardInterrupt:
        reason = "operator-stop"
    finally:
        if result["state"]["phase"] == "running":
            result = run("stop")
    observed = sum(row["action"] == "observe-only" for row in run("history"))
    return safe_summary(result, reason, observed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", help="new local SQLite path; keep private")
    parser.add_argument("--public", action="store_true", help="opt in to up to one fixed GET per slot")
    parser.add_argument("--slots", type=int, default=3)
    parser.add_argument("--cadence", type=int, default=10, help="seconds, 5 through 60")
    a = parser.parse_args(argv)
    try:
        result = record(a.journal, public=a.public, slots=a.slots, cadence=a.cadence)
    except FileExistsError:
        parser.exit(2, "collector: choose a new journal path\n")
    except (OSError, sqlite3.Error):
        parser.exit(2, "collector: local journal unavailable\n")
    except ValueError as e:
        parser.exit(2, f"collector: {e}\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["stop_reason"] == "window-complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
