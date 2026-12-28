from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
import sqlite3

import pytest

from examples.make_candidate_gate_fixture import BOUNDARY, STOP, fixture
from tradebot import candidate_gate as gate
from tradebot.futures_data import save_dataset


@pytest.fixture
def inputs(tmp_path):
    example = Path(__file__).resolve().parents[1] / "examples" / "candidate_gate.json"
    manifest, development, holdout, ledger = (tmp_path / name for name in (
        "manifest.json", "development.json", "holdout.json", "ledger.sqlite"))
    manifest.write_bytes(example.read_bytes())
    save_dataset(fixture(0, BOUNDARY), development)
    save_dataset(fixture(BOUNDARY, STOP), holdout)
    return manifest, development, holdout, ledger


def select(inputs, capsys):
    manifest, development, *_ = inputs
    assert gate.main(["select", str(manifest), str(development)]) == 0
    return json.loads(capsys.readouterr().out)


def consume(inputs, selection):
    manifest, development, holdout, ledger = inputs
    return gate.main(["holdout", str(manifest), str(development), str(holdout),
                      "--ledger", str(ledger), "--selection", selection])


def receipt(command, inputs, selection, *extra):
    ledger = inputs[-1]
    return gate.main([command, "--ledger", str(ledger), "--selection", selection, *extra])


def modify_manifest(path, **changes):
    doc = json.loads(path.read_text())
    path.write_text(json.dumps({**doc, **changes}), encoding="utf-8")


def test_selection_reads_only_development_and_has_no_future_bar(inputs, capsys, monkeypatch):
    original_loader, original_run = gate.load_dataset, gate.run_futures
    runs = []

    def load(path):
        assert path == inputs[1]
        return original_loader(path)

    def replay(bars, target, config, **kwargs):
        runs.append((bars[-1].timestamp.isoformat(), kwargs["trade_start"].isoformat()))
        assert all(event.timestamp < bars[-1].timestamp + timedelta(days=1) for event in kwargs["funding"])
        assert kwargs["observation_lag"].total_seconds() == 0
        return original_run(bars, target, config, **kwargs)

    monkeypatch.setattr(gate, "load_dataset", load)
    monkeypatch.setattr(gate, "run_futures", replay)
    selected = select(inputs, capsys)
    assert selected == select(inputs, capsys)
    report = selected["selection"]
    assert report["selected_candidate"] is not None
    assert report["train"]["sample_count"] == 80
    train_runs, validation_runs = runs[:4], runs[4:8]
    assert all(last < report["validation"]["start"] for last, _ in train_runs)
    assert all(last < report["holdout_start"] and start == report["validation"]["start"]
               for last, start in validation_runs)
    assert set(report["validation"]["scores"]) == {"cash", "incumbent", *report["failures"]}
    assert not inputs[-1].exists()

    # Rewrite only validation prices and confirm training evidence is identical.
    data = original_loader(inputs[1])
    cutoff = report["validation"]["start"]
    changed = tuple(replace(bar, close=bar.high) if bar.timestamp.isoformat() >= cutoff else bar
                    for bar in data.trades)
    save_dataset(replace(data, trades=changed), inputs[1])
    other = select(inputs, capsys)
    assert selected["selection_sha256"] != other["selection_sha256"]
    assert other["selection"]["train"] == report["train"]


def test_holdout_once_even_after_manifest_change_and_receipt_read(inputs, capsys):
    initial = select(inputs, capsys)
    key = initial["selection_sha256"]
    assert consume(inputs, key) == 0
    outcome = json.loads(capsys.readouterr().out)
    evidence = outcome["evidence"]
    assert evidence["holdout"]["sample_count"] == STOP - BOUNDARY
    winner = initial["selection"]["selected_candidate"]
    assert set(evidence["holdout"]["scores"]) == {winner, "incumbent", "cash"}
    score = evidence["holdout"]["scores"][winner]
    assert score["fees_paid"] > 0 and score["funding_events_applied"] > 0
    assert score["max_drawdown"] > 0 and score["liquidations"] == 0
    assert evidence["failures"] == ["unverified_market_provenance"]
    assert receipt("show", inputs, key) == 0
    assert json.loads(capsys.readouterr().out) == {**outcome, "review": None}

    modify_manifest(inputs[0], train_bars=81, holdout_sha256="a" * 64)
    changed = select(inputs, capsys)["selection_sha256"]
    assert key != changed
    with pytest.raises(SystemExit):
        consume(inputs, changed)
    assert "already consumed" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        receipt("review", inputs, key, "--evidence", outcome["evidence_sha256"],
                "--reviewer", "reviewer", "--decision", "approve")
    assert "no pending" in capsys.readouterr().err


def test_wrong_selection_leaves_holdout_untouched_then_failed_attempt_consumes(inputs, capsys):
    key = select(inputs, capsys)["selection_sha256"]
    inputs[2].unlink()
    with pytest.raises(SystemExit):
        consume(inputs, "bad")
    assert "frozen development" in capsys.readouterr().err
    assert not inputs[-1].exists()

    with pytest.raises(SystemExit):
        consume(inputs, key)
    assert "No such file" in capsys.readouterr().err
    assert receipt("show", inputs, key) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "consumed_without_result"
    save_dataset(fixture(BOUNDARY, STOP), inputs[2])
    with pytest.raises(SystemExit):
        consume(inputs, key)
    assert "already consumed" in capsys.readouterr().err


@pytest.mark.parametrize("series,error", [
    (fixture(BOUNDARY - 1, STOP), "exactly match"),
    (replace(fixture(BOUNDARY, STOP), funding=()), "fingerprint differs"),
])
def test_bad_holdout_fails_closed(inputs, capsys, series, error):
    key = select(inputs, capsys)["selection_sha256"]
    save_dataset(series, inputs[2])
    with pytest.raises(SystemExit):
        consume(inputs, key)
    assert error in capsys.readouterr().err


def test_concurrent_holdout_claim_admits_one(tmp_path):
    ledger = tmp_path / "ledger.sqlite"
    with closing(gate._connect(ledger, create=True)):
        pass

    def try_claim(selection):
        with closing(gate._connect(ledger)) as db:
            try:
                gate._claim(db, selection, "BTCUSDT", "2026-01-01", "2026-02-01", selection)
            except ValueError:
                return False
            return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(try_claim, ("first", "second"))) == [False, True]


@pytest.mark.parametrize("update,error", [
    ({"schema": True}, "schema 1"),
    ({"train_bars": 10}, "train_bars"),
    ({"candidates": []}, "1 to 12"),
    ({"warmup_bars": 6}, "execution-lag"),
    ({"execution": {}}, "explicitly"),
    ({"execution": {**gate.asdict(gate.FuturesConfig()), "fee_bps": 0}}, "positive fees"),
    ({"holdout_end": 1}, "UTC ISO"),
    ({"holdout_end": "2024-09-01"}, "UTC ISO"),
    ({"holdout_end": "2024-06-01T00:00:00Z"}, "complete holdout"),
    ({"holdout_sha256": None}, "lowercase SHA"),
    ({"holdout_sha256": "z" * 64}, "lowercase SHA"),
    ({"train_bars": 140}, "separate validation"),
])
def test_invalid_manifest(inputs, capsys, update, error):
    modify_manifest(inputs[0], **update)
    with pytest.raises(SystemExit):
        select(inputs, capsys)
    assert error in capsys.readouterr().err


def test_duplicate_keys_and_strategies_and_spot_rejected(inputs, capsys):
    path = inputs[0]
    manifest = json.loads(path.read_text())
    path.write_text('{"schema":1,"schema":1}', encoding="utf-8")
    with pytest.raises(SystemExit):
        select(inputs, capsys)
    assert "duplicate manifest" in capsys.readouterr().err
    path.write_text(json.dumps(manifest), encoding="utf-8")
    modify_manifest(path, candidates=[manifest["incumbent"]])
    with pytest.raises(SystemExit):
        select(inputs, capsys)
    assert "must be distinct" in capsys.readouterr().err
    modify_manifest(path, candidates=[{"schema_version": 1, "signal_semantics": "spot-event",
                                       "strategy": {"name": "buy-and-hold", "version": 1}}])
    with pytest.raises(SystemExit):
        select(inputs, capsys)
    assert "must use futures-target" in capsys.readouterr().err


def test_insufficient_trade_evidence_never_opens_holdout(inputs, capsys):
    modify_manifest(inputs[0], candidates=[{"schema_version": 1, "signal_semantics": "futures-target",
                                            "strategy": {"name": "always-short", "version": 1}}])
    chosen = select(inputs, capsys)
    report = chosen["selection"]
    assert report["selected_candidate"] is None
    reasons = next(iter(report["failures"].values()))["train"]
    assert "too_few_nonterminal_exits" in reasons
    with pytest.raises(SystemExit):
        consume(inputs, chosen["selection_sha256"])
    assert "no eligible candidate" in capsys.readouterr().err
    assert not inputs[-1].exists()


def test_liquidated_finalist_is_rejected_without_running_another_candidate(inputs, capsys):
    data = fixture(BOUNDARY, STOP)
    stressed = tuple(replace(bar, low=1, high=500) for bar in data.marks)
    data = replace(data, marks=stressed)
    save_dataset(data, inputs[2])
    modify_manifest(inputs[0], holdout_sha256=gate.dataset_fingerprint(data))
    selected = select(inputs, capsys)
    assert consume(inputs, selected["selection_sha256"]) == 0
    evidence = json.loads(capsys.readouterr().out)["evidence"]
    winner = selected["selection"]["selected_candidate"]
    assert evidence["holdout"]["scores"][winner]["liquidations"] == 1
    assert evidence["status"] == "rejected"
    assert {"liquidation", "risk_halt", "cash_edge"} <= set(evidence["failures"])
    assert set(evidence["holdout"]["scores"]) == {winner, "incumbent", "cash"}


def test_short_duration_with_many_hourly_bars_is_refused(inputs, capsys):
    data = fixture(0, BOUNDARY)
    hourly = tuple(replace(bar, timestamp=data.trades[0].timestamp + timedelta(hours=i))
                   for i, bar in enumerate(data.trades))
    save_dataset(replace(data, interval="1h", trades=hourly, marks=hourly, funding=()), inputs[1])
    with pytest.raises(SystemExit):
        select(inputs, capsys)
    assert "spanning 30 days" in capsys.readouterr().err


def test_empty_funding_refuses_selection(inputs, capsys):
    save_dataset(replace(fixture(0, BOUNDARY), funding=()), inputs[1])
    with pytest.raises(SystemExit):
        select(inputs, capsys)
    assert "needs recorded funding" in capsys.readouterr().err


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_review_requires_exact_evidence_and_records_only_once(inputs, capsys, decision):
    # Exercise approval plumbing with a hand-built pending receipt. Synthetic
    # replay cannot create this status.
    ledger = inputs[-1]
    key = "test-selection"
    evidence = {"status": "awaiting_user_review", "selection_sha256": key}
    original_manifest = inputs[0].read_bytes()
    with closing(gate._connect(ledger, create=True)) as db:
        gate._claim(db, key, "BTCUSDT", "2026-01-01", "2026-02-01", key)
        with db:
            db.execute("UPDATE holdouts SET evidence=? WHERE selection=?", (gate.canonical(evidence), key))
    valid = gate.digest(evidence)
    for reviewer, fingerprint in [("reviewer", "wrong"), (" ", valid)]:
        with pytest.raises(SystemExit):
            receipt("review", inputs, key, "--evidence", fingerprint, "--reviewer", reviewer,
                    "--decision", decision)
        assert "exact evidence fingerprint" in capsys.readouterr().err
    assert receipt("review", inputs, key, "--evidence", valid, "--reviewer", " reviewer ",
                   "--decision", decision) == 0
    assert json.loads(capsys.readouterr().out)["review"] == {
        "decision": decision, "reviewer": "reviewer", "evidence_sha256": valid,
    }
    with pytest.raises(SystemExit):
        receipt("review", inputs, key, "--evidence", valid, "--reviewer", "reviewer", "--decision", decision)
    assert "no pending" in capsys.readouterr().err
    assert inputs[0].read_bytes() == original_manifest


def test_unknown_receipt_and_connect_errors(inputs, capsys):
    with pytest.raises(SystemExit):
        receipt("show", inputs, "missing")
    assert not inputs[-1].exists()
    with closing(gate._connect(inputs[-1], create=True)):
        pass
    with pytest.raises(SystemExit):
        receipt("show", inputs, "missing")
    assert "unknown selection" in capsys.readouterr().err
    corrupt = inputs[2]
    with pytest.raises(sqlite3.DatabaseError):
        gate._connect(corrupt, create=True)
