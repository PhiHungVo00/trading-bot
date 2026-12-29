"""Read-only ledger accuracy, local HTTP boundaries, and CLI compatibility."""
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
import json
from math import fsum
import sqlite3
from threading import Thread

import pytest

from tradebot import cli
from tradebot.futures import FuturesConfig
from tradebot.futures_dashboard import create_futures_server, read_futures_snapshot, _sample_curve
from tradebot.futures_data import FuturesDataset, FundingEvent
from tradebot.futures_paper import run_futures_paper, futures_paper_status, set_futures_paper_halt
from tradebot.models import Candle


T = datetime(2026, 1, 1, tzinfo=timezone.utc)
H = timedelta(hours=1)
CFG = FuturesConfig(initial_cash=10_000, allocation=.1, leverage=2, max_drawdown=1)
KEY = '{"strategy":"trend","version":1,"fast":8,"slow":24}'


def dataset(first, stop, *, prices=None, events=(), base=T):
    prices = prices or {}
    trades = tuple(Candle(base+i*H, prices.get(i, 100), prices.get(i, 100), prices.get(i, 100), prices.get(i, 100), 0)
                   for i in range(first, stop))
    marks = tuple(Candle(c.timestamp, c.close+1, c.close+1, c.close+1, c.close+1, 0) for c in trades)
    return FuturesDataset("BTCUSDT", "1h", trades, marks, tuple(events), "synthetic")


def account(db, *, key=KEY, cash=False, base=T):
    direction = 0 if cash else 1
    run_futures_paper(dataset(0, 2, base=base), lambda _: direction, db, config=CFG, strategy_id=key, as_of=base+2.25*H)
    event1 = FundingEvent(base+3*H+timedelta(minutes=10), .0001, 102)
    event2 = FundingEvent(base+5*H+timedelta(minutes=10), -.0001, 98)
    prices = {3: 101, 4: 104, 5: 98}
    run_futures_paper(dataset(1, 4, prices=prices, events=[event1], base=base), lambda _: -direction,
                      db, config=CFG, strategy_id=key, as_of=base+4.25*H)
    return run_futures_paper(dataset(3, 6, prices=prices, events=[event1,event2], base=base), lambda _: -direction,
                             db, config=CFG, strategy_id=key, as_of=base+6.25*H)


def test_snapshot_matches_ledger_and_last_mark_without_mutation(tmp_path):
    db = tmp_path / 'paper.sqlite'
    report = account(db)
    before = db.read_bytes()
    s = read_futures_snapshot(db, now=T+6.5*H)
    assert s["schema"] == "tradebot.futures-paper-dashboard.v1"
    assert s["money"] == "simulated" and s["exchange_orders"] is False
    assert s["data_source"] == "synthetic" and s["symbol"] == "BTCUSDT"
    assert s["equity"] == report["final_equity"] and s["net_pnl"] == s["equity"]-s["initial_cash"]
    assert s["fees_paid"] == report["fees_paid"] and s["funding_net"] == report["funding_net"]
    assert s["max_drawdown"] == report["max_drawdown"]
    assert s["closed_net_pnl"] == fsum(f["net_pnl"] for f in report["trades"] if f["action"] == "close")
    assert s["open_net_contribution"] == pytest.approx(s["net_pnl"]-s["closed_net_pnl"])
    assert s["position"]["direction"] == -1 and s["position"]["mark_price"] == 99
    assert s["position"]["mark_notional"] == pytest.approx(s["position"]["quantity"]*99)
    assert s["strategy"] == {"name":"trend","version":1,"fast":8,"slow":24}
    assert s["fills"][0]["action"] == "open" and s["trade_count"] == 3 and s["closed_trades"] == 1
    assert s["last_bar_close"] == (T+6*H).isoformat()
    assert s["bar_age_seconds"] == 1800 and s["observation_age_seconds"] == 900
    assert s["freshness"] == "recent"
    assert db.read_bytes() == before and futures_paper_status(db) == account_status(report)


def account_status(r):
    return {**r, "processed_bars": 0, "skipped_bars": 0}


def test_flat_cash_stale_clock_and_manual_halt(tmp_path):
    db = tmp_path / 'cash.sqlite';account(db, cash=True, key='{"strategy":"cash","version":1}')
    recent = read_futures_snapshot(db, now=T+6.25*H)
    assert recent["net_pnl"] == 0 and recent["position"]["mark_notional"] == 0
    assert recent["win_rate"] is None and not recent["fills"]
    assert read_futures_snapshot(db, now=T+9*H)["freshness"] == "stale"
    assert read_futures_snapshot(db, now=T+5*H)["freshness"] == "clock-anomaly"
    set_futures_paper_halt(db, True, as_of=T+6.3*H)
    s=read_futures_snapshot(db, now=T+6.4*H)
    assert s["manual_halted"] and not s["risk_halted"] and s["next_intent"]["direction"] == 0


def test_readonly_missing_and_unrelated_database(tmp_path):
    missing = tmp_path / "missing.sqlite"
    with pytest.raises(FileNotFoundError):read_futures_snapshot(missing)
    assert not missing.exists()
    unrelated = tmp_path / "other.sqlite"
    with sqlite3.connect(unrelated) as c:c.execute("CREATE TABLE unrelated(secret TEXT)")
    before = unrelated.read_bytes()
    with pytest.raises(ValueError, match="not a supported futures"):
        read_futures_snapshot(unrelated)
    assert unrelated.read_bytes() == before


def test_sample_curve_keeps_endpoints_extrema_and_limit():
    result = [{"timestamp":(T+timedelta(minutes=i)).isoformat(), "equity":1_000+(9000 if i==5150 else -999 if i==4000 else 0)} for i in range(10_000)]
    sample = _sample_curve(result)
    assert len(sample) <= 800 and sample[0] == result[0] and sample[-1] == result[-1]
    assert result[5150] in sample and result[4000] in sample
    assert [p['timestamp'] for p in sample] == sorted(p['timestamp'] for p in sample)


def request(server, method="GET", path="/api/result", headers=None):
    connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    try:
        connection.request(method, path, headers=headers or {})
        res = connection.getresponse()
        return res.status, dict(res.getheaders()), res.read()
    finally:
        connection.close()


def test_real_http_snapshot_security_and_live_local_refresh(tmp_path):
    db = tmp_path / 'local-private-name.sqlite'
    key = 'strategy-secret-private-marker'
    account(db,key=key,cash=True)
    before = db.read_bytes()
    with pytest.raises(ValueError):create_futures_server(db,host="0.0.0.0")
    with create_futures_server(db) as server:
        thread = Thread(target=server.serve_forever, daemon=True);thread.start()
        try:
            status, headers, html = request(server,path="/")
            assert status == 200 and "Vua Cờ Bạc" in html.decode() and b"FUTURES" in html
            assert "default-src 'none'" in headers["Content-Security-Policy"] and "'unsafe-inline'" not in headers["Content-Security-Policy"]
            assert headers["X-Frame-Options"] == "DENY"
            status, headers, raw = request(server)
            assert status == 200 and headers["Cache-Control"] == "no-store"
            assert key.encode() not in raw and str(db).encode() not in raw and db.name.encode() not in raw
            s = json.loads(raw);assert s["strategy"] == {"name":"custom"}
            assert s["total_bars"] == 6
            assert request(server, headers={"Host":"attacker.test"})[0] == 403
            assert request(server, path="/api/result?db=other.sqlite")[0] == 404
            assert request(server, path="/../.env")[0] == 404
            for method in ("POST","PUT","PATCH","DELETE"):
                assert request(server,method=method)[0] == 405
            assert request(server,method="HEAD")[2] == b""
            assert db.read_bytes() == before
            changed = run_futures_paper(dataset(5,7,prices={5:98},events=[FundingEvent(T+5*H+timedelta(minutes=10),-.0001,98)]), lambda _:0, db,config=CFG,strategy_id=key,as_of=T+7.25*H)
            assert json.loads(request(server)[2])["total_bars"] == changed["total_bars"] == 7
            db.unlink()
            status,_,raw = request(server)
            assert status == 503 and raw == b'{"error":"snapshot unavailable"}'
            assert not db.exists()
        finally:
            server.shutdown();thread.join(timeout=5)


def test_cli_routes_to_readonly_server_and_rejects_csv(tmp_path, monkeypatch):
    from tradebot import futures_dashboard
    p=tmp_path/'paper.sqlite'
    calls=[]
    monkeypatch.setattr(futures_dashboard,"serve_futures_dashboard",lambda *a,**kw:calls.append((a,kw)))
    assert cli.main(["dashboard","--futures-db",str(p),"--port","8764"]) == 0
    assert calls == [((p,),{"host":"127.0.0.1","port":8764})]
    assert cli.main(["dashboard","--futures-db",str(p),"--csv","unused.csv"]) == 2
    assert len(calls) == 1


def test_price_chart_shows_recorded_marks_not_trade_prices_or_equity(tmp_path):
    db = tmp_path / "paper.sqlite"
    account(db)
    s = read_futures_snapshot(db, now=T+7*H)
    assert [p["price"] for p in s["price_curve"]] == [101, 101, 101, 102, 105, 99]
    assert [p["timestamp"] for p in s["price_curve"]] == [(T+i*H).isoformat() for i in range(6)]
    assert s["price_curve"][-1]["price"] == s["position"]["mark_price"]
    assert [p["open"] for p in s["price_curve"]] == [101, 101, 101, 102, 105, 99]
    assert all(set(p) == {"timestamp", "price", "open", "high", "low"} for p in s["price_curve"])


def test_price_curve_is_bounded_and_rejects_bad_marks():
    from tradebot.futures_dashboard import _price_curve

    with sqlite3.connect(":memory:") as c:
        c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE futures_bars(stamp TEXT, mark TEXT)")
        c.executemany("INSERT INTO futures_bars VALUES(?,?)", [
            ((T+i*H).isoformat(), json.dumps([i+1,i+1,i+1,i+1,0])) for i in range(140)])
        rows = _price_curve(c)
        assert len(rows) == 120 and rows[0]["price"] == 21 and rows[-1]["price"] == 140
        for mark in ([], [1, 1, 1, -1, 0]):
            c.execute("UPDATE futures_bars SET mark=?", (json.dumps(mark),))
            with pytest.raises(ValueError):
                _price_curve(c)


def test_research_catalog_http_is_readonly_and_matches_cli(tmp_path, capsys, monkeypatch):
    from tradebot import research_catalog

    db = tmp_path / "research-test.sqlite"
    account(db, cash=True)
    before = db.read_bytes()
    assert cli.main(["research-catalog"]) == 0
    expected = json.loads(capsys.readouterr().out)
    with create_futures_server(db) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            endpoint = "/api/research"
            status, headers, raw = request(server, path=endpoint)
            assert status == 200 and headers["Cache-Control"] == "no-store"
            assert json.loads(raw) == expected
            assert request(server, method="HEAD", path=endpoint)[2] == b""
            report_path = endpoint + "/prospective-audit"
            status, _, raw = request(server, path=report_path)
            assert status == 200
            audit = json.loads(raw)["artifacts"][1]["data"]
            assert len(audit["rows"]) == 234
            status_column = audit["columns"].index("status")
            assert {row[status_column] for row in audit["rows"]} == {"blocked"}
            for path in (endpoint + "?path=report.json", endpoint + "/missing",
                         endpoint + "/../catalog.json", report_path + "?format=csv"):
                assert request(server, path=path)[0] == 404
            assert request(server, method="POST", path=endpoint)[0] == 405
            assert request(server, path=endpoint, headers={"Host": "other.test"})[0] == 403
            assert db.read_bytes() == before
            db.unlink()
            assert request(server, path=endpoint)[0] == 200

            resources = tmp_path / "private-catalog-location"
            resources.mkdir()
            (resources / "catalog.json").write_text('{"gate": {}}', encoding="utf-8")
            monkeypatch.setattr(research_catalog, "_resources", lambda: resources)
            status, _, raw = request(server, path=endpoint)
            assert status == 503 and json.loads(raw) == {"error": "research archive unavailable"}
        finally:
            server.shutdown()
            thread.join(timeout=5)
