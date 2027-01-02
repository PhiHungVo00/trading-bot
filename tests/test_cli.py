import json
import sqlite3
from contextlib import closing
import subprocess
import sys

from tradebot import cli


def test_zero_install_module_entrypoint():
    run = subprocess.run([sys.executable, "-m", "tradebot", "demo", "--json"], capture_output=True, text=True, check=True)
    result = json.loads(run.stdout)
    assert result["mode"] == "backtest" and result["data_source"] == "synthetic_demo"
    assert len(result["equity_curve"]) == 240
    assert result["trades"] and result["total_fees"] > 0


def test_bad_strategy_and_missing_csv(capsys, tmp_path):
    assert cli.main(["demo", "--strategy", "sma", "--fast", "100"]) == 2
    assert "fast" in capsys.readouterr().err
    assert cli.main(["backtest", "--csv", str(tmp_path / "missing.csv")]) == 2


def test_persistent_paper_lifecycle(tmp_path, capsys):
    db = str(tmp_path / "ledger.sqlite")
    def call(*args):
        assert cli.main([*args, "--db", db, "--json"]) == 0
        return json.loads(capsys.readouterr().out)
    original = call("paper")
    repeat = call("paper")
    assert original["trade_count"] > 0
    assert original["trade_count"] == repeat["trade_count"]
    assert original["final_equity"] == repeat["final_equity"]
    assert call("halt")["halted"] is True
    assert call("status")["halted"] is True
    assert call("resume")["halted"] is False


def test_fetch_wont_clobber_existing_file(tmp_path):
    target = tmp_path / "my.csv"
    target.write_text("user-owned", encoding="utf-8")
    assert cli.main(["fetch", "--out", str(target)]) == 2
    assert target.read_text() == "user-owned"


def test_bounded_watch_uses_only_public_feed_and_never_double_fills(tmp_path, monkeypatch, capsys):
    import tradebot.data
    monkeypatch.setattr(tradebot.data, "fetch_candles", lambda *args: tradebot.data.load_demo())
    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    assert cli.main(["watch", "--cycles", "2", "--db", str(tmp_path / "watch.sqlite"), "--json"]) == 0
    first, second = map(json.loads, capsys.readouterr().out.splitlines())
    assert first["trade_count"] == second["trade_count"] == 0
    assert first["final_equity"] == second["final_equity"] == 10_000
    assert second["processed_bars"] == 0


def test_status_does_not_create_db(tmp_path):
    nonexistent = tmp_path / "missing.sqlite"
    assert cli.main(["status", "--db", str(nonexistent)]) == 2
    assert not nonexistent.exists()


def test_watch_gap_fails_without_persisting_new_bars(tmp_path, capsys, monkeypatch):
    import tradebot.data
    bars = tradebot.data.load_demo()
    polls = iter([bars[:2], bars[3:5]])
    monkeypatch.setattr(tradebot.data, "fetch_candles", lambda *_: next(polls))
    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    db = str(tmp_path / "watch.sqlite")
    assert cli.main(["watch", "--cycles", "2", "--db", db, "--json"]) == 2
    first = json.loads(capsys.readouterr().out)
    assert cli.main(["status", "--db", db, "--json"]) == 0
    final = json.loads(capsys.readouterr().out)
    assert final["last_timestamp"] == first["last_timestamp"]
    assert final["trade_count"] == 0


def test_csv_report_labels_supplied_data_not_live(tmp_path, capsys):
    from tradebot.data import load_demo, save_csv
    sample = tmp_path / "submitted.csv"
    save_csv(load_demo(), sample)
    assert cli.main(["backtest", "--csv", str(sample), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["mode"] == "backtest" and report["data_source"] == "user_csv"


def test_legacy_forward_watch_preflight_preserves_booked_data_and_never_fetches(tmp_path, monkeypatch, capsys):
    from tradebot import data
    from tradebot.paper import run_paper
    from tradebot.strategy import BuyAndHold

    ledger = tmp_path / "legacy.sqlite"
    bars = data.load_demo()[:3]
    identity = json.dumps({"name": "buy-and-hold", "params": {}, "feed": "public:1h"},
                          sort_keys=True, separators=(",", ":"))
    options = dict(symbol="BTCUSDT", strategy_id=identity, interval_seconds=3600, warmup=True)
    run_paper(bars[:1], BuyAndHold(), ledger, as_of=bars[1].timestamp, **options)
    booked = run_paper(bars[1:2], BuyAndHold(), ledger, as_of=bars[2].timestamp, **options)
    assert booked["trade_count"] == 1
    # Exact old v1 table layout, with a deliberately retained synthetic fill.
    with closing(sqlite3.connect(ledger)) as conn, conn:
        conn.execute("DROP TABLE paper_forward_receipts")
        conn.execute("ALTER TABLE paper_account DROP COLUMN last_receipt")
        conn.execute("ALTER TABLE paper_account DROP COLUMN manual_intervention_at")
        conn.execute("PRAGMA user_version=1")
    calls = []
    def forbidden_fetch(*args):
        calls.append(args)
        raise RuntimeError("fixture provider must not be called")
    monkeypatch.setattr(data, "fetch_candles", forbidden_fetch)

    def read(*args):
        assert cli.main([*args, "--db", str(ledger), "--json"]) == 0
        return json.loads(capsys.readouterr().out)
    def reject_without_fetch():
        original_bytes = ledger.read_bytes()
        assert cli.main(["watch", "--strategy", "buy-and-hold", "--cycles", "1",
                         "--db", str(ledger), "--json"]) == 2
        output = capsys.readouterr()
        assert not calls
        assert "legacy forward ledger has no receipt timestamps" in output.err
        assert "preserve it" in output.err and "new paper database" in output.err
        assert not output.out
        assert ledger.read_bytes() == original_bytes

    before = read("status")
    assert before["forward_evidence_status"] == "legacy_unverified"
    assert before["trade_count"] == 1
    reject_without_fetch()
    assert read("status") == before
    assert read("halt")["kill_switch"] is True
    resumed = read("resume")
    assert resumed["kill_switch"] is False
    assert resumed["forward_evidence_status"] == "legacy_unverified"
    assert resumed["trades"] == before["trades"]
    reject_without_fetch()
    assert read("status") == resumed


def test_watch_preflight_allows_existing_v2_ledger_with_injected_feed_only(tmp_path, monkeypatch, capsys):
    from tradebot import data
    ledger = tmp_path / "forward-v2.sqlite"
    calls = []
    bars = data.load_demo()[:3]
    def synthetic_fetch(*args):
        calls.append(args)
        return bars
    monkeypatch.setattr(data, "fetch_candles", synthetic_fetch)
    args = ["watch", "--cycles", "1", "--db", str(ledger), "--json"]
    assert cli.main(args) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["forward_receipt_model"] == "scheduled_open"
    assert cli.main(args) == 0
    second = json.loads(capsys.readouterr().out)
    assert len(calls) == 2
    assert second["activation_time"] == first["activation_time"]
    assert second["processed_bars"] == 0
    assert second["trades"] == first["trades"]
