"""Run a versioned paper experiment without loading user code or placing orders."""
from __future__ import annotations

import json
import re
from argparse import Namespace
from dataclasses import asdict, dataclass
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

from .backtest import BacktestConfig, run_backtest
from .data import INTERVALS, load_csv, load_demo
from .experiment_config import (
    ConfigError, ExperimentConfig, SignalSemantics, _checked_object, _integer,
    _reject_constant, _unique_object, parse_config,
)
from .futures import FuturesConfig, run_futures
from .futures_cli import synthetic_inputs
from .futures_data import FundingEvent, FuturesDataset, _symbol, load_dataset
from .models import finite_number
from .robustness import dataset_hash

MAX_CONFIG_BYTES = 65536
RUNNER_VERSION = "tradebot.paper-experiment.v1"


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class RunSpec:
    experiment: ExperimentConfig
    symbol: str
    interval: str
    venue: str
    settings: FuturesConfig | BacktestConfig
    observation_lag_seconds: float | None

    def to_dict(self):
        return {
            "version": 1, "experiment": self.experiment.to_dict(),
            "market": {"venue": self.venue, "symbol": self.symbol, "interval": self.interval},
            "simulation": asdict(self.settings),
            **({"observation_lag_seconds": self.observation_lag_seconds}
               if self.observation_lag_seconds is not None else {}),
        }

    @property
    def fingerprint(self):
        return _digest([RUNNER_VERSION, self.to_dict()])

    def decide(self):
        """Only use allowed registry signals, after closed-bar warm-up."""
        exp = self.experiment
        if exp.signal_semantics == SignalSemantics.SPOT_EVENT:
            strategy = exp.build_spot_strategy()
            signal = strategy.signal
            first = getattr(strategy, "activation_signal", signal)
        else:
            first = signal = exp.build_futures_target()

        def choose(history):
            if len(history) < exp.warmup_bars:
                return 0
            return (first if len(history) == exp.warmup_bars else signal)(history)
        return choose


def load_spec(path: Path) -> RunSpec:
    with path.open("rb") as stream:
        raw = stream.read(MAX_CONFIG_BYTES + 1)
    if len(raw) > MAX_CONFIG_BYTES:
        raise ConfigError("experiment file exceeds 64 KiB")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                         parse_constant=_reject_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ConfigError("expected a valid UTF-8 JSON experiment") from exc
    obj = _checked_object(obj, "manifest", {"version", "experiment", "market"},
                          {"simulation", "observation_lag_seconds"})
    if _integer("version", obj["version"]) != 1:
        raise ConfigError("unsupported run manifest version")
    exp = parse_config(json.dumps(obj["experiment"]))
    market = _checked_object(obj["market"], "market", {"symbol", "interval", "venue"})
    symbol, interval, venue = (market[k] for k in ("symbol", "interval", "venue"))
    futures = exp.signal_semantics == SignalSemantics.FUTURES_TARGET
    if futures:
        symbol = _symbol(symbol)
        venues = ("binance-usdm", "custom", "synthetic")
        cls = FuturesConfig
    else:
        if not isinstance(symbol, str) or not re.fullmatch("[a-zA-Z0-9]{2,30}", symbol):
            raise ConfigError("expected an explicit spot market symbol")
        symbol, venues, cls = symbol.upper(), ("user-csv", "synthetic"), BacktestConfig
    if venue not in venues:
        raise ConfigError("unsupported venue for this signal type")
    if not isinstance(interval, str) or interval not in INTERVALS or (futures and interval == "1s"):
        raise ConfigError("unsupported market interval")
    values = _checked_object(obj.get("simulation", {}), "simulation", set(), set(cls.__dataclass_fields__))
    cfg = cls(**{k: finite_number(k, v) or 0.0 for k, v in values.items()})
    lag = None
    if "observation_lag_seconds" in obj:
        lag = finite_number("observation_lag_seconds", obj["observation_lag_seconds"]) or 0.0
        if not futures or not 0 <= lag < INTERVALS[interval]:
            raise ConfigError("observation lag requires futures and must be below one interval")
        if lag != round(lag, 6):
            raise ConfigError("observation lag precision must not exceed microseconds")
    return RunSpec(exp, symbol, interval, venue, cfg, lag)


def describe(spec):
    return {"mode": "paper-experiment", "runner": RUNNER_VERSION,
            "money": "simulated", "exchange_orders": False, "config": spec.to_dict(),
            "run_config_sha256": spec.fingerprint, "strategy_sha256": spec.experiment.fingerprint}


def replay(spec, *, synthetic=False, data=None):
    if synthetic == (data is not None):
        raise ConfigError("select exactly one local data source")
    if synthetic and (spec.venue, spec.symbol, spec.interval) != ("synthetic", "DEMOUSDT", "1h"):
        raise ConfigError("packaged example needs synthetic / DEMOUSDT / 1h; no market substitution")
    if isinstance(spec.settings, FuturesConfig):
        if synthetic:
            trades, marks, events = synthetic_inputs()
            ds = FuturesDataset("DEMOUSDT", "1h", trades, marks,
                                tuple(FundingEvent(e.timestamp, e.rate, e.mark_price) for e in events),
                                venue="synthetic")
        else:
            ds = load_dataset(data)
        if (ds.symbol, ds.interval, ds.venue) != (spec.symbol, spec.interval, spec.venue):
            raise ConfigError("futures dataset and manifest market do not match")
        bars, digest = ds.trades, dataset_hash(ds)
        source = "packaged_synthetic" if synthetic else "user_dataset"
    else:
        if not synthetic and spec.venue != "user-csv":
            raise ConfigError("external spot CSV requires user-csv venue (symbol is user declared)")
        bars = load_demo() if synthetic else load_csv(data, interval_seconds=INTERVALS[spec.interval])
        digest = _digest([[b.timestamp.isoformat(), b.open, b.high, b.low, b.close, b.volume] for b in bars])
        source = "packaged_synthetic" if synthetic else "user_csv_unverified_symbol"
    if len(bars) < spec.experiment.warmup_bars:
        raise ConfigError("dataset shorter than the configured warmup")
    decide = spec.decide()
    if isinstance(spec.settings, FuturesConfig):
        lag = None if spec.observation_lag_seconds is None else timedelta(seconds=spec.observation_lag_seconds)
        result = run_futures(bars, decide, spec.settings, marks=ds.marks, funding=ds.funding,
                             observation_lag=lag)
    else:
        result = run_backtest(bars, decide, spec.settings)
    return {**describe(spec), "mode": "paper-experiment-replay", "data_source": source,
            "dataset_sha256": digest, "replay_sha256": _digest([spec.fingerprint, source, digest]),
            "bars": len(bars), "first_bar_open": bars[0].timestamp.isoformat(),
            "last_bar_open": bars[-1].timestamp.isoformat(), "result": result.to_dict()}


def register(commands):
    cmd = commands.add_parser("experiment", help="validate, replay, or paper-watch a versioned JSON experiment")
    group = cmd.add_subparsers(dest="operation", required=True)
    for mode in ("validate", "replay", "watch"):
        p = group.add_parser(mode)
        p.add_argument("manifest", type=Path)
        p.add_argument("--json", action="store_true")
        if mode == "replay":
            src = p.add_mutually_exclusive_group(required=True)
            src.add_argument("--synthetic", action="store_true", help="built-in invented DEMOUSDT 1h candles")
            src.add_argument("--data", type=Path, help="local spot CSV or perpetual dataset JSON")
        if mode == "watch":
            p.add_argument("--db", type=Path, required=True)
            p.add_argument("--limit", type=int, default=240)
            p.add_argument("--every", type=float, default=15)
            p.add_argument("--cycles", type=int, default=1, help="bounded poll count; 0 continues until interrupted")


def execute(args, report):
    spec = load_spec(args.manifest)
    if args.operation == "validate":
        return report(describe(spec), args.json)
    if args.operation == "replay":
        payload = replay(spec, synthetic=args.synthetic, data=args.data)
        # Human output includes summary; machine output keeps complete result.
        if not args.json:
            payload = {**payload, **payload["result"]}
        return report(payload, args.json)
    from .futures_watch_cli import _watch
    if not isinstance(spec.settings, FuturesConfig) or spec.venue != "binance-usdm":
        raise ConfigError("watch requires futures-target and binance-usdm; no broker fallback")
    if spec.observation_lag_seconds is not None:
        raise ConfigError("artificial observation lag is for replay only; watch uses actual observation time")
    if args.limit < spec.experiment.warmup_bars:
        raise ConfigError("watch limit is smaller than warmup_bars")
    # Stable identity excludes cadence of polling and output formatting; changed
    # parameters, market, or risk assumptions require a separate SQLite ledger.
    identity = json.dumps({"strategy": spec.experiment.strategy.name,
                           "run_config_sha256": spec.fingerprint},
                          sort_keys=True, separators=(",", ":"))
    watch_args = Namespace(**vars(args), symbol=spec.symbol, interval=spec.interval,
                           strategy=spec.experiment.strategy.name)

    def emit(payload, machine):
        report({**payload, "strategy_sha256": spec.experiment.fingerprint,
                "run_config_sha256": spec.fingerprint}, machine)
    return _watch(watch_args, emit, configured_model=(spec.decide(), spec.settings, identity))
