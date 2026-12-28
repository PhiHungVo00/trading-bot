"""Poll a public closed-bar feed into a local-only perpetual futures paper ledger."""
from __future__ import annotations

import math
from pathlib import Path
import sys
import time

from .data import INTERVALS

_GOOD = {"warming", "updated", "unchanged"}
_WAIT = {"backoff", "stale", "error"}
_BLOCKED = {"gap", "revision", "blocked"}


def _ledger_arg(p):
    p.add_argument("--db", type=Path, default=Path("run/futures-watch.sqlite"),
                   help="one local simulated account per symbol, interval, strategy and risk configuration")
    p.add_argument("--json", action="store_true", help="JSON lines for watch; full ledger for status")


def register(modes, add_model_options):
    p = modes.add_parser("watch", help="forward-only paper experiment with closed public perpetual candles")
    _ledger_arg(p)
    add_model_options(p, default_strategy="cash")
    p.add_argument("--symbol", default="BTCUSDT")
    p.add_argument("--interval", choices=tuple(i for i in INTERVALS if i != "1s"), default="1m")
    p.add_argument("--limit", type=int, default=240, help="rolling history/overlap, 2–5000 closed bars")
    p.add_argument("--every", type=float, default=15, help="seconds between poll attempts, minimum 5")
    p.add_argument("--cycles", type=int, default=0, help="0 = continue until Ctrl+C; counts attempts, not fills")
    for command, help_text in (("status", "read the full existing local futures ledger"),
                               ("halt", "schedule a simulated flatten and block new positions"),
                               ("resume", "permit future simulated signals, but not override a risk halt")):
        _ledger_arg(modes.add_parser(command, help=help_text))


def _public_label(result):
    # There is no venue account and no request capable of submitting an order.
    return {**result, "money": "simulated", "exchange_orders": False}


def _emit(emit, payload, machine):
    emit(_public_label(payload), machine)
    sys.stdout.flush()


def _watch(a, emit, *, configured_model=None):
    from .futures_cli import model
    from .futures_feed import ClosedBarFeed
    from .futures_paper import LedgerInputError, run_futures_paper

    # All configuration validation must precede the first public network call.
    if not math.isfinite(a.every) or a.every < 5 or a.cycles < 0:
        raise ValueError("--every must be finite and >= 5 seconds; --cycles must be >= 0")
    if not 2 <= a.limit <= 5000:
        raise ValueError("--limit must be 2–5000 closed bars")
    target, config, strategy_id = model(a) if configured_model is None else configured_model
    feed = ClosedBarFeed(a.symbol, a.interval, lookback=a.limit)
    attempts = 0
    last_status = None
    while not a.cycles or attempts < a.cycles:
        poll = feed.poll()
        attempts += 1
        last_status = poll.status
        meta = {"mode": "futures-paper-watch", "data_source": "public_perpetual_closed_bars",
                "symbol": a.symbol.upper(), "interval": a.interval, "strategy": a.strategy,
                "ledger": str(a.db), "attempt": attempts, "feed_status": last_status,
                "observed_at": poll.observed_at.isoformat(),
                "last_good_end": poll.last_good_end.isoformat() if poll.last_good_end else None,
                "new_feed_bars": len(poll.new_open_times), "failure_count": poll.failure_count,
                "retry_in": poll.retry_in, "detail": poll.detail, "ledger_validated": False,
                "ledger_updated": False}
        if last_status in _GOOD:
            if poll.dataset is None:
                raise RuntimeError("healthy feed returned no validated dataset")
            a.db.parent.mkdir(parents=True, exist_ok=True)
            try:
                state = run_futures_paper(poll.dataset, target, a.db, config=config,
                                          strategy_id=strategy_id, as_of=poll.observed_at,
                                          require_overlap=True)
            except LedgerInputError as exc:
                _emit(emit, {**meta, "ledger_rejection": exc.status, "detail": str(exc)}, a.json)
                raise
            # Avoid rewriting the complete account history on every poll. It is
            # still returned by `status --json`, including all fills and marks.
            summary = {k: v for k, v in state.items() if k not in ("trades", "equity_curve")}
            _emit(emit, {**summary, **meta, "ledger_validated": True,
                         "ledger_updated": bool(state["processed_bars"])}, a.json)
        else:
            # Never pass an absent, stale, or revised sample to the engine.
            _emit(emit, meta, a.json)
            if last_status in _BLOCKED:
                raise RuntimeError(f"feed {last_status}: paper ledger untouched on this attempt; investigate before restart")
            if last_status not in _WAIT:
                raise RuntimeError("unknown feed status; refusing to advance paper ledger")
        if a.cycles and attempts >= a.cycles:
            break
        if not math.isfinite(poll.retry_in) or poll.retry_in < 0:
            raise RuntimeError("invalid feed retry delay")
        # No tight polling loop on failures or when a bar is unchanged.
        time.sleep(max(a.every, poll.retry_in))
    if last_status not in _GOOD:
        raise RuntimeError("bounded run ended without a fresh validated feed on its last attempt")


def execute(a, emit):
    if a.futures_mode == "watch":
        return _watch(a, emit)
    from .futures_paper import futures_paper_status, set_futures_paper_halt
    if a.futures_mode == "status":
        state = futures_paper_status(a.db)
    elif a.futures_mode in ("halt", "resume"):
        state = set_futures_paper_halt(a.db, a.futures_mode == "halt")
    else:
        raise ValueError("unknown futures paper mode")
    _emit(emit, state, a.json)
