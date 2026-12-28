"""Evaluate frozen futures research candidates offline with a one-use holdout."""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from . import backtest, experiment_config, futures, futures_cli, futures_data, models, strategy
from .experiment_config import SignalSemantics, parse_config
from .futures import FuturesConfig, run_futures
from .futures_data import load_dataset

MIN_BARS = 40
MIN_SPAN = timedelta(days=30)
MIN_EXITS = 3
MIN_EDGE = .0025
MAX_DRAWDOWN = .15


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate manifest field")
    return result


def _utc(value):
    if not isinstance(value, str):
        raise ValueError("expected a UTC ISO 8601 timestamp")
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() != timedelta(0):
        raise ValueError("expected a UTC ISO 8601 timestamp")
    return stamp.astimezone(timezone.utc)


def _engine_hash():
    paths = [Path(__file__), *(Path(m.__file__) for m in (
        backtest, futures, futures_cli, futures_data, experiment_config, models, strategy
    ))]
    return digest({p.name: p.read_text(encoding="utf-8") for p in paths})


def _manifest(path):
    m = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    fields = {"schema", "incumbent", "candidates", "execution", "train_bars",
              "holdout_end", "holdout_sha256", "warmup_bars"}
    if not isinstance(m, dict) or m.keys() != fields or type(m["schema"]) is not int or m["schema"] != 1:
        raise ValueError("expected a schema 1 candidate manifest")
    if type(m["train_bars"]) is not int or m["train_bars"] < MIN_BARS:
        raise ValueError(f"train_bars must be an integer of at least {MIN_BARS}")
    if not isinstance(m["candidates"], list) or not 1 <= len(m["candidates"]) <= 12:
        raise ValueError("supply 1 to 12 registered candidate configurations")
    incumbent = parse_config(canonical(m["incumbent"]))
    candidates = [parse_config(canonical(entry)) for entry in m["candidates"]]
    configs = [incumbent, *candidates]
    if any(c.signal_semantics != SignalSemantics.FUTURES_TARGET for c in configs):
        raise ValueError("all configurations must use futures-target semantics")
    if len({c.fingerprint for c in configs}) != len(configs):
        raise ValueError("candidate and incumbent configurations must be distinct")
    warmup = m["warmup_bars"]
    if type(warmup) is not int or warmup <= max(c.warmup_bars for c in configs):
        raise ValueError("warmup_bars must cover all strategy warmups plus one execution-lag bar")
    if not isinstance(m["execution"], dict) or m["execution"].keys() != FuturesConfig.__dataclass_fields__.keys():
        raise ValueError("supply every FuturesConfig execution setting explicitly")
    execution = FuturesConfig(**m["execution"])
    if not execution.fee_bps or not execution.slippage_bps:
        raise ValueError("positive fees and slippage are required")
    expected = m["holdout_sha256"]
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("holdout_sha256 must be a lowercase SHA-256 fingerprint")
    return incumbent, candidates, execution, warmup, m["train_bars"], _utc(m["holdout_end"]), expected


def dataset_fingerprint(dataset):
    """Hash validated contents independently of the file's JSON formatting."""
    def rows(candles):
        return [(c.timestamp.isoformat(), c.open, c.high, c.low, c.close, c.volume) for c in candles]

    return digest({
        "venue": dataset.venue, "symbol": dataset.symbol, "interval": dataset.interval,
        "trades": rows(dataset.trades), "marks": rows(dataset.marks),
        "funding": [(e.timestamp.isoformat(), e.rate, e.mark_price) for e in dataset.funding],
    })


def _end(dataset):
    step = dataset.trades[1].timestamp - dataset.trades[0].timestamp
    return dataset.trades[-1].timestamp + step


def _segment(dataset, start, end, execution, configs):
    # Each evaluation starts with cash. Earlier candles are visible only as
    # explicitly bounded warmup. No later candle is passed to the engine.
    window = dataset.trades[start:end]
    start_at = window[0].timestamp
    end_at = dataset.trades[end].timestamp if end < len(dataset.trades) else _end(dataset)
    if len(window) < MIN_BARS or end_at - start_at < MIN_SPAN:
        raise ValueError(f"each split needs at least {MIN_BARS} bars spanning {MIN_SPAN.days} days")
    observed_funding = sum(start_at <= event.timestamp < end_at for event in dataset.funding)
    if not observed_funding:
        raise ValueError("each split needs recorded funding events")

    def evaluate(config):
        warmup = config.warmup_bars if config else 1
        lo = start - warmup - 1
        raw_target = config.build_futures_target() if config else lambda _: 0

        def target(history):
            return raw_target(history) if len(history) >= warmup else 0

        # A training segment starts after its explicit warmup; the other
        # segments get that same amount strictly from their preceding history.
        bars = dataset.trades[lo:end]
        funding = [e for e in dataset.funding if bars[0].timestamp <= e.timestamp < end_at]
        run = run_futures(bars, target, execution, marks=dataset.marks[lo:end],
                          funding=funding, trade_start=start_at, settle_at_end=True, observation_lag=timedelta(0))
        return {"total_return": run.total_return, "final_equity": run.final_equity,
                "max_drawdown": run.max_drawdown, "fees_paid": run.fees_paid,
                "funding_net": run.funding_net, "funding_events_applied": run.funding_events,
                "liquidations": run.liquidations, "halt_reason": run.halt_reason,
                "closed_trades": run.closed_trades,
                "nonterminal_exits": sum(t.net_pnl is not None and t.reason != "terminal" for t in run.trades)}

    return {"start": start_at.isoformat(), "end_exclusive": end_at.isoformat(),
            "sample_count": len(window), "funding_samples": observed_funding,
            "scores": {"cash": evaluate(None), **{k: evaluate(c) for k, c in configs.items()}}}


def _failures(candidate, incumbent, cash):
    checks = {
        "too_few_nonterminal_exits": candidate["nonterminal_exits"] < MIN_EXITS,
        "liquidation": candidate["liquidations"] > 0,
        "risk_halt": candidate["halt_reason"] is not None,
        "drawdown": candidate["max_drawdown"] > MAX_DRAWDOWN,
        "incumbent_edge": candidate["total_return"] - incumbent["total_return"] < MIN_EDGE,
        "cash_edge": candidate["total_return"] - cash["total_return"] < MIN_EDGE,
    }
    return [reason for reason, failed in checks.items() if failed]


def _selection(manifest, development):
    incumbent, candidates, execution, warmup, train_bars, holdout_end, expected = _manifest(manifest)
    development = load_dataset(development)
    split = warmup + train_bars
    if len(development.trades) - split < MIN_BARS:
        raise ValueError("development must contain warmup, training and a separate validation split")
    holdout_start = _end(development)
    if holdout_end - holdout_start < MIN_SPAN:
        raise ValueError("holdout end must leave room for a complete holdout")
    configs = {"incumbent": incumbent, **{c.fingerprint: c for c in candidates}}
    train = _segment(development, warmup, split, execution, configs)
    validation = _segment(development, split, len(development.trades), execution, configs)
    results = {}
    for key in sorted(c.fingerprint for c in candidates):
        results[key] = {name: _failures(split_report["scores"][key],
                                       split_report["scores"]["incumbent"],
                                       split_report["scores"]["cash"])
                        for name, split_report in (("train", train), ("validation", validation))}
    eligible = [key for key, failures in results.items() if not any(failures.values())]
    winner = min(eligible, key=lambda key: (-validation["scores"][key]["total_return"], key), default=None)
    report = {
        "schema": 1, "engine_sha256": _engine_hash(), "development_sha256": dataset_fingerprint(development),
        "venue": development.venue, "symbol": development.symbol, "interval": development.interval,
        "incumbent": incumbent.fingerprint, "configs": {k: c.to_dict() for k, c in configs.items()},
        "execution": asdict(execution), "warmup_bars": warmup,
        "policy": {"min_bars": MIN_BARS, "min_days": MIN_SPAN.days, "min_nonterminal_exits": MIN_EXITS,
                   "min_return_edge": MIN_EDGE, "max_drawdown": MAX_DRAWDOWN},
        "train": train, "validation": validation, "failures": results,
        "selected_candidate": winner, "holdout_start": holdout_start.isoformat(),
        "holdout_end": holdout_end.isoformat(), "holdout_sha256": expected,
    }
    return report, development, execution, configs


def _connect(path, *, create=False):
    if not create:
        return sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)
    db = sqlite3.connect(path)
    try:
        db.execute("""
            CREATE TABLE IF NOT EXISTS holdouts (
                selection TEXT PRIMARY KEY,
                symbol TEXT NOT NULL,
                holdout_sha256 TEXT NOT NULL UNIQUE,
                start TEXT NOT NULL,
                end TEXT NOT NULL,
                evidence TEXT,
                review TEXT
            )
        """)
    except sqlite3.Error:
        db.close()
        raise
    return db


def _claim(db, selection, symbol, start, end, expected):
    # Commit before even opening the holdout. Failed runs remain consumed.
    # Check overlapping time ranges independently of manifest, venue or bar size.
    with db:
        db.execute("BEGIN IMMEDIATE")
        exists = db.execute(
            "SELECT 1 FROM holdouts WHERE holdout_sha256=? OR (symbol=? AND start<? AND end>?)",
            (expected, symbol, end, start),
        ).fetchone()
        if exists:
            raise ValueError("holdout time range already consumed for this symbol")
        db.execute("INSERT INTO holdouts(selection,symbol,start,end,holdout_sha256) VALUES (?,?,?,?,?)",
                   (selection, symbol, start, end, expected))


def _holdout(args):
    report, development, execution, configs = _selection(args.manifest, args.development)
    selection = digest(report)
    if args.selection != selection:
        raise ValueError("selection fingerprint differs from the frozen development result")
    winner = report["selected_candidate"]
    if winner is None:
        raise ValueError("no eligible candidate on training and validation")
    start, end = report["holdout_start"], report["holdout_end"]
    with closing(_connect(args.ledger, create=True)) as db:
        _claim(db, selection, development.symbol, start, end, report["holdout_sha256"])
        holdout = load_dataset(args.holdout)
        if ((holdout.symbol, holdout.interval, holdout.venue) !=
                (development.symbol, development.interval, development.venue) or
                len(holdout.trades) < MIN_BARS or holdout.trades[0].timestamp != _utc(start) or
                _end(holdout) != _utc(end)):
            raise ValueError("holdout must exactly match the frozen market, interval, venue and dates")
        if dataset_fingerprint(holdout) != report["holdout_sha256"]:
            raise ValueError("holdout fingerprint differs from the committed dataset")
        series = replace(holdout, trades=development.trades + holdout.trades,
                         marks=development.marks + holdout.marks, funding=development.funding + holdout.funding)
        selected = {"incumbent": configs["incumbent"], winner: configs[winner]}
        scored = _segment(series, len(development.trades), len(series.trades), execution, selected)
        failures = _failures(scored["scores"][winner], scored["scores"]["incumbent"], scored["scores"]["cash"])
        # Only the venue with validated funding cadence may yield a reviewable
        # proposal. Synthetic and custom inputs are research exercises.
        if holdout.venue in {"synthetic", "custom"}:
            failures.append("unverified_market_provenance")
        evidence = {"selection_sha256": selection, "selection": report, "holdout_sha256": report["holdout_sha256"],
                    "holdout": scored, "failures": failures,
                    "status": "rejected" if failures else "awaiting_user_review"}
        with db:
            db.execute("UPDATE holdouts SET evidence=? WHERE selection=?", (canonical(evidence), selection))
    return evidence


def _read_receipt(db, selection):
    row = db.execute("SELECT evidence,review FROM holdouts WHERE selection=?", (selection,)).fetchone()
    if row is None:
        raise ValueError("unknown selection")
    evidence, review = row
    if evidence is None:
        return {"selection_sha256": selection, "status": "consumed_without_result"}
    return {"evidence": json.loads(evidence), "review": json.loads(review) if review else None}


def _review(db, args):
    with db:
        db.execute("BEGIN IMMEDIATE")
        receipt = _read_receipt(db, args.selection)
        evidence = receipt.get("evidence", {})
        if evidence.get("status") != "awaiting_user_review" or receipt.get("review") is not None:
            raise ValueError("selection has no pending configuration review")
        if digest(evidence) != args.evidence or not args.reviewer.strip():
            raise ValueError("review requires the exact evidence fingerprint and a reviewer name")
        review = {"decision": args.decision, "reviewer": args.reviewer.strip(),
                  "evidence_sha256": args.evidence}
        db.execute("UPDATE holdouts SET review=? WHERE selection=?", (canonical(review), args.selection))
        return {"evidence": evidence, "review": review}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    select = commands.add_parser("select", help="score training and validation only")
    final = commands.add_parser("holdout", help="consume the frozen holdout once")
    for command in (select, final):
        command.add_argument("manifest", type=Path)
        command.add_argument("development", type=Path)
    final.add_argument("holdout", type=Path)
    show = commands.add_parser("show", help="read a holdout receipt without replaying")
    review = commands.add_parser("review", help="record a user's manual configuration decision")
    for command in (final, show, review):
        command.add_argument("--ledger", type=Path, required=True)
        command.add_argument("--selection", required=True)
    review.add_argument("--evidence", required=True)
    review.add_argument("--reviewer", required=True)
    review.add_argument("--decision", choices=["approve", "reject"], required=True)

    args = parser.parse_args(argv)
    try:
        if args.command == "select":
            report, *_ = _selection(args.manifest, args.development)
            result = {"selection_sha256": digest(report), "selection": report}
        elif args.command == "holdout":
            evidence = _holdout(args)
            result = {"evidence_sha256": digest(evidence), "evidence": evidence}
        else:
            with closing(_connect(args.ledger)) as db:
                result = _review(db, args) if args.command == "review" else _read_receipt(db, args.selection)
            if "evidence" in result:
                result["evidence_sha256"] = digest(result["evidence"])
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    except (ValueError, OverflowError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
