"""Offline, long-only paper replay. No broker, credentials, or real orders.

The SQLite database is one account for one strategy configuration and symbol.
Completed bars are committed individually, with their optional fill and next
signal in the same transaction. Replaying an overlap is safe; later corrections
to already-observed candles require a fresh database.
"""
from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Iterable
from contextlib import closing, contextmanager
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .backtest import BacktestConfig, simulate_fill
from .models import Candle, finite_number

_APP_ID = 0x54504231  # TPB1; refuse to open unrelated databases.
_SCHEMA = (
    """CREATE TABLE paper_account(
        id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL,
        manual_stop INTEGER NOT NULL DEFAULT 0,
        canceled_through TEXT NOT NULL DEFAULT '', cadence REAL,
        activation_ts TEXT, warmup_bars INTEGER NOT NULL DEFAULT 0,
        activated INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE paper_bars(
        ts TEXT PRIMARY KEY, open REAL NOT NULL, high REAL NOT NULL,
        low REAL NOT NULL, close REAL NOT NULL, volume REAL NOT NULL,
        signal INTEGER NOT NULL CHECK(signal IN(-1,0,1)), cash REAL NOT NULL,
        quantity REAL NOT NULL, equity REAL NOT NULL, peak REAL NOT NULL,
        max_dd REAL NOT NULL
    )""",
    """CREATE TABLE paper_fills(
        ts TEXT PRIMARY KEY REFERENCES paper_bars(ts), signal_ts TEXT NOT NULL
        REFERENCES paper_bars(ts), side TEXT NOT NULL CHECK(side IN('buy','sell')),
        price REAL NOT NULL, quantity REAL NOT NULL, fee REAL NOT NULL, cash_after REAL NOT NULL
    )""",
)
_FORWARD_RECEIPTS = """CREATE TABLE paper_forward_receipts(
    ts TEXT PRIMARY KEY REFERENCES paper_bars(ts), received_at TEXT NOT NULL,
    eligible_open TEXT, pending INTEGER NOT NULL CHECK(pending IN(-1,0,1)),
    CHECK(eligible_open IS NOT NULL OR pending=0),
    CHECK(eligible_open IS NULL OR eligible_open>=received_at)
)"""


def _stamp(when: datetime) -> str:
    # Fixed-format UTC normalized by Candle; text comparison matches temporal order.
    return when.isoformat(timespec="microseconds")


def _existing_connection(path):
    # mode=rw: querying an unknown path must never create an empty file.
    if dbname := str(path):
        if dbname != ":memory:":
            return sqlite3.connect(Path(dbname).resolve().as_uri() + "?mode=rw",
                                   uri=True, timeout=15, isolation_level=None)
    raise ValueError("status and switches require an existing on-disk paper database")


def _setup(conn):
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")


@contextmanager
def _tx(conn, *, write=True):
    conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def _check_schema(conn):
    if (conn.execute("PRAGMA application_id").fetchone()[0] != _APP_ID or
            conn.execute("PRAGMA user_version").fetchone()[0] not in (1, 2)):
        raise ValueError("not a supported paper trading database")


def _init(conn, config, *, forward=False):
    with _tx(conn):
        if conn.execute("PRAGMA application_id").fetchone()[0] == 0:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
                raise ValueError("refusing to modify an unrelated SQLite database")
            for sql in _SCHEMA:
                conn.execute(sql)
            conn.execute(f"PRAGMA application_id={_APP_ID:d}")
            if forward:
                conn.execute("ALTER TABLE paper_account ADD COLUMN last_receipt TEXT")
                conn.execute("ALTER TABLE paper_account ADD COLUMN manual_intervention_at TEXT")
                conn.execute(_FORWARD_RECEIPTS)
                conn.execute("CREATE INDEX paper_forward_eligible ON paper_forward_receipts(eligible_open,ts)")
            conn.execute(f"PRAGMA user_version={2 if forward else 1:d}")
            conn.execute("INSERT INTO paper_account(id, config) VALUES(1, ?)", (config,))
        _check_schema(conn)
        if conn.execute("SELECT config FROM paper_account WHERE id=1").fetchone()[0] != config:
            raise ValueError("different symbol, strategy or risk configuration; use a new paper database")
        if forward and conn.execute("PRAGMA user_version").fetchone()[0] != 2:
            raise ValueError("legacy forward ledger has no receipt timestamps; preserve it and use a new paper database")


def _missing_receipt(conn):
    return conn.execute("SELECT 1 FROM paper_bars b LEFT JOIN paper_forward_receipts r "
                        "ON b.ts=r.ts WHERE r.ts IS NULL LIMIT 1").fetchone() is not None


def _receipt_check(conn, as_of, *, scan=True):
    state = conn.execute("SELECT activation_ts,last_receipt FROM paper_account").fetchone()
    if state["activation_ts"] is not None and state["last_receipt"] is None:
        raise ValueError("missing forward receipt clock; preserve ledger and use a new paper database")
    if state["last_receipt"] is not None and _stamp(as_of) < state["last_receipt"]:
        raise ValueError("poll receipt precedes previous receipt")
    if scan and _missing_receipt(conn):
        raise ValueError("missing forward candle receipt; preserve ledger and use a new paper database")


def _record_receipt(conn, bar, as_of, delta, pending=0, *, actionable=False):
    # Exact boundary is an explicit zero simulated latency assumption. A delayed
    # receipt waits for the next cadence open, not an already-past bar's open.
    eligible = None
    # A neutral signal is an event no-op, not a replacement/cancellation.
    # Only actual nonzero intents contend for a given scheduled open.
    if actionable and pending != 0:
        close = bar.timestamp + delta
        steps, rest = divmod(as_of - close, delta)
        eligible = _stamp(close + delta * (steps + bool(rest)))
    conn.execute("INSERT INTO paper_forward_receipts VALUES(?,?,?,?)",
                 (_stamp(bar.timestamp), _stamp(as_of), eligible, pending))
    conn.execute("UPDATE paper_account SET last_receipt=? WHERE id=1", (_stamp(as_of),))


def _strategy_key(strategy, explicit):
    if explicit is not None:
        if not isinstance(explicit, str) or not explicit.strip():
            raise ValueError("strategy_id must be a nonempty string")
        return explicit
    target = strategy if hasattr(strategy, "__qualname__") else type(strategy)
    # Registry strategies are stateless dataclasses: include their parameter values.
    # Functions, closures, or mutable private state are not serializable. A caller
    # using a custom strategy must provide a stable, versioned strategy_id when
    # behavior can change without the strategy name changing.
    params = asdict(strategy) if is_dataclass(strategy) and not isinstance(strategy, type) else {}
    return {"name": f"{target.__module__}.{target.__qualname__}", "params": params}


def _values(bar):
    return bar.open, bar.high, bar.low, bar.close, bar.volume


def _valid_signal(fn, history):
    sig = fn(history)
    if type(sig) is not int or sig not in (-1, 0, 1):
        raise ValueError("signal must be an integer: -1, 0 or 1")
    return sig


def _risk_locked(cfg, drawdown):
    return cfg["max_drawdown"] is not None and drawdown >= cfg["max_drawdown"]


def _returns(equity, initial):
    fraction = finite_number("total return", equity / initial - 1)
    return fraction, finite_number("percent return", 100 * fraction)


def _status(conn, processed=0, skipped=0):
    with _tx(conn, write=False):
        state = conn.execute("SELECT * FROM paper_account WHERE id=1").fetchone()
        cfg = json.loads(state["config"])
        last = conn.execute("SELECT * FROM paper_bars ORDER BY ts DESC LIMIT 1").fetchone()
        equity = last["equity"] if last else cfg["initial_cash"]
        dd = last["max_dd"] if last else 0.0
        marks = [{"timestamp": r[0], "equity": r[1]} for r in
                 conn.execute("SELECT ts, equity FROM paper_bars ORDER BY ts")]
        fills = [dict(row) for row in conn.execute(
            "SELECT ts AS timestamp, signal_ts AS signal_timestamp, side, price, quantity, "
            "fee, cash_after FROM paper_fills ORDER BY ts")]
        total_return, return_pct = _returns(equity, cfg["initial_cash"])
        risk_locked = _risk_locked(cfg, dd)
        receipt_metadata = {}
        if cfg["forward_only"]:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            receipt_metadata = {"forward_receipt_model": "legacy_unverified",
                                "forward_evidence_status": "legacy_unverified"}
            if version == 2:
                incomplete = (_missing_receipt(conn) or
                              (state["activation_ts"] is not None and state["last_receipt"] is None))
                evidence_status = ("receipt_incomplete" if incomplete else
                                   "manual_intervention_unqualified" if state["manual_intervention_at"] is not None else
                                   "operational_simulation_only")
                receipt_metadata = {"forward_receipt_model": ("receipt_incomplete" if incomplete else "scheduled_open"),
                                    "forward_evidence_status": evidence_status,
                                    "manual_intervention_at": state["manual_intervention_at"],
                                    "last_receipt": state["last_receipt"]}
                for trade in fills:
                    row = conn.execute("SELECT received_at FROM paper_forward_receipts "
                                       "WHERE ts=?", (trade["signal_timestamp"],)).fetchone()
                    trade["signal_received_at"] = row["received_at"] if row else None
        return {**receipt_metadata, "mode": "paper", "symbol": cfg["symbol"], "strategy": cfg["strategy"],
                "interval_seconds": state["cadence"] or cfg["interval_seconds"],
                "forward_only": cfg["forward_only"], "activation_time": state["activation_ts"],
                "warmup_bars": state["warmup_bars"],
                "initial_cash": cfg["initial_cash"], "cash": last["cash"] if last else equity,
                "quantity": last["quantity"] if last else 0.0, "final_equity": equity,
                "total_return": total_return, "return_pct": return_pct,
                "max_drawdown": dd, "max_drawdown_pct": 100 * dd,
                "total_fees": math.fsum(t["fee"] for t in fills),
                "closed_trades": sum(t["side"] == "sell" for t in fills),
                "trades": fills, "trade_count": len(fills), "equity_curve": marks,
                "last_timestamp": last["ts"] if last else None, "total_bars": len(marks),
                "processed_bars": processed, "skipped_bars": skipped,
                "kill_switch": bool(state["manual_stop"]), "risk_halted": risk_locked,
                "halted": bool(state["manual_stop"] or risk_locked)}


def run_paper(candles: Iterable[Candle], strategy, db_path, *, initial_cash=10_000.0,
              fee_bps=10.0, slippage_bps=5.0, allocation=0.25, symbol="DEMO",
              strategy_id=None, max_drawdown=None, min_notional=0.0, interval_seconds=None,
              warmup=False, as_of=None) -> dict:
    """Advance an account on closed historical bars (never real money).

    Present each batch oldest first. Existing identical bars are skipped, stale
    inserts and changed bars rejected. An interrupted batch retains its completed
    prefix. The signal function is a pure function of historical bars through the
    current close; future bars are never supplied. Optional max_drawdown is a
    fraction of peak equity: breaching it at a close permanently stops new entries
    and attempts to sell any remaining long at the next executable open. Manual
    stop blocks entries but leaves an existing long and its strategy exits intact.
    Neither mechanism guarantees a maximum loss. For continuous fixed-cadence
    feeds, pass interval_seconds to reject missing bars before filling a pending
    signal. Otherwise the first two bars set the expected cadence; a gap before
    cadence is known cannot be detected. With warmup=True initial observations
    only warm the strategy. The newest observation can schedule an intent at
    the first cadence open at or after its actual poll receipt (exact equality
    assumes zero simulated latency); a catch-up batch cannot invent intermediate
    decisions or price fills before their intent's receipt. A preceding poll's
    already scheduled intent can be estimated from a subsequently observed bar.
    A neutral event does not cancel a pending nonzero event; if multiple nonzero
    events schedule the same open, the most recent signal wins. Risk exits also
    wait for an eligible open after observation, independently of strategy errors.
    This remains a candle-open simulation, not a matched exchange order or
    qualifying prospective evidence. Any manual intervention permanently marks
    the forward ledger unqualified (unprocessed entries may be conservatively
    canceled even if their hypothetical open elapsed before the halt).
    as_of is the UTC poll receipt, must be monotonic across restarts, and forward
    mode requires a fixed interval to verify bars have closed. Legacy forward
    ledgers lacking receipt timestamps cannot be resumed; preserve them and
    explicitly choose a new database. Historical replay stays on schema v1.
    """
    cfg = BacktestConfig(initial_cash, fee_bps, slippage_bps, allocation, min_notional)
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol must be a nonempty string")
    if max_drawdown is not None:
        max_drawdown = finite_number("max_drawdown", max_drawdown)
        if not 0 < max_drawdown <= 1:
            raise ValueError("max_drawdown must be in (0,1]")
    if interval_seconds is not None and (type(interval_seconds) is not int or interval_seconds <= 0):
        raise ValueError("interval_seconds must be a positive integer")
    if type(warmup) is not bool or (warmup and interval_seconds is None):
        raise ValueError("forward warmup requires a fixed interval_seconds")
    if as_of is None:
        as_of = datetime.now(timezone.utc)
    if not isinstance(as_of, datetime) or as_of.utcoffset() is None:
        raise ValueError("as_of must be an aware datetime")
    as_of = as_of.astimezone(timezone.utc)
    decide = getattr(strategy, "signal", strategy)
    if not callable(decide):
        raise TypeError("strategy must be callable or expose signal(history)")
    spec = {**asdict(cfg), "symbol": symbol.strip(), "strategy": _strategy_key(strategy, strategy_id),
            "max_drawdown": max_drawdown, "interval_seconds": interval_seconds, "forward_only": warmup}
    encoded = json.dumps(spec, allow_nan=False, sort_keys=True)
    with closing(sqlite3.connect(db_path, timeout=15, isolation_level=None)) as conn:
        _setup(conn)
        _init(conn, encoded, forward=warmup)
        processed = skipped = 0
        history = []
        if warmup:
            candles = list(candles)
            delta = timedelta(seconds=interval_seconds)
            if any(not isinstance(bar, Candle) or bar.timestamp + delta > as_of for bar in candles):
                raise ValueError("watch inputs must be completed candles at or before the poll cutoff")
            if not candles:
                raise ValueError("watch requires completed candles")
            # A crash cannot leave part of the historical seed looking like forward trading.
            with _tx(conn):
                _receipt_check(conn, as_of)
                account = conn.execute("SELECT activation_ts,manual_stop FROM paper_account").fetchone()
                if account["activation_ts"] is None:
                    if any(right.timestamp - left.timestamp != delta for left, right in zip(candles, candles[1:])):
                        raise ValueError("missing or off-cadence candle in initial warmup")
                    # The first signal eligible to fill cannot execute before now. If the
                    # newest close is already stale, defer activation signaling to a fresh close.
                    active_now = candles[-1].timestamp + delta == as_of
                    initial_sig = (_valid_signal(getattr(strategy, "activation_signal", decide),
                                                 tuple(candles)) if active_now else 0)
                    if initial_sig == 1 and account["manual_stop"]:
                        initial_sig = 0
                    for i, bar in enumerate(candles):
                        sig = initial_sig if i == len(candles) - 1 else 0
                        conn.execute("INSERT INTO paper_bars VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                                     (_stamp(bar.timestamp), *_values(bar), sig, cfg.initial_cash, 0.0,
                                      cfg.initial_cash, cfg.initial_cash, 0.0))
                        _record_receipt(conn, bar, as_of, delta, sig,
                                        actionable=active_now and i == len(candles) - 1)
                    conn.execute("UPDATE paper_account SET activation_ts=?,warmup_bars=?,"
                                 "activated=?,cadence=? WHERE id=1",
                                 (_stamp(as_of), len(candles), int(active_now), interval_seconds))
                    processed = len(candles)
                elif as_of < datetime.fromisoformat(account["activation_ts"]):
                    raise ValueError("poll cutoff precedes ledger activation")
            if processed:
                return _status(conn, processed=processed)
        last_input = None
        for bar in candles:
            if not isinstance(bar, Candle):
                raise ValueError("expected a completed Candle")
            if last_input is not None and bar.timestamp < last_input:
                raise ValueError("paper input must be in chronological order")
            last_input = bar.timestamp
            ts = _stamp(bar.timestamp)
            with _tx(conn):
                if warmup:
                    # Full receipt coverage is checked at poll start/end. The
                    # clock is rechecked every transaction for concurrent polls.
                    _receipt_check(conn, as_of, scan=False)
                old = conn.execute("SELECT open,high,low,close,volume FROM paper_bars WHERE ts=?",
                                   (ts,)).fetchone()
                if old is not None:
                    if tuple(old) != _values(bar):
                        raise ValueError("conflicting repeat of a recorded candle; use a new database")
                    skipped += 1
                    continue
                prior = conn.execute("SELECT * FROM paper_bars ORDER BY ts DESC LIMIT 1").fetchone()
                if prior is not None and ts < prior["ts"]:
                    # A larger watch polling window can include *pre-seed* history.
                    # Never ingest it retroactively or change indicator inputs.
                    if warmup and ts < conn.execute("SELECT MIN(ts) FROM paper_bars").fetchone()[0]:
                        skipped += 1
                        continue
                    raise ValueError("stale candle cannot be inserted behind the paper ledger")
                control = conn.execute("SELECT * FROM paper_account WHERE id=1").fetchone()
                if prior is not None:
                    elapsed = (bar.timestamp - datetime.fromisoformat(prior["ts"])).total_seconds()
                    expected = interval_seconds or control["cadence"]
                    if expected is not None and elapsed != expected:
                        raise ValueError("missing or off-cadence candle; replay the missing bars before proceeding")
                    if control["cadence"] is None:
                        conn.execute("UPDATE paper_account SET cadence=? WHERE id=1", (elapsed,))
                # Catch up if another process committed between our transactions.
                cached = _stamp(history[-1].timestamp) if history else ""
                if prior is not None and cached != prior["ts"]:
                    for r in conn.execute("SELECT ts,open,high,low,close,volume FROM paper_bars "
                                          "WHERE ts>? ORDER BY ts", (cached,)):
                        history.append(Candle(datetime.fromisoformat(r[0]), *tuple(r)[1:]))
                cash, qty = (prior["cash"], prior["quantity"]) if prior else (cfg.initial_cash, 0.0)
                peak, dd = (prior["peak"], prior["max_dd"]) if prior else (cash, 0.0)
                fill = None
                if prior:
                    if warmup:
                        # Only intents actually observed before this open are
                        # eligible, even when the current poll supplies many bars.
                        intent = conn.execute(
                            "SELECT * FROM paper_forward_receipts WHERE eligible_open=? "
                            "ORDER BY ts DESC LIMIT 1", (ts,)).fetchone()
                        pending = intent["pending"] if intent else 0
                        if intent is not None:
                            if intent["received_at"] > ts or intent["ts"] >= ts:
                                raise ValueError("forward receipt is later than its scheduled open")
                            if pending == 1 and (control["manual_stop"] or
                                                 intent["ts"] <= control["canceled_through"]):
                                pending = 0
                            cash, qty, fill = simulate_fill(
                                bar, datetime.fromisoformat(intent["ts"]), pending, cash, qty, cfg)
                    else:
                        pending = prior["signal"]
                        if _risk_locked(spec, dd):
                            pending = -1
                        elif pending == 1 and (control["manual_stop"] or prior["ts"] <= control["canceled_through"]):
                            pending = 0
                        cash, qty, fill = simulate_fill(bar, history[-1].timestamp, pending, cash, qty, cfg)
                equity = finite_number("equity", cash + qty * bar.close)
                _returns(equity, cfg.initial_cash)  # validate JSON-safe metrics before committing
                peak = max(peak, equity)
                dd = max(dd, (peak - equity) / peak)
                history.append(bar)
                signal_fn = decide
                if warmup:
                    if bar.timestamp != candles[-1].timestamp:
                        signal_fn = None
                    elif not control["activated"]:
                        if _stamp(bar.timestamp + delta) < control["activation_ts"]:
                            signal_fn = None
                        else:
                            signal_fn = getattr(strategy, "activation_signal", decide)
                            conn.execute("UPDATE paper_account SET activated=1 WHERE id=1")
                # A latched forward risk exit is a control, not a strategy
                # opinion. Do not let a broken callback prevent its scheduling.
                force_exit = warmup and signal_fn is not None and _risk_locked(spec, dd)
                sig = (-1 if force_exit else
                       _valid_signal(signal_fn, tuple(history)) if signal_fn is not None else 0)
                if sig == 1 and (control["manual_stop"] or _risk_locked(spec, dd)):
                    sig = 0
                conn.execute("INSERT INTO paper_bars VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                             (ts, *_values(bar), sig, cash, qty, equity, peak, dd))
                if warmup:
                    _record_receipt(conn, bar, as_of, delta, sig, actionable=signal_fn is not None)
                if fill is not None:
                    conn.execute("INSERT INTO paper_fills VALUES(?,?,?,?,?,?,?)",
                                 (ts, _stamp(fill.signal_timestamp), fill.side, fill.price,
                                  fill.quantity, fill.fee, cash))
            processed += 1
        if warmup:
            with _tx(conn):
                _receipt_check(conn, as_of)
                # An overlap-only poll records its receipt without rearming
                # a signal or moving its originally scheduled open.
                conn.execute("UPDATE paper_account SET last_receipt=? WHERE id=1", (_stamp(as_of),))
        return _status(conn, processed, skipped)


def paper_status(db_path) -> dict:
    """Read a transactionally consistent snapshot; does not create a database."""
    with closing(_existing_connection(db_path)) as conn:
        _setup(conn)
        _check_schema(conn)
        return _status(conn)


def set_kill_switch(db_path, enabled=True) -> dict:
    """Block simulated entries and cancel queued, not-yet-recorded entries.

    A forward ledger marks its first manual intervention permanently. Since a
    stale poll may not have recorded an earlier scheduled open, conservative
    cancellation cannot establish an uninterrupted natural prospective cohort.
    Already committed fills remain intact; this is operational simulation only.
    """
    if type(enabled) is not bool:
        raise ValueError("enabled must be a boolean")
    with closing(_existing_connection(db_path)) as conn:
        _setup(conn)
        with _tx(conn):
            _check_schema(conn)
            if conn.execute("PRAGMA user_version").fetchone()[0] == 2:
                conn.execute("UPDATE paper_account SET manual_intervention_at="
                             "COALESCE(manual_intervention_at,?) WHERE id=1",
                             (_stamp(datetime.now(timezone.utc)),))
            if enabled:
                conn.execute("UPDATE paper_account SET manual_stop=1, "
                             "canceled_through=COALESCE((SELECT MAX(ts) FROM paper_bars), '') WHERE id=1")
            else:
                conn.execute("UPDATE paper_account SET manual_stop=0 WHERE id=1")
        return _status(conn)
