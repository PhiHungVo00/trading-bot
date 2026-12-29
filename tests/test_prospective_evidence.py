"""All prices, timestamps at the gate, and custody references here are synthetic."""
import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import sqlite3
import subprocess
import sys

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
    protocol = {"schema": "paper-winrate90-v1", "warmup_bars": 30}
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
