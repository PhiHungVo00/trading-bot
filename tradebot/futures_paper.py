"""Persistent forward-only futures *paper* ledger using closed public data.

A poll records an intent only after observing a fresh closed bar. It becomes
eligible at the first UTC candle OPEN strictly after the observation finished.
Later closed candles retrospectively estimate that *previously scheduled*
simulated fill; a catch-up batch does NOT invent trades from signals that
weren't observed. This is a scheduled paper simulation, not execution, a
real-time price stream or an actual exchange clock/fill guarantee.

Replay is deterministic, bounded at 50,000 bars per database, and atomic. Old
trade/mark candles and all funding inputs for an observed interval cannot be
rewritten (including late publications). The operator must investigate a
correction or gap rather than silently replace history. No credentials,
account endpoints or real orders.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from contextlib import closing
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta, timezone
import json
import sqlite3

from .futures import FuturesConfig, next_open_after, run_futures
from .futures_lot import SyntheticContract
from .futures_data import FuturesDataset, FundingEvent, _step
from .models import Candle
from .paper import _existing_connection, _setup, _stamp, _strategy_key, _tx, _valid_signal

_APP_ID = 0x54424631  # TBF1, deliberately different from the spot paper ledger
_VERSION = 1
_MAX_BARS = 50_000
_SCHEMA = (
    """CREATE TABLE futures_account(
        id INTEGER PRIMARY KEY CHECK(id=1), spec TEXT NOT NULL,
        activation TEXT NOT NULL, last_observation TEXT NOT NULL,
        last_control TEXT, manual_halted INTEGER NOT NULL DEFAULT 0,
        report TEXT NOT NULL
    )""",
    """CREATE TABLE futures_bars(
        stamp TEXT PRIMARY KEY,
        trade TEXT NOT NULL, mark TEXT NOT NULL, funding TEXT NOT NULL
    )""",
    """CREATE TABLE futures_intents(
        id INTEGER PRIMARY KEY, eligible_open TEXT NOT NULL,
        observed_at TEXT NOT NULL, signal_stamp TEXT,
        direction INTEGER NOT NULL CHECK(direction IN (-1,0,1)),
        reason TEXT NOT NULL CHECK(reason IN ('signal','manual-halt'))
    )""",
)


class LedgerInputError(ValueError):
    """The observation could not be reconciled with persisted market data."""

    def __init__(self, status: str, message: str) -> None:
        super().__init__(message)
        self.status = status


def _json(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, allow_nan=False,
                      separators=(",", ":"))


def _utc(value):
    value = datetime.now(timezone.utc) if value is None else value
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("as_of must be a timezone-aware observation cutoff")
    return value.astimezone(timezone.utc)


def _floor(when, step):
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    return epoch + (when - epoch) // step * step


def _next_open(when, step):
    # Strictly after actual observation, even at an exact grid boundary. No
    # assumption that a same-timestamp market open remains executable.
    return next_open_after(when, step)


def _check_schema(conn):
    if (conn.execute("PRAGMA application_id").fetchone()[0] != _APP_ID or
            conn.execute("PRAGMA user_version").fetchone()[0] != _VERSION):
        raise ValueError("not a supported futures paper database")


def _account(conn):
    _check_schema(conn)
    return conn.execute("SELECT * FROM futures_account WHERE id=1").fetchone()


def _init(conn, spec, when):
    if conn.execute("PRAGMA application_id").fetchone()[0] == 0:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchone():
            raise ValueError("refusing to modify unrelated SQLite database")
        for sql in _SCHEMA:
            conn.execute(sql)
        conn.execute(f"PRAGMA application_id={_APP_ID:d}")
        conn.execute(f"PRAGMA user_version={_VERSION:d}")
        conn.execute("INSERT INTO futures_account(id,spec,activation,last_observation,report)"
                     " VALUES (1,?,?,?,?)", (spec, when, when, "{}"))
    state = _account(conn)
    if state["spec"] != spec:
        raise ValueError("futures paper source, symbol, interval, strategy or risk config changed; use a new database")
    return state


def _values(c):
    return _json([c.open, c.high, c.low, c.close, c.volume])


def _input_rows(dataset, step):
    event_groups = defaultdict(list)
    for event in dataset.funding:
        event_groups[_stamp(_floor(event.timestamp, step))].append(
            [_stamp(event.timestamp), event.rate, event.mark_price])
    for b, m in zip(dataset.trades, dataset.marks):
        ts = _stamp(b.timestamp)
        yield ts, _values(b), _values(m), _json(event_groups[ts])


def _history(conn, state):
    rows = conn.execute("SELECT * FROM futures_bars ORDER BY stamp")
    trades, marks, funding = [], [], []
    for r in rows:
        stamp = datetime.fromisoformat(r["stamp"])
        trades.append(Candle(stamp, *json.loads(r["trade"])))
        marks.append(Candle(stamp, *json.loads(r["mark"])))
        funding.extend(FundingEvent(datetime.fromisoformat(ts), rate, mark)
                       for ts, rate, mark in json.loads(r["funding"]))
    spec = json.loads(state["spec"])
    # The combined ledger also checks gaps in public funding history even
    # when each incremental input was shorter than the silence threshold.
    return FuturesDataset(spec["symbol"], spec["interval"], tuple(trades),
                          tuple(marks), tuple(funding), spec["venue"])


def _intents(conn):
    # A manual update to a not-yet-eligible target is another recorded row;
    # last instruction per effective open wins, older revisions kept for audit.
    return [dict(r) for r in conn.execute(
        "SELECT i.* FROM futures_intents i WHERE i.id IN"
        " (SELECT MAX(id) FROM futures_intents GROUP BY eligible_open)"
        " ORDER BY i.eligible_open")]


def _intent(conn, eligible, stamp, direction, source=None, *, reason="signal"):
    conn.execute(
        "INSERT INTO futures_intents(eligible_open,observed_at,signal_stamp,direction,reason)"
        " VALUES(?,?,?,?,?)", (_stamp(eligible), stamp, source, direction, reason))


def _replay(conn, dataset, cfg, step, old, contract=None):
    intents = _intents(conn)
    keys = [datetime.fromisoformat(i["eligible_open"]) for i in intents]

    def target(history):
        next_time = history[-1].timestamp + step
        i = bisect_right(keys, next_time) - 1
        return intents[i]["direction"] if i >= 0 else 0

    result = run_futures(dataset.trades, target, cfg, funding=dataset.funding, marks=dataset.marks,
                         synthetic_contract=contract,
                         synthetic_entry_opens=keys if contract is not None else None)
    report = result.to_dict()
    # Detect simulation changes before any state can be rewritten by a new run.
    old_curve = old.get("equity_curve", [])
    if report["equity_curve"][:len(old_curve)] != old_curve:
        raise ValueError("replay changed previously recorded equity; investigate before continuing")
    if report.get("entry_rejections", [])[:len(old.get("entry_rejections", []))] != old.get("entry_rejections", []):
        raise ValueError("replay changed previously recorded rejected entries")
    if old_curve:
        oldest_recorded_boundary = old_curve[-1]["timestamp"]
        prior_fills = [f for f in report["trades"] if f["timestamp"] <= oldest_recorded_boundary]
        if prior_fills != old.get("trades"):
            raise ValueError("replay changed previously recorded paper fills; investigate")
    return report


def _status(conn, processed=0, skipped=0):
    state = _account(conn)
    spec = json.loads(state["spec"])
    report = json.loads(state["report"])
    if not report:
        raise ValueError("futures paper ledger is not initialized")
    first, last, total = conn.execute("SELECT MIN(stamp),MAX(stamp),COUNT(*) FROM futures_bars").fetchone()
    risk = bool(report["halted"])
    manual = bool(state["manual_halted"])
    all_intents = _intents(conn)
    pending = [] if risk else [i for i in all_intents if i["eligible_open"] > last]
    newest_signal = next((i for i in reversed(all_intents) if i["reason"] == "signal"), None)
    return {**report, "mode": "futures-paper-watch", "money": "simulated",
            "data_source": spec["venue"], "symbol": spec["symbol"], "interval": spec["interval"],
            "activation_time": state["activation"], "last_observation": state["last_observation"],
            "last_control": state["last_control"], "first_timestamp": first,
            "last_timestamp": last, "total_bars": total, "processed_bars": processed,
            "skipped_bars": skipped, "trade_count": len(report["trades"]),
            "strategy": spec["strategy"], "config": spec["config"],
            "manual_halted": manual, "risk_halted": risk, "halted": risk or manual,
            "halt_reason": report["halt_reason"] if risk else "manual" if manual else None,
            "pending_intents": pending, "next_intent": pending[0] if pending else None,
            "latest_signal": newest_signal, "intent_count": len(all_intents),
            "fill_policy": "previously scheduled targets, estimated after candle close",
            "limitations": "No orders; funding or old candle corrections stop replay, not reprice. "
            "Risk checks are sampled and cannot guarantee a loss limit."}


def run_futures_paper(dataset: FuturesDataset, strategy, db_path, *,
                      config: FuturesConfig | None = None, strategy_id: str | None = None,
                      as_of: datetime | None = None,
                      require_overlap: bool = False,
                      synthetic_contract: SyntheticContract | None = None) -> dict:
    """Consume a validated completed observation, persist/replay atomically.

    First poll seeds indicators and cannot fill. An intent is emitted from a
    fresh newest close (only when new bars arrived), never from intermediate
    bars first discovered in bulk. Existing intents may have taken effect
    while the watcher was away: replay their modeled fills, funding and marks.
    Accept a contiguous new suffix or overlap; every supplied recorded
    observation, including its entire funding list, must be unchanged.
    For public watch, require_overlap checks at least one persisted bar before
    extending the ledger, even when the watcher starts with an empty cache.
    as_of is actual UTC time after fetching, or a simulated clock in tests.
    Custom callables need explicit versioned strategy_id; dataclass configs
    are recorded from public fields. Stateful/externally mutable strategies
    are unsupported: they should be pure functions of the closed prefix.
    """
    if not isinstance(dataset, FuturesDataset):
        raise ValueError("expected validated futures dataset")
    if synthetic_contract is not None and (
            type(synthetic_contract) is not SyntheticContract
            or dataset.venue != "synthetic" or dataset.symbol != synthetic_contract.symbol):
        raise ValueError("synthetic lot model cannot be used for real or mismatched market data")
    if str(db_path) == ":memory:":
        raise ValueError("persistent futures paper ledger needs an on-disk path")
    cfg = FuturesConfig() if config is None else config
    if not isinstance(cfg, FuturesConfig):
        raise ValueError("expected FuturesConfig")
    if strategy_id is None and not is_dataclass(strategy):
        raise ValueError("custom strategies require a stable strategy_id")
    decide = getattr(strategy, "signal", strategy)
    if not callable(decide):
        raise ValueError("strategy must be callable or expose signal(history)")
    when = _utc(as_of)
    stamp = _stamp(when)
    step = timedelta(milliseconds=_step(dataset.interval))
    if dataset.trades[-1].timestamp + step > when:
        raise ValueError("paper watch accepts only candles closed by observation cutoff")
    spec_data = {"symbol": dataset.symbol, "interval": dataset.interval, "venue": dataset.venue,
                 "config": asdict(cfg), "strategy": _strategy_key(strategy, strategy_id)}
    if synthetic_contract is not None:
        spec_data["synthetic_contract"] = synthetic_contract.to_dict()
    spec = _json(spec_data)
    with closing(sqlite3.connect(db_path, timeout=15, isolation_level=None)) as conn:
        _setup(conn)
        with _tx(conn):
            state = _init(conn, spec, stamp)
            if stamp < max(state["last_observation"], state["last_control"] or ""):
                raise LedgerInputError("stale", "observation cutoff precedes prior ledger action")
            bounds = conn.execute("SELECT MIN(stamp),MAX(stamp),COUNT(*) FROM futures_bars").fetchone()
            first, last, count = bounds
            if not count and len(dataset.trades) < 2:
                raise ValueError("initial warm-up requires at least two completed bars")
            if last and _stamp(dataset.trades[-1].timestamp) < last:
                raise LedgerInputError("stale", "polling window does not reach the latest recorded candle")
            if last and require_overlap and _stamp(dataset.trades[0].timestamp) > last:
                raise LedgerInputError("gap", "no overlap with the ledger; increase --limit to verify history")
            processed = skipped = 0
            for row in _input_rows(dataset, step):
                ts = row[0]
                if first and ts < first:
                    # A wider overlapping request may include pre-seed history.
                    # Do not rewrite the strategy's original input prefix.
                    skipped += 1
                    continue
                if last and ts <= last:
                    known = conn.execute("SELECT * FROM futures_bars WHERE stamp=?", (ts,)).fetchone()
                    if known is None or tuple(known) != row:
                        raise LedgerInputError("revision", "conflicting recorded candle, mark or funding; "
                                               "investigate before replaying")
                    skipped += 1
                    continue
                if last and datetime.fromisoformat(ts) != datetime.fromisoformat(last) + step:
                    raise LedgerInputError("gap", "missing candle: replay complete contiguous public data first")
                if count + processed >= _MAX_BARS:
                    raise ValueError("futures paper ledger reached 50000 bars; preserve this ledger")
                conn.execute("INSERT INTO futures_bars VALUES(?,?,?,?)", row)
                last = ts
                processed += 1
            report = json.loads(state["report"])
            if processed:
                full = _history(conn, state)
                report = _replay(conn, full, cfg, step, report, synthetic_contract)
                fresh = full.trades[-1].timestamp + step == _floor(when, step)
                if fresh and not state["manual_halted"] and not report["halted"]:
                    target = _valid_signal(decide, full.trades)
                    _intent(conn, _next_open(when, step), stamp, target,
                            _stamp(full.trades[-1].timestamp))
                conn.execute("UPDATE futures_account SET report=? WHERE id=1", (_json(report),))
            conn.execute("UPDATE futures_account SET last_observation=? WHERE id=1", (stamp,))
            return _status(conn, processed, skipped)


def futures_paper_status(db_path) -> dict:
    """Read a transactionally consistent report; never creates a ledger."""
    with closing(_existing_connection(db_path)) as conn:
        _setup(conn)
        with _tx(conn, write=False):
            return _status(conn)


def set_futures_paper_halt(db_path, enabled=True, *, as_of=None) -> dict:
    """Persist a manual target-flat instruction at the next future grid open.

    Marks, funding, liquidation and prior eligible targets still replay. A
    manual halt cannot retroactively cancel an earlier effective open whose
    candle has not yet closed. Resume cannot clear liquidation/drawdown; it
    merely permits a fresh future observation to schedule a new target.
    """
    if type(enabled) is not bool:
        raise ValueError("enabled must be a boolean")
    when = _utc(as_of)
    stamp = _stamp(when)
    with closing(_existing_connection(db_path)) as conn:
        _setup(conn)
        with _tx(conn):
            state = _account(conn)
            if stamp < max(state["last_observation"], state["last_control"] or ""):
                raise ValueError("control cutoff precedes prior ledger action")
            step = timedelta(milliseconds=_step(json.loads(state["spec"])["interval"]))
            if enabled:
                eligible = _next_open(when, step)
                # Previously scheduled effective opens strictly after this
                # command must no longer permit entry. Already reached opens
                # are immutable even if no candle close has arrived yet.
                future = [datetime.fromisoformat(r["eligible_open"]) for r in _intents(conn)
                          if r["eligible_open"] >= _stamp(eligible)]
                for target_open in sorted({eligible, *future}):
                    _intent(conn, target_open, stamp, 0, reason="manual-halt")
            conn.execute("UPDATE futures_account SET manual_halted=?,last_control=? WHERE id=1",
                         (int(enabled), stamp))
            return _status(conn)
