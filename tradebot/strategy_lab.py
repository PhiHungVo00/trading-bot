"""Local browser Strategy Lab. Compare fixed-registry paper replays, never orders."""
from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import asdict, dataclass, replace
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import json
from pathlib import Path
import re
from threading import BoundedSemaphore
from types import MappingProxyType

from .backtest import BacktestConfig, run_backtest
from .dashboard import _policy
from .data import INTERVALS, load_csv, load_demo
from .experiment_config import (
    STRATEGY_REGISTRY, SignalSemantics, _checked_object, _integer,
    _reject_constant, _unique_object, parse_config,
)
from .experiment_runner import RunSpec, _digest
from .futures import FuturesConfig, run_futures
from .futures_cli import synthetic_inputs
from .futures_data import FundingEvent, FuturesDataset, load_dataset
from .models import Candle, finite_number
from .robustness import dataset_hash

VERSION = "paper-strategy-lab.v1"
MAX_BARS = 5000
MAX_BODY = 16384
MAX_POINTS = 250
DEFAULT_FUTURES = FuturesConfig(leverage=1, max_drawdown=.10)


@dataclass(frozen=True, slots=True)
class LabData:
    key: str
    symbol: str
    interval: str
    venue: str
    trades: tuple[Candle, ...]
    futures: FuturesDataset | None = None

    def __post_init__(self):
        if not 2 <= len(self.trades) <= MAX_BARS:
            raise ValueError("Strategy Lab requires 2–5000 closed candles")

    @property
    def semantics(self):
        return SignalSemantics.SPOT_EVENT if self.futures is None else SignalSemantics.FUTURES_TARGET

    @property
    def digest(self):
        if self.futures is not None:
            return dataset_hash(self.futures)
        return _digest([[c.timestamp.isoformat(), c.open, c.high, c.low, c.close, c.volume] for c in self.trades])

    def info(self):
        return {"id": self.key, "symbol": self.symbol, "interval": self.interval,
                "declared_venue": self.venue, "signal_semantics": self.semantics.value,
                "bars": len(self.trades), "dataset_sha256": self.digest,
                "first_bar_open": self.trades[0].timestamp.isoformat(),
                "last_bar_open": self.trades[-1].timestamp.isoformat(),
                "funding_events": len(self.futures.funding) if self.futures else None,
                "source": ("synthetic" if self.key.startswith("synthetic-") else
                           "user_supplied_unverified")}


def _from_futures(key, dataset):
    return LabData(key, dataset.symbol, dataset.interval, dataset.venue,
                   dataset.trades, dataset)


def build_catalog(*, spot_csv=None, spot_symbol=None, spot_interval=None, futures_dataset=None):
    """Only the local process owner chooses files at startup, never a browser."""
    trades, marks, events = synthetic_inputs()
    synth = FuturesDataset("DEMOUSDT", "1h", trades, marks,
                           tuple(FundingEvent(e.timestamp,e.rate,e.mark_price) for e in events),
                           venue="synthetic")
    catalog = {"synthetic-spot": LabData("synthetic-spot","DEMOUSDT","1h","synthetic",
                                        tuple(load_demo())),
               "synthetic-futures": _from_futures("synthetic-futures", synth)}
    if spot_csv is not None:
        if not isinstance(spot_symbol, str) or not re.fullmatch("[a-zA-Z0-9]{2,30}", spot_symbol):
            raise ValueError("local spot CSV needs an explicit symbol")
        if spot_interval not in INTERVALS:
            raise ValueError("local spot CSV needs a supported explicit interval")
        if Path(spot_csv).stat().st_size > 4*1024*1024:
            raise ValueError("Strategy Lab spot CSV exceeds 4 MiB")
        bars = tuple(load_csv(spot_csv, interval_seconds=INTERVALS[spot_interval]))
        catalog["local-spot"] = LabData("local-spot", spot_symbol.upper(), spot_interval,
                                      "user-csv", bars)
    elif spot_symbol is not None or spot_interval is not None:
        raise ValueError("spot symbol/interval require --spot-csv")
    if futures_dataset is not None:
        catalog["local-futures"] = _from_futures("local-futures", load_dataset(futures_dataset))
    return MappingProxyType(catalog)


def catalog_payload(catalog):
    """Pure read-only metadata; no file path, account, or secret."""
    return {"version": VERSION, "money": "simulated", "datasets": [d.info() for d in catalog.values()],
            "strategies": [entry.to_dict() for entry in STRATEGY_REGISTRY.values()],
            "defaults": {"spot-event": asdict(BacktestConfig()), "futures-target": asdict(DEFAULT_FUTURES)}}


def _sample_curve(curve):
    n = len(curve)
    # Exact endpoint-preserving decimation; metrics use all unsampled bars.
    indices = range(n) if n <= MAX_POINTS else (i*(n-1)//(MAX_POINTS-1) for i in range(MAX_POINTS))
    return [[curve[j].timestamp.isoformat(), curve[j].equity] for j in indices]


def _spot_pnls(run):
    entry = None
    pnls = []
    for trade in run.trades:
        gross = trade.quantity * trade.price
        if trade.side == "buy":
            entry = gross + trade.fee
        else:
            pnls.append(gross - trade.fee - entry)
            entry = None
    return pnls


def run_lab(catalog, request):
    """Pure bounded comparator. Request objects cannot name a path or URL."""
    obj = _checked_object(request, "request", {"dataset", "strategies"}, {"simulation", "warmup_bars"})
    key = obj["dataset"]
    if not isinstance(key, str) or key not in catalog:
        raise ValueError("unknown preloaded dataset")
    data = catalog[key]
    candidates = obj["strategies"]
    if not isinstance(candidates,list) or not 1 <= len(candidates) <= 4:
        raise ValueError("select one to four distinct strategies")
    semantics = data.semantics
    experiments = [parse_config(json.dumps({"schema_version":1,
        "signal_semantics":semantics.value, "strategy":entry}, allow_nan=False))
        for entry in candidates]
    names = [exp.strategy.name for exp in experiments]
    if len(names) != len(set(names)):
        raise ValueError("each selected strategy can appear once")
    minimum = max(exp.minimum_warmup_bars for exp in experiments)
    warmup = _integer("warmup_bars", obj.get("warmup_bars", minimum))
    if not minimum <= warmup < len(data.trades):
        raise ValueError(f"common warmup must be at least {minimum} and leave evaluation candles")
    base = BacktestConfig() if data.futures is None else DEFAULT_FUTURES
    values = _checked_object(obj.get("simulation", {}), "simulation", set(), set(asdict(base)))
    cfg = replace(base, **{k: finite_number(k,v) or 0.0 for k,v in values.items()})
    if cfg.initial_cash > 1e12:
        raise ValueError("virtual starting cash must not exceed 1e12")
    results = []
    for exp in experiments:
        exp = replace(exp, warmup_bars=warmup)
        lag = None if data.futures is None else 0.0
        spec = RunSpec(exp,data.symbol,data.interval,data.venue,cfg,lag)
        if data.futures is None:
            result = run_backtest(data.trades, spec.decide(), cfg)
            pnls = _spot_pnls(result)
            extra = {"fees_paid":result.total_fees, "funding_net":None, "liquidations":None,
                     "halt_reason":None, "open_position":bool(result.quantity)}
        else:
            result = run_futures(data.trades, spec.decide(), cfg, marks=data.futures.marks,
                                 funding=data.futures.funding, observation_lag=timedelta(0))
            pnls = [x.net_pnl for x in result.trades if x.action == "close"]
            extra = {"fees_paid":result.fees_paid, "funding_net":result.funding_net,
                     "liquidations":result.liquidations,"halt_reason":result.halt_reason,
                     "open_position":bool(result.open_direction)}
        wins = sum(x > 0 for x in pnls)
        results.append({"strategy": exp.to_dict()["strategy"],
                        "run_config_sha256":spec.fingerprint, "strategy_sha256":exp.fingerprint,
                        "final_equity":result.final_equity,"total_return":result.total_return,
                        "max_drawdown":result.max_drawdown,"closed_trades":result.closed_trades,
                        "wins":wins,"win_rate":wins/len(pnls) if pnls else None,
                        "sample_status":"sparse" if len(pnls)<30 else "descriptive_only",
                        **extra, "equity_curve":_sample_curve(result.equity_curve)})
    return {"version":VERSION, "money":"simulated", "exchange_orders":False,
            "mode":"historical_replay", "selection_allowed":False,
            "input":data.info(),"simulation":asdict(cfg),"common_warmup_bars":warmup,
            "execution_policy":("next_bar_open_spot" if data.futures is None else "strict_next_open_after_observation"),
            "terminal_policy":"mark_open_positions_no_forced_close",
            "results":results}


def create_server(catalog=None, *, port=8767):
    """Bound to IPv4 loopback; only same-origin POST to an exact research route."""
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("invalid Strategy Lab port")
    catalog = build_catalog() if catalog is None else catalog
    document = files("tradebot").joinpath("resources","strategy_lab.html").read_bytes()
    document = document.replace(b"\r\n",b"\n").replace(b"\r",b"\n")
    policy = _policy(document)
    slot = BoundedSemaphore(1)

    class Handler(BaseHTTPRequestHandler):
        server_version = "PaperStrategyLab"
        sys_version = ""
        timeout = 5

        def log_message(self,*_args):
            pass

        def _write(self,status,content,mime):
            self.send_response(status)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(content)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy",policy)
            self.send_header("Connection","close")
            self.end_headers()
            self.wfile.write(content)

        def _json(self,status,obj):
            self._write(status,json.dumps(obj,allow_nan=False,ensure_ascii=False).encode(),"application/json; charset=utf-8")

        def _host(self):
            return self.headers.get_all("Host") == [f"127.0.0.1:{self.server.server_address[1]}"]

        def do_GET(self):
            if not self._host():
                return self._json(403,{"error":"loopback host required"})
            if self.path in ("/","/lab/"):
                return self._write(200,document,"text/html; charset=utf-8")
            if self.path == "/lab/catalog":
                return self._json(200,catalog_payload(catalog))
            return self._json(404,{"error":"unknown endpoint"})

        def do_POST(self):
            origin = f"http://127.0.0.1:{self.server.server_address[1]}"
            if not self._host() or self.headers.get_all("Origin") != [origin]:
                return self._json(403,{"error":"same-origin loopback request required"})
            if self.path != "/lab/backtest":
                return self._json(404,{"error":"unknown endpoint"})
            lengths = self.headers.get_all("Content-Length")
            if (self.headers.get_all("Content-Type") != ["application/json"] or
                    self.headers.get("Transfer-Encoding") or lengths is None or len(lengths)!=1
                    or not re.fullmatch("[0-9]{1,6}",lengths[0]) or int(lengths[0])>MAX_BODY):
                return self._json(400,{"error":"bounded JSON request required"})
            if not slot.acquire(blocking=False):
                return self._json(429,{"error":"one replay at a time; retry later"})
            try:
                raw = self.rfile.read(int(lengths[0]))
                payload = json.loads(raw,object_pairs_hook=_unique_object,parse_constant=_reject_constant)
                result = run_lab(catalog,payload)
                return self._json(200,result)
            except (ValueError,TypeError,OverflowError,RecursionError,TimeoutError):
                return self._json(400,{"error":"invalid settings or dataset; check parameter, risk and warmup bounds"})
            finally:
                slot.release()

        def do_OPTIONS(self):
            return self._json(405,{"error":"cross-origin API disabled"})

    return ThreadingHTTPServer(("127.0.0.1",port),Handler)


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=8767)
    parser.add_argument("--spot-csv",type=Path)
    parser.add_argument("--spot-symbol")
    parser.add_argument("--spot-interval")
    parser.add_argument("--futures-dataset",type=Path)
    args = parser.parse_args(argv)
    try:
        catalog = build_catalog(spot_csv=args.spot_csv,spot_symbol=args.spot_symbol,
                                spot_interval=args.spot_interval,futures_dataset=args.futures_dataset)
        server = create_server(catalog,port=args.port)
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
    print(f"Paper Strategy Lab: http://127.0.0.1:{server.server_address[1]}/lab/",flush=True)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
