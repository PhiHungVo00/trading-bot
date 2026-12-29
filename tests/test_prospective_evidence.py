"""All prices, timestamps at the gate, and custody references here are synthetic."""
import json
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest

from tradebot import prospective_evidence as evidence
from tradebot.candidate_gate import digest
from tradebot.futures_data import FundingEvent, FuturesDataset, save_dataset
from tradebot.models import Candle
from tradebot.robustness import dataset_hash

START = datetime(2099, 2, 1, tzinfo=UTC)
STEP = timedelta(hours=1)
WARMUP = START - 30 * STEP
END = START + timedelta(days=30)
REGISTERED = WARMUP - timedelta(days=3)


def stamp(value):
    return value.isoformat()


def frozen(**changes):
    plan = {"schema": 1, "strategy": "sma-8-24", "symbol": "BTCUSDT", "interval": "1h",
            "start": stamp(START), "end": stamp(END), "initial_cash": 10000.0,
            "allocation": .1, "fee_bps": 5.0, "slippage_bps": 5.0, **changes}
    engine = "e" * 64
    protocol = {
        "allowlisted_strategies": ["sma-8-24","trend-8","trend-20","reversal-5"],
        "automatic_activation": False,
        "cost_multipliers": [1,2],
        "fee_and_slippage_bps_minimum_each_side": 5,
        "forced_terminal_close_included": True,
        "leverage": 1,
        "liquidations_allowed": 0,
        "max_entry_allocation": 0.1,
        "max_sampled_drawdown": 0.1,
        "max_sampled_gross_mark_equity_proxy": 0.2,
        "min_bar_exposure_coverage": 0.1,
        "min_nonterminal_closed_both_costs": 100,
        "minimum_days": 30,
        "moving_block_lengths": [5,10],
        "moving_block_mean_p05_strictly_positive": True,
        "moving_block_repetitions": 1000,
        "moving_block_seed": 90,
        "moving_block_win_p05_floor": 0.8,
        "observed_target_both_costs": 0.9,
        "risk_halts_allowed": 0,
        "schema": "paper-winrate90-v1",
        "terminal_closes_excluded_from_minimum": True,
        "warmup_bars": 30,
        "wilson_one_sided_iid_reference": 0.95,
        "wilson_reference_floor": 0.85,
    }
    return {"plan_id": digest({"plan": plan, "engine": engine, "protocol": protocol}),
            "registered_at": stamp(REGISTERED - STEP), "plan": plan, "protocol": protocol,
            "engine_sha256": engine, "status": "registered_not_evaluated",
            "automatic_activation": False}


def registration(ledger):
    return evidence.register(ledger, frozen(), {
        "custodian_id": "synthetic-custodian", "source_id": "synthetic", "max_acquisition_lag_hours": 72,
    }, now=REGISTERED)


def dataset_file(path, start=WARMUP, stop=END, *, venue="synthetic", funding=True):
    rows = tuple(Candle(start + i * STEP, 100, 100, 100, 100, 0)
                 for i in range((stop - start) // STEP))
    ds = FuturesDataset("BTCUSDT", "1h", rows, rows, [
        FundingEvent(row.timestamp, 0, 100) for row in rows[::8]
    ] if funding else [], venue)
    save_dataset(ds, path)
    return ds


def custody(path, acquired=END, **changes):
    return {"source_id": "synthetic", "custodian_id": "synthetic-custodian",
            "acquired_at": stamp(acquired), "source_record_ref": "synthetic-source-1",
            "access_record_ref": "synthetic-access-1", "raw_sha256": sha256(path.read_bytes()).hexdigest(),
            **changes}


def handoff(receipt, path, **changes):
    return {"registration_sha256": receipt["registration_sha256"], "custody": custody(path),
            "anchor": {"record_ref": "synthetic-anchor-1", "published_at": stamp(REGISTERED + STEP),
                       "registration_sha256": receipt["registration_sha256"]}, **changes}


def test_synthetic_intake_is_metadata_only(tmp_path):
    ledger, path = tmp_path / "book.sqlite", tmp_path / "fixture.json"
    ds = dataset_file(path)
    receipt = registration(ledger)
    intake = evidence.intake(ledger, handoff(receipt, path), path, now=END + STEP)
    assert intake["status"] == "synthetic_fixture_only"
    assert intake["dataset_sha256"] == dataset_hash(ds)
    assert intake["custody"]["raw_sha256"] == sha256(path.read_bytes()).hexdigest()
    assert intake["coverage"]["trade_bars"] == intake["coverage"]["mark_bars"] == 750
    assert intake["coverage"]["funding_events"] == 94
    assert intake["source_authenticated"] is intake["anchor_verified"] is intake["unseen_verified"] is False
    assert "trades" not in intake and "marks" not in intake and "funding" not in intake
    with pytest.raises(ValueError, match="already"):
        evidence.intake(ledger, handoff(receipt, path), path, now=END + STEP)
    with sqlite3.connect(ledger) as db, pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("DELETE FROM reservations")


def test_development_overlap_in_both_orders_includes_warmup(tmp_path):
    path = tmp_path / "fixture.json"
    dataset_file(path, WARMUP - STEP, WARMUP + STEP)
    manifest = custody(path, WARMUP + STEP)
    first = tmp_path / "first.sqlite"
    evidence.development(first, manifest, path, now=WARMUP + STEP)
    with pytest.raises(ValueError, match="overlap"):
        registration(first)
    second = tmp_path / "second.sqlite"
    registration(second)
    with pytest.raises(ValueError, match="overlap"):
        evidence.development(second, manifest, path, now=WARMUP + STEP)
    dataset_file(path, WARMUP - STEP, WARMUP)
    evidence.development(second, custody(path, WARMUP), path, now=WARMUP)


@pytest.mark.parametrize("case, error", [
    ("early", "complete"), ("late_source", "freshness"), ("early_source", "complete"),
    ("wrong_hash", "SHA-256"), ("wrong_source", "source"), ("wrong_custodian", "custodian"),
    ("late_anchor", "precede"), ("wrong_anchor", "bind"),
    ("short_window", "exact"), ("missing_funding", "funding"), ("extra_fields", "fields"),
])
def test_intake_fails_closed_and_can_correct_manifest(tmp_path, case, error):
    ledger, path = tmp_path / "book.sqlite", tmp_path / "fixture.json"
    receipt = registration(ledger)
    dataset_file(path, stop=END - STEP if case == "short_window" else END,
                 funding=case != "missing_funding")
    manifest = handoff(receipt, path)
    now = END + timedelta(days=5)
    if case == "early":
        now = END - STEP
        manifest["custody"]["acquired_at"] = stamp(now)
    elif case == "late_source":
        manifest["custody"]["acquired_at"] = stamp(now)
    elif case == "early_source":
        manifest["custody"]["acquired_at"] = stamp(END - STEP)
    elif case == "wrong_hash":
        manifest["custody"]["raw_sha256"] = "0" * 64
    elif case == "wrong_source":
        manifest["custody"]["source_id"] = "binance-usdm"
    elif case == "wrong_custodian":
        manifest["custody"]["custodian_id"] = "other-custodian"
    elif case == "late_anchor":
        manifest["anchor"]["published_at"] = stamp(WARMUP)
    elif case == "wrong_anchor":
        manifest["anchor"]["registration_sha256"] = "0" * 64
    elif case == "extra_fields":
        manifest["unseen_verified"] = True
    with pytest.raises(ValueError, match=error):
        evidence.intake(ledger, manifest, path, now=now)
    dataset_file(path)
    evidence.intake(ledger, handoff(receipt, path), path, now=max(now, END))


def test_cli_rejects_duplicate_fields_and_runs_development(tmp_path):
    ledger, path, manifest = (tmp_path / name for name in ("book.sqlite", "fixture.json", "manifest.json"))
    start = datetime(2024, 1, 1, tzinfo=UTC)
    dataset_file(path, start, start + STEP)
    record = custody(path, start + STEP)
    command = [sys.executable, "-m", "tradebot.prospective_evidence", "development",
               "--ledger", str(ledger), "--manifest", str(manifest), "--dataset", str(path)]
    manifest.write_text(json.dumps(record), encoding="utf-8")
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    assert json.loads(result.stdout)["role"] == "development"
    manifest.write_text('{"source_id":0,' + json.dumps(record)[1:], encoding="utf-8")
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    assert result.returncode == 2 and "duplicate" in result.stderr and result.stdout == ""


@pytest.mark.parametrize("case, error", [
    ("activated", "unevaluated"), ("weak_protocol", "unevaluated"), ("wrong_plan_hash", "identity"),
    ("bad_symbol", "market"), ("short_horizon", "horizon"), ("late", "precede"),
    ("bad_policy", "freshness"), ("bad_reference", "custody reference"), ("bad_source", "unsupported source"),
    ("bad_timestamp", "UTC timestamp"), ("bad_hash", "lowercase SHA-256"),
])
def test_invalid_registration(tmp_path, case, error):
    freeze = frozen()
    policy = {"custodian_id": "synthetic-custodian", "source_id": "synthetic", "max_acquisition_lag_hours": 72}
    now = REGISTERED
    if case == "activated":
        freeze["automatic_activation"] = True
    elif case == "weak_protocol":
        freeze["protocol"]["observed_target_both_costs"] = .10
        freeze["plan_id"] = digest({"plan": freeze["plan"], "engine": freeze["engine_sha256"],
                                    "protocol": freeze["protocol"]})
    elif case == "wrong_plan_hash":
        freeze["plan_id"] = "a" * 64
    elif case == "bad_symbol":
        freeze = frozen(symbol="BTC/USD")
    elif case == "short_horizon":
        freeze = frozen(end=stamp(START + STEP))
    elif case == "late":
        now = WARMUP
    elif case == "bad_policy":
        policy["max_acquisition_lag_hours"] = True
    elif case == "bad_reference":
        policy["custodian_id"] = "invalid reference"
    elif case == "bad_source":
        policy["source_id"] = "kraken"
    elif case == "bad_timestamp":
        freeze["registered_at"] = "2099-02-01T00:00:00"
    elif case == "bad_hash":
        freeze["engine_sha256"] = "invalid"
    with pytest.raises(ValueError, match=error):
        evidence.register(tmp_path / "ledger.sqlite", freeze, policy, now=now)


def test_development_refuses_reencoded_bytes_and_unclosed_coverage(tmp_path):
    ledger, path = tmp_path / "book.sqlite", tmp_path / "fixture.json"
    ds = dataset_file(path)
    with pytest.raises(ValueError, match="coverage"):
        evidence.development(ledger, custody(path, END - STEP), path, now=END)
    evidence.development(ledger, custody(path), path, now=END)
    path.write_text(json.dumps(json.loads(path.read_bytes()), indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="already"):
        evidence.development(ledger, custody(path), path, now=END)
    assert ds.venue == "synthetic"


def test_main_register_and_intake(tmp_path, monkeypatch, capsys):
    ledger, path, manifest, freeze = (tmp_path / item for item in
                                      ("book.sqlite", "fixture.json", "manifest.json", "freeze.json"))
    def write_json(dest, obj):
        dest.write_text(json.dumps(obj), encoding="utf-8")

    dataset_file(path)
    write_json(freeze, frozen())
    write_json(manifest, {"source_id": "synthetic", "custodian_id": "synthetic-custodian",
                          "max_acquisition_lag_hours": 72})
    common = ["--ledger", str(ledger), "--manifest", str(manifest)]
    monkeypatch.setattr(evidence, "_now", lambda _: REGISTERED)
    assert evidence.main(["register", *common, "--gate-freeze", str(freeze)]) == 0
    receipt = json.loads(capsys.readouterr().out)
    write_json(manifest, handoff(receipt, path))
    monkeypatch.setattr(evidence, "_now", lambda _: END)
    args = ["intake", *common, "--dataset", str(path)]
    assert evidence.main([*args, "--ledger", str(tmp_path / "empty.sqlite")]) == 2
    assert "unknown reservation" in capsys.readouterr().err
    assert evidence.main(args) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "synthetic_fixture_only"


def test_bad_cli_input_files(tmp_path, capsys):
    ledger, path = tmp_path / "book.sqlite", tmp_path / "manifest.json"
    command = ["development", "--ledger", str(ledger), "--manifest", str(path), "--dataset", str(path)]
    for contents, error in [(None, "regular"), (b" " * 65537, "byte limit"), (b"NaN", "nonfinite")]:
        if contents is not None:
            path.write_bytes(contents)
        assert evidence.main(command) == 2
        assert error in capsys.readouterr().err
