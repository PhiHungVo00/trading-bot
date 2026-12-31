"""Operator-level replay and forward-paper integration of immutable manifests."""
import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from tradebot import cli, futures_feed
from tradebot.data import load_demo, save_csv
from tradebot.experiment_runner import ConfigError, load_spec, replay
from tradebot.futures_data import FuturesDataset, save_dataset
from tradebot.futures_paper import futures_paper_status

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def manifest(kind):
    return json.loads((EXAMPLES / f"paper-experiment-{kind}.json").read_text())


def write(tmp_path, doc):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(doc))
    return path


def test_registry_executes_after_explicit_warmup_and_keeps_semantics(tmp_path):
    doc = manifest("spot")
    exp = doc["experiment"]
    exp.update(strategy={"name": "buy-and-hold", "version": 1}, warmup_bars=14)
    first = replay(load_spec(write(tmp_path, doc)), synthetic=True)
    bars = load_demo()
    entry, = first["result"]["trades"]
    assert entry["signal_timestamp"] == bars[13].timestamp.isoformat()
    assert entry["timestamp"] == bars[14].timestamp.isoformat()
    assert first["exchange_orders"] is False and first["data_source"] == "packaged_synthetic"
    assert first["result"]["initial_cash"] == 5000
    assert 0 < entry["fee"] and entry["cash_after"] == 4250
    assert first == replay(load_spec(write(tmp_path, doc)), synthetic=True)
    doc = manifest("futures")
    doc["experiment"].update(strategy={"name": "always-short", "version": 1}, warmup_bars=14)
    doc["observation_lag_seconds"] = 0
    second = replay(load_spec(write(tmp_path, doc)), synthetic=True)
    entry = second["result"]["trades"][0]
    assert entry["direction"] == -1 and entry["timestamp"] == bars[15].timestamp.isoformat()
    assert second["result"]["execution_policy"] == "observed-lag-strict-next-open"
    assert second["result"]["initial_cash"] == 10000


@pytest.mark.parametrize(("section", "key", "value"), [
    ("market", "interval", "2w"), ("market", "symbol", "../BTCUSDT"),
    ("market", "venue", "arbitrary"), ("simulation", "leverage", 12),
    ("simulation", "allocation", True), ("simulation", "api_key", "must-not-appear"),
    ("simulation", "initial_cash", 0), ("experiment", "warmup_bars", 2),
    (None, "observation_lag_seconds", 3600), (None, "observation_lag_seconds", 0.0000001),
    (None, "version", 3), (None, "live", True),
])
def test_invalid_spec_fails_closed_without_dumping_input(tmp_path, capsys, section, key, value):
    doc = manifest("futures")
    (doc[section] if section else doc)[key] = value
    path = write(tmp_path, doc)
    assert cli.main(["experiment", "validate", str(path), "--json"]) == 2
    logs = capsys.readouterr()
    assert logs.out == "" and "must-not-appear" not in logs.err


@pytest.mark.parametrize(
    "raw",
    [b"x"*65537, b"\xff", b'{"version":1,"version":2}',b"{}"],
    ids=["oversized", "invalid-utf8", "duplicate-version", "empty-object"],
)
def test_rejects_parser_edge_cases(tmp_path, raw):
    path = tmp_path / "cfg"
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        load_spec(path)


def test_canonical_run_changes_when_data_risk_or_strategy_change(tmp_path, capsys):
    doc = manifest("futures")
    doc["experiment"].update(strategy={"name":"cash","version":1}, warmup_bars=1)
    doc["market"] = {"venue":"custom", "symbol":"BTCUSDT","interval":"1h"}
    doc["simulation"]["fee_bps"] = -0.0
    path = write(tmp_path, doc)
    spec = load_spec(path)
    doc["simulation"]["fee_bps"] = 0
    assert spec.fingerprint == load_spec(write(tmp_path, doc)).fingerprint
    bars = tuple(load_demo()[:3])
    ds = FuturesDataset("BTCUSDT", "1h", bars, bars, (), venue="custom")
    data = tmp_path / "bars.json"
    save_dataset(ds, data)
    args = ["experiment", "replay", str(path), "--data", str(data), "--json"]
    assert cli.main(args) == 0
    a = json.loads(capsys.readouterr().out)
    assert a["result"]["closed_trades"] == 0 and a["result"]["win_rate"] is None
    assert a["run_config_sha256"] == spec.fingerprint
    assert len(a["dataset_sha256"]) == 64 and a["bars"] == 3
    assert cli.main(args[:-1]) == 0
    assert "total_return" in capsys.readouterr().out
    doc["simulation"]["fee_bps"] = 6
    b = replay(load_spec(write(tmp_path, doc)), data=data)
    assert (b["run_config_sha256"] != a["run_config_sha256"]
            and b["dataset_sha256"] == a["dataset_sha256"] and b["replay_sha256"] != a["replay_sha256"])
    assert b["strategy_sha256"] == a["strategy_sha256"]
    bars2 = (*bars[:-1], replace(bars[-1], volume=bars[-1].volume+1))
    save_dataset(replace(ds, trades=bars2), data)
    c = replay(load_spec(path), data=data)
    assert c["dataset_sha256"] != b["dataset_sha256"] and c["run_config_sha256"] == b["run_config_sha256"]
    doc["market"]["symbol"] = "ETHUSDT"
    with pytest.raises(ConfigError, match="do not match"):
        replay(load_spec(write(tmp_path, doc)), data=data)
    with pytest.raises(ConfigError, match="substitution"):
        replay(load_spec(path), synthetic=True)
    with pytest.raises(ConfigError, match="exactly one"):
        replay(load_spec(path), data=data, synthetic=True)


def test_spot_user_csv_replay_identifies_unverified_market_data(tmp_path, capsys):
    doc = manifest("spot")
    path = write(tmp_path, doc)
    data = tmp_path / "bars.csv"
    save_csv(load_demo()[:22], data)
    with pytest.raises(ConfigError, match="user-csv"):
        replay(load_spec(path), data=data)
    doc["market"].update(venue="user-csv", symbol="DOGEUSDT")
    doc["experiment"]["warmup_bars"] = 50
    with pytest.raises(ConfigError, match="shorter"):
        replay(load_spec(write(tmp_path, doc)), data=data)
    doc["experiment"]["warmup_bars"] = 21
    assert cli.main(["experiment","validate",str(write(tmp_path, doc)),"--json"]) == 0
    validate = json.loads(capsys.readouterr().out)
    out = replay(load_spec(path), data=data)
    assert out["bars"] == 22 and out["data_source"] == "user_csv_unverified_symbol"
    assert out["run_config_sha256"] == validate["run_config_sha256"]
    doc["market"]["symbol"] = "bad!"
    with pytest.raises(ConfigError, match="spot market"):
        load_spec(write(tmp_path, doc))
    doc["market"]["symbol"] = "DOGEUSDT"
    doc["observation_lag_seconds"] = 0
    with pytest.raises(ConfigError, match="lag"):
        load_spec(write(tmp_path, doc))


def test_paper_watch_binds_config_and_cannot_retrofill(tmp_path, monkeypatch, capsys):
    doc = manifest("futures")
    doc["experiment"].update(strategy={"name":"always-long", "version":1},warmup_bars=3)
    path = write(tmp_path, doc)
    db = tmp_path / "paper.sqlite"
    args = ["experiment","watch",str(path),"--db",str(db),"--json","--cycles","1"]
    feeds = []
    def unavailable(*args, **kwargs):
        raise AssertionError("invalid config must never reach public feed")
    monkeypatch.setattr(futures_feed, "ClosedBarFeed", unavailable)
    assert cli.main(args) == 2
    doc["market"].update(venue="binance-usdm",symbol="BTCUSDT")
    write(tmp_path, doc)
    assert cli.main([*args,"--limit","2"]) == 2
    doc["observation_lag_seconds"] = 2
    write(tmp_path, doc)
    assert cli.main(args) == 2
    assert not db.exists()
    del doc["observation_lag_seconds"]
    write(tmp_path, doc)
    capsys.readouterr()
    bars = tuple(load_demo()[:6])
    # Synthetic transport, real opened/closed ledger; no network access.
    polls = iter([bars[:3], bars[2:6], bars[2:6], bars[2:6]])
    class Feed:
        def __init__(self, *args, **kwargs):
            feeds.append((args, kwargs))
        def poll(self):
            window = next(polls)
            end = window[-1].timestamp + timedelta(hours=1)
            return SimpleNamespace(status="updated", observed_at=end+timedelta(seconds=10),
                                   last_good_end=end, new_open_times=(), failure_count=0,
                                   retry_in=0, detail="test transport",
                                   dataset=FuturesDataset("BTCUSDT","1h",window,window,()))
    monkeypatch.setattr(futures_feed, "ClosedBarFeed", Feed)
    assert cli.main(args) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["exchange_orders"] is False and first["trade_count"] == 0
    assert first["run_config_sha256"] == load_spec(path).fingerprint
    assert cli.main(args) == cli.main(args) == 0
    later = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert later[0]["trade_count"] == later[1]["trade_count"] == 1
    before = futures_paper_status(db)
    assert first["run_config_sha256"] in before["strategy"]
    doc["experiment"]["warmup_bars"] = 4
    write(tmp_path, doc)
    assert cli.main(args) == 2
    assert futures_paper_status(db) == before
    assert len(feeds) == 4 and feeds[0] == (("BTCUSDT","1h"), {"lookback":240})
