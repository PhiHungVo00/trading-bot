import json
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
