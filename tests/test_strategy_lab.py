import json
from datetime import timedelta
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from tradebot.data import load_demo, save_csv
from tradebot.futures_data import FuturesDataset, save_dataset
from tradebot.strategy_lab import build_catalog, catalog_payload, create_server, run_lab


def request(dataset="synthetic-futures", names=("trend","cash"), **extra):
    return {"dataset":dataset, "strategies":[{"name":n,"version":1} for n in names], **extra}


def test_comparison_has_equal_startup_distinct_costed_results_and_null_no_trades():
    catalog = build_catalog()
    report = run_lab(catalog,request(simulation={"leverage":3,"initial_cash":5000,"fee_bps":7}))
    assert report == run_lab(catalog,request(simulation={"leverage":3,"initial_cash":5000,"fee_bps":7}))
    assert report["mode"] == "historical_replay" and report["selection_allowed"] is False
    assert report["common_warmup_bars"] == 24 and report["exchange_orders"] is False
    trend,cash = report["results"]
    assert trend["strategy"]["name"] == "trend" and trend["closed_trades"] > 0
    assert trend["fees_paid"] > 0 and cash["final_equity"] == 5000
    assert cash["win_rate"] is None and cash["closed_trades"] == 0
    assert len(report["input"]["dataset_sha256"]) == 64
    assert all(x["equity_curve"][-1][1] == x["final_equity"] for x in report["results"])
    spot = run_lab(catalog,request("synthetic-spot",("buy-and-hold","sma"), warmup_bars=25))
    assert spot["execution_policy"] == "next_bar_open_spot"
    assert spot["common_warmup_bars"] == 25 and spot["results"][0]["funding_net"] is None
    assert spot["results"][0]["open_position"] is True
    assert spot["results"][1]["closed_trades"] > 0


@pytest.mark.parametrize("payload",[
    request(dataset="../secrets.json"),
    request(names=("sma",)),
    request(names=("trend","trend")),
    request(names=()),
    request(names=("trend","cash","always-long","always-short","cash")),
    request(warmup_bars=5),
    request(warmup_bars=240),
    request(simulation={"leverage":11}),
    request(simulation={"initial_cash":1e15}),
    request(simulation={"fee_bps":-1}),
    request(simulation={"api_key":"not accepted"}),
    request(url="https://example.invalid"),
])
def test_rejects_invalid_configuration(payload):
    with pytest.raises(ValueError):
        run_lab(build_catalog(),payload)


def test_file_inputs_fixed_at_startup_and_no_paths_in_catalog(tmp_path):
    bars = tuple(load_demo()[:40])
    csv = tmp_path/"user.csv"
    js = tmp_path/"data.json"
    save_csv(bars,csv)
    save_dataset(FuturesDataset("BTCUSDT","1h",bars,bars,(),"custom"),js)
    catalog = build_catalog(spot_csv=csv,spot_interval="1h",spot_symbol="BTCUSDT",futures_dataset=js)
    snapshot = catalog_payload(catalog)
    assert len(snapshot["datasets"])==4 and str(tmp_path) not in json.dumps(snapshot)
    csv.write_text("changed")
    js.write_text("changed")
    out = run_lab(catalog,request("local-futures"))
    assert out["input"]["bars"] == 40
    assert out["input"]["last_bar_open"] == (bars[0].timestamp+timedelta(hours=39)).isoformat()
    with pytest.raises(ValueError):
        build_catalog(spot_csv=csv)
    with pytest.raises(ValueError):
        build_catalog(spot_interval="1h")
    with pytest.raises(ValueError):
        build_catalog(spot_csv=csv,spot_symbol="BTCUSDT",spot_interval="bad")


def test_http_research_post_and_cross_origin_rejection():
    with create_server(port=0) as server:
        origin = f"http://127.0.0.1:{server.server_address[1]}"
        thread = Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            with urlopen(origin+"/lab/",timeout=3) as res:
                assert b"Strategy Lab" in res.read()
                assert "default-src 'none'" in res.headers["Content-Security-Policy"]
            with urlopen(origin+"/lab/catalog",timeout=3) as res:
                assert json.load(res)["money"]=="simulated"
                assert res.headers["Cache-Control"]=="no-store"
            raw = json.dumps(request()).encode()
            def post(path="/lab/backtest",body=raw,headers=None):
                return urlopen(Request(origin+path,data=body,headers=headers or {
                    "Origin":origin,"Content-Type":"application/json"}),timeout=3)
            with post() as res:
                assert json.load(res)["results"][1]["strategy"]["name"]=="cash"
            for path,body,headers,status in [
                ("/lab/backtest",raw,{"Origin":"https://evil.invalid","Content-Type":"application/json"},403),
                ("/lab/backtest",raw,{"Origin":origin,"Content-Type":"application/json","Host":"evil.invalid"},403),
                ("/lab/backtest",raw,{"Origin":origin,"Content-Type":"text/plain"},400),
                ("/lab/backtest",b'{"dataset":"x","dataset":"y"}',None,400),
                ("/lab/backtest",b"x"*16385,None,400),
                ("/order",raw,None,404),
            ]:
                with pytest.raises(HTTPError) as exc:
                    post(path,body,headers)
                assert exc.value.code == status
            with pytest.raises(HTTPError) as exc:
                urlopen(origin+"/other",timeout=3)
            assert exc.value.code==404
            with pytest.raises(HTTPError) as exc:
                urlopen(Request(origin+"/lab/catalog",headers={"Host":"evil.invalid"}),timeout=3)
            assert exc.value.code==403
        finally:
            server.shutdown()
            thread.join()


def test_bounded_curves_and_invalid_port():
    with pytest.raises(ValueError):
        create_server(port=True)
    with pytest.raises(ValueError):
        create_server(port=65536)
    from tradebot.strategy_lab import _sample_curve
    from tradebot.backtest import EquityPoint
    t = load_demo()[0].timestamp
    marks = [EquityPoint(t+timedelta(hours=j),1000+j) for j in range(900)]
    points = _sample_curve(marks)
    assert len(points)==250 and points[0][1]==1000 and points[-1][1]==1899


def test_cli_start_and_interrupt(monkeypatch,capsys):
    from tradebot import strategy_lab
    class Server:
        server_address=("127.0.0.1",8767)
        def __enter__(self):
            return self
        def __exit__(self,*args):
            return None
        def serve_forever(self):
            raise KeyboardInterrupt
    monkeypatch.setattr(strategy_lab,"create_server",lambda catalog,port: Server())
    assert strategy_lab.main([])==130
    assert "http://127.0.0.1:8767/lab/" in capsys.readouterr().out
    with pytest.raises(SystemExit) as err:
        strategy_lab.main(["--spot-symbol","BTCUSDT"])
    assert err.value.code == 2
