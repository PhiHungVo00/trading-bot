from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import sqlite3
from threading import Event
from types import SimpleNamespace

import pytest

from tradebot import paper_supervisor as s
from tradebot.futures_data import FuturesDataset
from tradebot.futures_paper import LedgerInputError, futures_paper_status
from tradebot.models import Candle


def test_validation_and_independent_defaults():
    config = s.validate_config({})
    config["markets"].pop()
    assert s.validate_config({})["markets"] == ["BTCUSDT", "ETHUSDT"]
    assert s.validate_config({"markets": ["ethusdt"]})["markets"] == ["ETHUSDT"]


@pytest.mark.parametrize("bad", [None, {"script": "anything"}, {"markets": "BTCUSDT"},
        {"markets": []}, {"markets": ["btcusdt", "BTCUSDT"]}, {"markets": ["../USDT"]},
        {"markets": ["BTCUSDT"] * 9}, {"interval": "1s"}, {"strategy": "live"},
        {"lookback": False}, {"poll_seconds": 1}, {"event_limit": 2001}, {"fast": 24},
        {"strategy": "trend", "lookback": 12}, {"allocation": 2}, {"initial_cash": -1},
        {"leverage": "1"}, {"fee_bps": float("inf")}, {"slippage_bps": -1}])
def test_refuses_bad_settings_before_creating_files(tmp_path, bad):
    root = tmp_path / "new"
    with pytest.raises(ValueError):
        s.initialize(root, bad)
    assert not root.exists()


def test_read_only_and_idempotent_control(tmp_path):
    with pytest.raises(sqlite3.OperationalError):
        s.status(tmp_path)
    assert not list(tmp_path.iterdir())
    out = s.initialize(tmp_path, {"event_limit": 10})
    assert out["configurable"] and not out["enabled"] and out["worker"] == "offline" and not out["exchange_orders"]
    assert s.set_enabled(tmp_path, False) == out
    with pytest.raises(ValueError):
        s.initialize(tmp_path, {})
    with pytest.raises(ValueError):
        s.set_enabled(tmp_path, "yes")
    for _ in range(7):
        s.set_enabled(tmp_path, True)
        out = s.set_enabled(tmp_path, False)
    assert out["generation"] == 14 and not out["configurable"] and len(out["events"]) == 10
    assert out["events"][0]["state"] == "stop_requested" and not out["enabled"]
    assert {m["ledger"] for m in out["markets"]} == {"BTCUSDT.sqlite", "ETHUSDT.sqlite"}


def test_no_orphan_adoption(tmp_path):
    (tmp_path / "ETHUSDT.sqlite").touch()
    with pytest.raises(ValueError, match="existing market ledger"):
        s.initialize(tmp_path, {})


def test_crash_stale_and_single_worker(tmp_path, monkeypatch):
    s.initialize(tmp_path, {})
    with s._ownership(tmp_path), pytest.raises(RuntimeError, match="worker lock"):
        s.serve(tmp_path, cycles=1)
    with s._db(tmp_path) as db:
        db.execute("UPDATE session SET heartbeat=1,worker='polling'")
    assert s.status(tmp_path)["worker"] == "stale"
    with s._db(tmp_path) as db:
        db.execute("UPDATE session SET heartbeat=NULL")
    assert s.status(tmp_path)["worker"] == "stale"
    monkeypatch.setattr(s.ClosedBarFeed, "poll", lambda self: pytest.fail("network while paused"))
    assert s.serve(tmp_path, cycles=1)["worker"] == "offline"
    with pytest.raises(ValueError):
        s.serve(tmp_path, cycles=-1)


T = datetime(2026, 1, 1, tzinfo=timezone.utc)


def data(name, advance=0):
    bars = tuple(Candle(T + timedelta(hours=k), 100+k, 101+k, 99+k, 100+k, 10)
                 for k in range(advance, 2+advance))
    return FuturesDataset(name, "1h", bars, bars, (), "synthetic")


def poll(name, mode="warming", advance=0, delay=0):
    return SimpleNamespace(status=mode, retry_in=delay, dataset=data(name, advance),
                           observed_at=T + timedelta(hours=2+advance, seconds=10))


def test_two_real_paper_ledgers_recover_and_block_only_gap(tmp_path, monkeypatch):
    s.initialize(tmp_path, {"interval": "1h", "lookback": 2, "initial_cash": 1200,
                             "strategy": "always-long", "event_limit": 10})
    s.set_enabled(tmp_path, True)
    advance = [0, 0]
    monkeypatch.setattr(s.ClosedBarFeed, "poll", lambda self: poll(self.symbol,
                        advance=advance[self.symbol == "ETHUSDT"]))
    for offset in ((0, 0), (0, 0), (1, 1), (2, 2), (9, 3)):
        advance[:] = offset
        state = s.serve(tmp_path, cycles=1)
    m1, m2 = state["markets"]
    assert m1["blocked"] and m1["state"] == "gap" and not m2["blocked"]
    for m in (m1, m2):
        report = futures_paper_status(tmp_path / m["ledger"])
        assert report["trade_count"] == 1 and report["initial_cash"] == 1200
    before = futures_paper_status(tmp_path / m1["ledger"])
    advance[:] = [0, 4]
    s.serve(tmp_path, cycles=1)
    assert futures_paper_status(tmp_path / m1["ledger"]) == before
    assert s.set_enabled(tmp_path, False)["markets"][0]["blocked"]


def test_epoch_change_during_fetch_discards_result(tmp_path, monkeypatch):
    s.initialize(tmp_path, {"markets": ["BTCUSDT"]})
    s.set_enabled(tmp_path, True)
    entered, release = Event(), Event()
    def waiting(feed):
        entered.set()
        assert release.wait(5)
        return poll(feed.symbol)
    monkeypatch.setattr(s.ClosedBarFeed, "poll", waiting)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(s.serve, tmp_path, cycles=1)
        try:
            assert entered.wait(5)
            assert s.status(tmp_path)["worker"] == "polling"
            s.set_enabled(tmp_path, False)
            s.set_enabled(tmp_path, True)
        finally:
            release.set()
        state = future.result(timeout=5)
    assert state["markets"][0]["state"] == "waiting"
    assert not (tmp_path / "BTCUSDT.sqlite").exists()


@pytest.mark.parametrize("scenario,state,blocked", [
    ("error","error",False), ("stale","stale",False), ("backoff","backoff",False),
    ("revision","revision",True), ("blocked","blocked",True), ("unknown","worker_error",True),
    ("bad-delay","worker_error",True), ("alarm","worker_error",True), ("empty","ledger_rejected",True),
    ("nonstandard-rejection","ledger_rejected",True), ("risk","risk_halted",False)])
def test_states_and_redaction(tmp_path, monkeypatch, scenario, state, blocked):
    s.initialize(tmp_path, {"markets": ["BTCUSDT"]})
    s.set_enabled(tmp_path, True)
    def fake(feed):
        if scenario == "alarm":
            raise OSError("do-not-log-upstream-text")
        response = poll(feed.symbol)
        if scenario == "bad-delay":
            response.retry_in = float("nan")
        elif scenario == "empty":
            response.dataset = None
        elif scenario not in {"nonstandard-rejection", "risk"}:
            response.status = scenario
        return response
    monkeypatch.setattr(s.ClosedBarFeed, "poll", fake)
    if scenario == "nonstandard-rejection":
        def reject(*args, **kwargs):
            raise LedgerInputError("conflict", "do-not-log-upstream-text")
        monkeypatch.setattr(s, "run_futures_paper", reject)
    if scenario == "risk":
        monkeypatch.setattr(s, "run_futures_paper", lambda *a, **kw: {"risk_halted": True})
    result = s.serve(tmp_path, cycles=1)
    assert (result["markets"][0]["state"], result["markets"][0]["blocked"]) == (state, blocked)
    assert "do-not-log-upstream-text" not in json.dumps(result)


def test_retry_and_poll_floor(tmp_path, monkeypatch):
    s.initialize(tmp_path, {"markets":["BTCUSDT"], "poll_seconds":10})
    s.set_enabled(tmp_path, True)
    timer = [0]
    tries = []
    monkeypatch.setattr(s.time, "monotonic", lambda: timer[0])
    monkeypatch.setattr(s.time, "sleep", lambda secs: timer.__setitem__(0, timer[0]+secs))
    def fake(feed):
        tries.append(timer[0])
        return poll(feed.symbol, mode="backoff", delay=15)
    monkeypatch.setattr(s.ClosedBarFeed, "poll", fake)
    s.serve(tmp_path, cycles=17)
    assert tries == [0, 15]


def test_cli_full_lifecycle_no_network(tmp_path, capsys, monkeypatch):
    config = tmp_path / "chosen.json"
    config.write_text('{"markets":["ETHUSDT"], "poll_seconds":15}', encoding="utf-8")
    args = ["--root", str(tmp_path / "session")]
    for command in (["init","--config",str(config)],["status"],["start"],["stop"],["run","--cycles","1"]):
        assert s.main([*args,*command]) == 0
        assert json.loads(capsys.readouterr().out)["config"]["markets"] == ["ETHUSDT"]
    assert s.main([*args,"init"]) == 2
    monkeypatch.setattr(s, "serve", lambda *a, **kw: (_ for _ in ()).throw(KeyboardInterrupt))
    assert s.main([*args,"run"]) == 130


def test_configure_atomic_before_first_start(tmp_path):
    s.initialize(tmp_path, {})
    out = s.configure(tmp_path, {"markets": ["ADAUSDT"]})
    assert [m["symbol"] for m in out["markets"]] == ["ADAUSDT"]
    assert out["events"][0]["state"] == "configured"
    assert s.configure(tmp_path, {"markets": ["ADAUSDT"]}) == out
    unsafe = tmp_path / "ETHUSDT.sqlite"
    unsafe.write_bytes(b"keep me")
    with pytest.raises(ValueError):
        s.configure(tmp_path, {"markets":["ETHUSDT"]})
    assert unsafe.read_bytes() == b"keep me"
    assert s.status(tmp_path) == out
    s.set_enabled(tmp_path, True)
    with pytest.raises(ValueError):
        s.configure(tmp_path, {})
    s.set_enabled(tmp_path, False)
    with pytest.raises(ValueError):
        s.configure(tmp_path, {})


def test_running_idle_worker_takes_final_config(tmp_path, monkeypatch, capsys):
    s.initialize(tmp_path, {})
    chosen = tmp_path / "config.json"
    chosen.write_text('{"markets":["ETHUSDT"], "interval":"1h", "initial_cash":1750}')
    def make_ready(_):
        assert s.main(["--root",str(tmp_path),"configure","--config",str(chosen)]) == 0
        capsys.readouterr()
        s.set_enabled(tmp_path,True)
    monkeypatch.setattr(s.time, "sleep", make_ready)
    monkeypatch.setattr(s.ClosedBarFeed,"poll",lambda self: poll(self.symbol))
    end = s.serve(tmp_path, cycles=2)
    assert end["markets"][0]["state"] == "warming"
    assert futures_paper_status(tmp_path/"ETHUSDT.sqlite")["initial_cash"] == 1750
    assert not (tmp_path/"BTCUSDT.sqlite").exists()
