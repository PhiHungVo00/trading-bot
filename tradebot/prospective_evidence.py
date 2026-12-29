"""Offline custody records for the paper-only prospective 90% research gate."""

import argparse
from contextlib import closing
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory

from .candidate_gate import canonical, digest
from .data import INTERVALS
from .futures_data import load_dataset
from .robustness import dataset_hash

_SOURCES = ("binance-usdm", "synthetic")
_FREEZE = ("plan_id", "registered_at", "plan", "protocol", "engine_sha256",
           "status", "automatic_activation")
_PLAN = ("schema", "strategy", "symbol", "interval", "start", "end",
         "initial_cash", "allocation", "fee_bps", "slippage_bps")
_POLICY = ("source_id", "custodian_id", "max_acquisition_lag_hours")
_CUSTODY = ("source_id", "custodian_id", "source_record_ref", "access_record_ref",
            "acquired_at", "raw_sha256")
_ANCHOR = ("record_ref", "published_at", "registration_sha256")
_SCHEMA = "paper.prospective-evidence.v1"
# Canonical protocol from the reviewed #62 gate freeze CLI.
_PROTOCOL_SHA256 = "bd3a55923114510a8b170c7d2ffadfad3937772a75fc1a7757dcee13e4173e55"
_WARMUP = 30
_MAX_DATASET = 48 * 1024 * 1024
_METADATA = 64 * 1024


def _fields(record, names):
    if not isinstance(record, dict) or record.keys() != set(names):
        raise ValueError("unexpected or missing manifest fields")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _read(path, limit):
    path = Path(path)
    if not path.is_file():
        raise ValueError("expected a regular input file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("input exceeds byte limit")
    return raw


def _load(raw):
    return json.loads(raw, object_pairs_hook=_unique, parse_constant=_bad_constant)


def _bad_constant(_):
    raise ValueError("nonfinite JSON value")


def _stamp(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)", value
    ):
        raise ValueError("expected a UTC timestamp")
    return datetime.fromisoformat(value)


def _iso(stamp):
    return stamp.isoformat(timespec="microseconds")


def _now(value):
    stamp = datetime.now(UTC) if value is None else value
    if not isinstance(stamp, datetime) or stamp.utcoffset() != timedelta(0):
        raise ValueError("expected a UTC clock")
    return stamp.astimezone(UTC)


def _reference(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}", value):
        raise ValueError("expected a bounded custody reference")


def _hash(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("expected a lowercase SHA-256")


def _source(value):
    if value not in _SOURCES:
        raise ValueError("unsupported source")


def _connect(path):
    db = sqlite3.connect(path, timeout=10)
    try:
        db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS reservations (
                id TEXT PRIMARY KEY, plan TEXT NOT NULL UNIQUE, symbol TEXT NOT NULL,
                starts TEXT NOT NULL, ends TEXT NOT NULL, receipt TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS evidence (
                id TEXT PRIMARY KEY, reservation TEXT UNIQUE REFERENCES reservations(id),
                raw_hash TEXT NOT NULL UNIQUE, dataset_hash TEXT NOT NULL UNIQUE,
                symbol TEXT NOT NULL, starts TEXT NOT NULL, ends TEXT NOT NULL, receipt TEXT NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS reservations_no_update BEFORE UPDATE ON reservations
                BEGIN SELECT RAISE(ABORT, 'append-only ledger'); END;
            CREATE TRIGGER IF NOT EXISTS reservations_no_delete BEFORE DELETE ON reservations
                BEGIN SELECT RAISE(ABORT, 'append-only ledger'); END;
            CREATE TRIGGER IF NOT EXISTS evidence_no_update BEFORE UPDATE ON evidence
                BEGIN SELECT RAISE(ABORT, 'append-only ledger'); END;
            CREATE TRIGGER IF NOT EXISTS evidence_no_delete BEFORE DELETE ON evidence
                BEGIN SELECT RAISE(ABORT, 'append-only ledger'); END;
        """)
    except sqlite3.Error:
        db.close()
        raise
    return db


def _frozen_window(freeze, now):
    _fields(freeze, _FREEZE)
    _hash(freeze["plan_id"])
    _hash(freeze["engine_sha256"])
    plan, protocol = freeze["plan"], freeze["protocol"]
    _fields(plan, _PLAN)
    if (freeze["status"] != "registered_not_evaluated" or freeze["automatic_activation"] is not False
            or type(plan["schema"]) is not int or plan["schema"] != 1
            or not isinstance(protocol, dict) or digest(protocol) != _PROTOCOL_SHA256):
        raise ValueError("expected an unevaluated v1 winrate90 freeze receipt")
    if freeze["plan_id"] != digest({"plan": plan, "engine": freeze["engine_sha256"], "protocol": protocol}):
        raise ValueError("gate plan identity mismatch")
    symbol, interval = plan["symbol"], plan["interval"]
    if (not isinstance(symbol, str) or not re.fullmatch(r"[A-Z0-9]{1,24}USDT", symbol)
            or not isinstance(interval, str) or INTERVALS.get(interval, 0) < 60):
        raise ValueError("invalid market or interval in gate receipt")
    start, end = _stamp(plan["start"]), _stamp(plan["end"])
    step = INTERVALS[interval]
    if (start.timestamp() % step or end.timestamp() % step or end - start < timedelta(days=30)
            or (end - start) // timedelta(seconds=step) + _WARMUP > 50_000):
        raise ValueError("invalid prospective horizon")
    warmup = start - timedelta(seconds=step * _WARMUP)
    if not _stamp(freeze["registered_at"]) <= now < warmup:
        raise ValueError("gate freeze and custody registration must precede the first warmup bar")
    return symbol, warmup, end


def register(ledger, freeze, policy, *, now=None):
    now = _now(now)
    symbol, warmup, end = _frozen_window(freeze, now)
    _fields(policy, _POLICY)
    _source(policy["source_id"])
    _reference(policy["custodian_id"])
    hours = policy["max_acquisition_lag_hours"]
    if type(hours) is not int or not 1 <= hours <= 720:
        raise ValueError("freshness policy must be 1–720 hours")
    receipt = {"schema": _SCHEMA, "role": "holdout_reservation", "registered_at": _iso(now),
               "coverage_start": _iso(warmup), "coverage_end": _iso(end), "policy": dict(policy),
               "gate_freeze": freeze, "gate_freeze_sha256": digest(freeze)}
    key = digest(receipt)
    args = (symbol, _iso(end), _iso(warmup))
    with closing(_connect(ledger)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute(
            "SELECT 1 FROM reservations WHERE plan=? OR (symbol=? AND starts<? AND ends>?)",
            (freeze["plan_id"], *args),
        ).fetchone() or db.execute(
            "SELECT 1 FROM evidence WHERE symbol=? AND starts<? AND ends>?", args,
        ).fetchone():
            raise ValueError("registration overlaps development or an existing reservation")
        db.execute("INSERT INTO reservations VALUES(?,?,?,?,?,?)",
                   (key, freeze["plan_id"], symbol, _iso(warmup), _iso(end), canonical(receipt)))
    return {**receipt, "registration_sha256": key}


def _custody(custody, now):
    _fields(custody, _CUSTODY)
    _source(custody["source_id"])
    for field in ("custodian_id", "source_record_ref", "access_record_ref"):
        _reference(custody[field])
    _hash(custody["raw_sha256"])
    acquired = _stamp(custody["acquired_at"])
    if acquired > now:
        raise ValueError("acquisition cannot be in the future")
    return acquired


def _dataset(path, custody):
    raw = _read(path, _MAX_DATASET)
    if sha256(raw).hexdigest() != custody["raw_sha256"]:
        raise ValueError("dataset bytes do not match the recorded raw SHA-256")
    _load(raw)  # Reject ambiguous JSON before the established dataset validator.
    with TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "dataset.json"
        snapshot.write_bytes(raw)
        dataset = load_dataset(snapshot)
    if dataset.venue != custody["source_id"]:
        raise ValueError("dataset venue does not match the custody source")
    start = dataset.trades[0].timestamp
    end = dataset.trades[-1].timestamp + timedelta(seconds=INTERVALS[dataset.interval])
    return dataset, start, end


def _record(db, dataset, start, end, custody, now, *, registration=None, anchor=None):
    role = "development" if registration is None else "holdout"
    status = {"development": "development_only", "holdout": "pending_external_custody_review"}[role]
    receipt = {
        "schema": _SCHEMA, "role": role, "status": "synthetic_fixture_only" if dataset.venue == "synthetic" else status,
        "recorded_at": _iso(now), "registration_sha256": registration, "anchor": anchor,
        "custody": custody, "dataset_sha256": dataset_hash(dataset),
        "coverage": {"symbol": dataset.symbol, "interval": dataset.interval,
                     "start": _iso(start), "end": _iso(end), "trade_bars": len(dataset.trades),
                     "mark_bars": len(dataset.marks), "funding_events": len(dataset.funding)},
        "source_authenticated": False, "anchor_verified": False, "unseen_verified": False,
    }
    key = digest(receipt)
    try:
        db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?)",
                   (key, registration, custody["raw_sha256"], receipt["dataset_sha256"],
                    dataset.symbol, _iso(start), _iso(end), canonical(receipt)))
    except sqlite3.IntegrityError as exc:
        raise ValueError("dataset or reservation already recorded") from exc
    return {**receipt, "evidence_sha256": key}


def development(ledger, custody, path, *, now=None):
    now = _now(now)
    acquired = _custody(custody, now)
    dataset, start, end = _dataset(path, custody)
    if acquired < end:
        raise ValueError("development acquisition precedes complete coverage")
    with closing(_connect(ledger)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM reservations WHERE symbol=? AND starts<? AND ends>?",
                      (dataset.symbol, _iso(end), _iso(start))).fetchone():
            raise ValueError("development data overlap a reserved holdout or warmup")
        return _record(db, dataset, start, end, custody, now)


def _check_anchor(anchor, key, registered, warmup):
    _fields(anchor, _ANCHOR)
    _reference(anchor["record_ref"])
    if anchor["registration_sha256"] != key:
        raise ValueError("anchor must bind the exact registration SHA-256")
    if not registered <= _stamp(anchor["published_at"]) < warmup:
        raise ValueError("declared anchor publication must follow registration and precede warmup")


def intake(ledger, manifest, path, *, now=None):
    now = _now(now)
    _fields(manifest, ("registration_sha256", "anchor", "custody"))
    key, custody, anchor = (manifest[name] for name in ("registration_sha256", "custody", "anchor"))
    _hash(key)
    acquired = _custody(custody, now)
    with closing(_connect(ledger)) as db:
        row = db.execute("SELECT receipt FROM reservations WHERE id=?", (key,)).fetchone()
        if row is None:
            raise ValueError("unknown reservation")
        if db.execute("SELECT 1 FROM evidence WHERE reservation=?", (key,)).fetchone():
            raise ValueError("reservation already recorded")
        reservation = _load(row[0])
        if digest(reservation) != key:
            raise ValueError("stored reservation fails integrity check")
        plan = reservation["gate_freeze"]["plan"]
        policy = reservation["policy"]
        warmup, end = _stamp(reservation["coverage_start"]), _stamp(reservation["coverage_end"])
        if now < end or acquired < end:
            raise ValueError("holdout and acquisition require a complete observation window")
        if acquired - end > timedelta(hours=policy["max_acquisition_lag_hours"]):
            raise ValueError("acquisition exceeds the frozen freshness limit")
        if (custody["source_id"], custody["custodian_id"]) != (policy["source_id"], policy["custodian_id"]):
            raise ValueError("source or custodian differs from the reservation")
        _check_anchor(anchor, key, _stamp(reservation["registered_at"]), warmup)
        dataset, actual_start, actual_end = _dataset(path, custody)
        if (dataset.symbol, dataset.interval, actual_start, actual_end) != (
                plan["symbol"], plan["interval"], warmup, end):
            raise ValueError("require exact reserved coverage including warmup")
        observation_start = _stamp(plan["start"])
        if not any(event.timestamp >= observation_start for event in dataset.funding):
            raise ValueError("settled funding in the observation window is required")
        with db:
            return _record(db, dataset, actual_start, actual_end, custody, now, registration=key, anchor=anchor)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("register", "development", "intake"):
        sub = commands.add_parser(name)
        sub.add_argument("--ledger", type=Path, required=True)
        sub.add_argument("--manifest", type=Path, required=True)
        sub.add_argument("--gate-freeze" if name == "register" else "--dataset", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        manifest = _load(_read(args.manifest, _METADATA))
        if args.command == "register":
            receipt = register(args.ledger, _load(_read(args.gate_freeze, _METADATA)), manifest)
        else:
            operation = development if args.command == "development" else intake
            receipt = operation(args.ledger, manifest, args.dataset)
    except (ValueError, TypeError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        print(f"Evidence refused: {exc}", file=sys.stderr)
        return 2
    print(canonical(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
