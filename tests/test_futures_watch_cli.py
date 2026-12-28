"""Watch wiring: fake public responses drive actual persistent paper ledger."""
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import pytest

from tradebot import cli, futures_feed
from tradebot.futures_data import FuturesDataset
from tradebot.models import Candle


BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)


def dataset(first, stop, *, adjustment=0):
    bars = []
    for i in range(first, stop):
        price = 100 + i + adjustment
        bars.append(Candle(BASE + i * HOUR, price, price, price, price, 0))
    # Patch the feed, not the ledger. These numbers and observations are synthetic.
    return FuturesDataset("BTCUSDT", "1h", bars, bars, (), "synthetic")


def poll(status, data=None, *, at=6, retry=0):
    observed = BASE + at * HOUR + timedelta(seconds=10)
    return SimpleNamespace(status=status, dataset=data, observed_at=observed,
                           new_open_times=() if data is None or status != "updated" else (data.trades[-1].timestamp,),
                           last_good_end=data.trades[-1].timestamp+HOUR if data else None,
                           retry_in=retry, failure_count=0 if data else 1, detail="fixture")


def fake_feed(monkeypatch, polls):
    calls, sleeps = [], []
    queue = iter(polls)
    class Feed:
        def __init__(self, *args, **kwargs):
            calls.append((args, kwargs))

        def poll(self):
            return next(queue)
    monkeypatch.setattr(futures_feed, "ClosedBarFeed", Feed)
    from tradebot import futures_watch_cli
    monkeypatch.setattr(futures_watch_cli.time, "sleep", sleeps.append)
    return calls, sleeps


def watch_args(path, *extra):
    return ["futures", "watch", "--db", str(path), "--symbol", "BTCUSDT", "--interval", "1h", "--json", *extra]


def records(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_warmup_wait_open_restart_without_duplicate(tmp_path, monkeypatch, capsys):
    path = tmp_path / "futures.sqlite"
    fake_feed(monkeypatch, [poll("warming", dataset(0, 5), at=5),
                           poll("unchanged", dataset(0, 5), at=5),
                           poll("updated", dataset(1, 7), at=7)])
    assert cli.main(watch_args(path, "--cycles", "3", "--strategy", "always-long")) == 0
    first, waiting, third = records(capsys)
    assert first["feed_status"] == "warming" and first["trade_count"] == 0
    assert waiting["feed_status"] == "unchanged"
    assert third["feed_status"] == "updated" and third["trade_count"] == 1
    assert third["money"] == "simulated" and third["exchange_orders"] is False
    assert "equity_curve" not in third and "trades" not in third
    fake_feed(monkeypatch, [poll("warming", dataset(1, 7), at=7)])
    assert cli.main(watch_args(path, "--cycles", "1", "--strategy", "always-long")) == 0
    assert records(capsys)[0]["trade_count"] == 1
    assert cli.main(["futures", "status", "--db", str(path), "--json"]) == 0
    result = records(capsys)[0]
    assert result["trade_count"] == 1 and len(result["trades"]) == 1
    assert datetime.fromisoformat(result["trades"][0]["timestamp"]) == BASE + 6*HOUR


@pytest.mark.parametrize(("first", "stop", "adjustment", "rejection"), [
    (5, 8, 0, "gap"),       # Adjacent windows share no bars.
    (6, 9, 0, "gap"),       # At least one candle is missing.
    (1, 4, 0, "stale"),     # The window ends before the latest saved bar.
    (4, 8, 1, "revision"),  # The overlapping candle changed.
])
def test_restart_reconciles_persisted_market_data(tmp_path, monkeypatch, capsys,
                                                  first, stop, adjustment, rejection):
    path = tmp_path / "simulated.sqlite"
    args = watch_args(path, "--cycles", "1", "--strategy", "always-long")
    status_args = ["futures", "status", "--db", str(path), "--json"]
    fake_feed(monkeypatch, [poll("warming", dataset(0, 5), at=5)])
    assert cli.main(args) == 0
    assert cli.main(status_args) == 0
    before = records(capsys)[-1]

    # A fresh feed has no in-memory watermark. SQLite must check the overlap.
    rejected = dataset(first, stop, adjustment=adjustment)
    fake_feed(monkeypatch, [poll("warming", rejected, at=max(stop, 8))])
    assert cli.main(args) == 2
    denied = records(capsys)[-1]
    assert denied["ledger_rejection"] == rejection
    assert not denied["ledger_validated"] and not denied["ledger_updated"]
    assert cli.main(status_args) == 0
    assert records(capsys)[-1] == before

    fake_feed(monkeypatch, [poll("warming", dataset(4, 9), at=9)])
    assert cli.main(args) == 0
    recovered = records(capsys)[-1]
    assert recovered["trade_count"] == 1
    assert datetime.fromisoformat(recovered["next_intent"]["eligible_open"]) == BASE + 10*HOUR
    assert cli.main(status_args) == 0
    fill = records(capsys)[-1]["trades"][0]
    assert datetime.fromisoformat(fill["timestamp"]) == BASE + 6*HOUR


def test_default_cash_and_reject_changed_strategy(tmp_path, monkeypatch, capsys):
    path = tmp_path / "account.sqlite"
    fake_feed(monkeypatch, [poll("warming", dataset(0, 5), at=5), poll("updated", dataset(1, 7), at=7)])
    assert cli.main(watch_args(path, "--cycles", "2")) == 0
    result = records(capsys)[-1]
    assert result["strategy"] == "cash" and result["trade_count"] == 0 and result["final_equity"] == 10_000
    fake_feed(monkeypatch, [poll("warming", dataset(1, 7), at=7)])
    assert cli.main(watch_args(path, "--cycles", "1", "--strategy", "always-short")) == 2
    assert cli.main(["futures", "status", "--db", str(path), "--json"]) == 0
    assert records(capsys)[-1]["trade_count"] == 0


def test_transient_feed_waits_then_recovers(tmp_path, monkeypatch, capsys):
    path = tmp_path / "account.sqlite"
    _, sleeps = fake_feed(monkeypatch, [poll("error", retry=20), poll("warming", dataset(0, 5), at=5)])
    assert cli.main(watch_args(path, "--cycles", "2", "--every", "5")) == 0
    assert sleeps == [20]
    first, last = records(capsys)
    assert first["feed_status"] == "error" and not first["ledger_updated"]
    assert last["feed_status"] == "warming" and last["trade_count"] == 0


@pytest.mark.parametrize("status", ["gap", "revision", "blocked"])
def test_untrustworthy_feed_stops_without_creating_account(tmp_path, monkeypatch, status, capsys):
    path = tmp_path / "never.sqlite"
    _, sleeps = fake_feed(monkeypatch, [poll(status, retry=60)])
    assert cli.main(watch_args(path, "--cycles", "9")) == 2
    assert records(capsys)[0]["feed_status"] == status
    assert not path.exists() and sleeps == []


def test_bounded_unhealthy_run_returns_nonzero(tmp_path, monkeypatch, capsys):
    path = tmp_path / "never.sqlite"
    fake_feed(monkeypatch, [poll("stale", retry=90)])
    assert cli.main(watch_args(path, "--cycles", "1")) == 2
    assert records(capsys)[0]["feed_status"] == "stale" and not path.exists()


def test_invalid_watcher_does_not_connect(tmp_path, monkeypatch):
    calls, _ = fake_feed(monkeypatch, [])
    p = tmp_path / "absent.sqlite"
    assert cli.main(watch_args(p, "--every", "nan")) == 2
    assert cli.main(watch_args(p, "--every", "4.99")) == 2
    assert cli.main(watch_args(p, "--cycles", "-1")) == 2
    assert cli.main(watch_args(p, "--leverage", "100")) == 2
    assert cli.main(watch_args(p, "--strategy", "trend", "--slow", "2", "--fast", "3")) == 2
    assert not calls and not p.exists()


def test_status_nonexistent_is_read_only(tmp_path):
    p = tmp_path / "absent.sqlite"
    assert cli.main(["futures", "status", "--db", str(p)]) == 2
    assert not p.exists()


def test_manual_halt_and_resume_are_local(tmp_path, monkeypatch, capsys):
    path = tmp_path / "account.sqlite"
    fake_feed(monkeypatch, [poll("warming", dataset(0, 5), at=5)])
    assert cli.main(watch_args(path, "--cycles", "1", "--strategy", "always-long")) == 0
    assert cli.main(["futures", "halt", "--db", str(path), "--json"]) == 0
    assert cli.main(["futures", "resume", "--db", str(path), "--json"]) == 0
    _, stopped, resumed = records(capsys)
    assert stopped["manual_halted"] and not resumed["manual_halted"]
    assert stopped["exchange_orders"] is False and resumed["trade_count"] == 0


def test_runner_appends_paper_json_and_separate_errors(tmp_path, monkeypatch):
    from scripts import run_futures_paper
    log = tmp_path / "run.ndjson"
    db = tmp_path / "run.sqlite"
    calls = []
    def child(command, **opts):
        calls.append((command, opts))
        assert command[1:5] == ["-u", "-m", "tradebot", "futures"]
        assert command[5:7] == ["watch", "--json"]
        assert command[command.index("--strategy")+1] == "cash"
        assert opts["check"] is False and not opts.get("shell")
        opts["stdout"].write('{"money":"simulated"}\n')
        opts["stderr"].write("fixture\n")
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(run_futures_paper.subprocess, "run", child)
    for _ in range(2):
        assert run_futures_paper.main(["--db", str(db), "--log", str(log), "--cycles", "1"]) == 0
    assert len(calls) == 2 and log.read_text().count('{"money":"simulated"}') == 2
    assert log.with_name(log.name+".errors.log").read_text() == "fixture\nfixture\n"
    with pytest.raises(SystemExit):
        run_futures_paper.main(["--db", str(log), "--log", str(log)])
