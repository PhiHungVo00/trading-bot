"""Run the offline spot strategy suite against a closed-candle CSV or demo."""
import argparse
import json
from dataclasses import asdict
from datetime import datetime

from .data import load_csv, load_demo
from .spot_replay import SpotReplayConfig, run_spot_replay
from .spot_strategies import SPOT_TARGET_STRATEGIES, make_target_strategy


def _json_datetime(value: datetime) -> str:
    return value.isoformat()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--demo", action="store_true", help="use the bundled synthetic hourly candles")
    inputs.add_argument("--csv", help="local UTC OHLCV CSV of completed spot candles")
    parser.add_argument("--interval-seconds", type=int, help="validate expected CSV cadence")
    parser.add_argument("--strategy", choices=SPOT_TARGET_STRATEGIES, required=True)
    parser.add_argument("--params", default="{}", help="JSON object of strategy parameters")
    parser.add_argument("--initial-cash", type=float, default=10_000.0)
    parser.add_argument("--fee-bps", type=float, default=10.0)
    parser.add_argument("--slippage-bps", type=float, default=5.0)
    parser.add_argument("--min-notional", type=float, default=0.0)
    args = parser.parse_args(argv)

    try:
        if args.demo and args.interval_seconds is not None:
            raise ValueError("--interval-seconds applies to --csv only")
        params = json.loads(args.params)
        if not isinstance(params, dict):
            raise ValueError("--params must be a JSON object")
        cfg = SpotReplayConfig(args.initial_cash, args.fee_bps, args.slippage_bps,
                               args.min_notional)
        strategy = make_target_strategy(args.strategy, **params)
        candles = load_demo() if args.demo else load_csv(
            args.csv, interval_seconds=args.interval_seconds
        )
        result = run_spot_replay(candles, strategy, cfg)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    print(json.dumps({
        "mode": "spot-paper-replay",
        "source": "bundled-synthetic-hourly" if args.demo else "local-csv",
        "strategy": args.strategy,
        "parameters": asdict(strategy),
        "warmup_bars": strategy.warmup_bars,
        "bar_count": len(candles),
        "config": asdict(cfg),
        "result": asdict(result),
    }, default=_json_datetime, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
