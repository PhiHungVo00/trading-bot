import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import log

import pytest

from tradebot.data import load_demo, save_csv
from tradebot.models import Candle
from tradebot.spot_cli import main
from tradebot.spot_replay import SpotReplayConfig, run_spot_replay
from tradebot.spot_strategies import (
    ChannelBreakout,
    PeriodicRebalance,
    VolatilityScaledMomentum,
    make_target_strategy,
)


def candles(closes, opens=None):
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    return [
        Candle(start + timedelta(hours=i), opening, max(opening, close),
               min(opening, close), close, 0)
        for i, (opening, close) in enumerate(zip(closes if opens is None else opens, closes))
    ]


@dataclass
class Targets:
    values: tuple
    warmup_bars: int = 1

    def target(self, history):
        return self.values[len(history) - 1]


def test_channel_uses_only_prior_highs_and_lows_with_strict_thresholds():
    rule = ChannelBreakout(entry_bars=2, exit_bars=2, allocation=0.6)
    bars = candles([10, 11, 11, 12, 8], [10, 10, 11, 11, 8])
    assert rule.warmup_bars == 3
    assert rule.target(bars[:2]) is None
    assert rule.target(bars[:3]) is None
    assert rule.target(bars[:4]) == 0.6
    assert rule.target(bars) == 0.0


def test_momentum_uses_log_volatility_and_caps_allocation():
    rule = VolatilityScaledMomentum(momentum_bars=2, volatility_bars=2,
                                    target_volatility=0.01, max_allocation=0.6)
    assert rule.warmup_bars == 3
    assert rule.target(candles([10, 11])) is None
    assert rule.target(candles([10, 10, 10])) == 0
    assert rule.target(candles([10, 11, 9])) == 0
    assert rule.target(candles([10, 20, 40])) == 0.6
    assert rule.target(candles([1, 1, 2])) == pytest.approx(0.02 / log(2))


def test_rebalance_is_anchored_to_input_and_trades_in_both_directions():
    rule = PeriodicRebalance(every_bars=2, allocation=0.5)
    bars = candles([10, 10, 20, 20, 5, 5])
    assert rule.target([]) is None
    result = run_spot_replay(bars, rule, SpotReplayConfig(100, 0, 0))
    assert [t.side for t in result.trades] == ["buy", "sell", "buy"]
    assert [t.signal_timestamp for t in result.trades] == [bars[i].timestamp for i in (0, 2, 4)]
    assert [t.timestamp for t in result.trades] == [bars[i].timestamp for i in (1, 3, 5)]
    assert result.cash == pytest.approx(result.quantity * 5)
    assert result.max_drawdown == pytest.approx(0.375)


@pytest.mark.parametrize("name,params,match", [
    ("channel-breakout", {"entry_bars": True}, "positive integer"),
    ("channel-breakout", {"allocation": -1}, "allocation"),
    ("volatility-momentum", {"volatility_bars": 1}, "at least two"),
    ("volatility-momentum", {"target_volatility": 0}, "positive"),
    ("volatility-momentum", {"max_allocation": float("nan")}, "finite"),
    ("periodic-rebalance", {"every_bars": 1.5}, "positive integer"),
    ("periodic-rebalance", {"unknown": 2}, "invalid parameter"),
    ("missing", {}, "unknown spot"),
])
def test_strategy_configuration_validation(name, params, match):
    with pytest.raises(ValueError, match=match):
        make_target_strategy(name, **params)


def test_next_open_fill_size_accounts_for_slippage_and_fee_on_both_sides():
    bars = candles([10, 25, 18, 16], [10, 20, 20, 20])
    cfg = SpotReplayConfig(1000, 100, 200)
    result = run_spot_replay(bars, Targets((0.5, 0.2, 0, 1)), cfg)
    buy, trim, exit_ = result.trades
    assert [fill.price for fill in result.trades] == pytest.approx([20.4, 19.6, 19.6])
    assert buy.quantity == pytest.approx(500 / (20 * (1 + 0.5 * 0.0302)))
    assert buy.quantity * 20 / (buy.cash_after + buy.quantity * 20) == pytest.approx(0.5)
    remaining = buy.quantity - trim.quantity
    assert remaining * 20 / (trim.cash_after + remaining * 20) == pytest.approx(0.2)
    assert exit_.quantity == remaining
    assert result.quantity == 0
    assert result.final_equity == pytest.approx(1000 - result.total_fees - result.total_slippage)
    assert result.total_fees == pytest.approx(result.traded_notional * 0.01)
    assert result.total_slippage == pytest.approx((buy.quantity + trim.quantity + remaining) * 0.4)


def test_full_allocation_and_minimum_notional_keep_balances_nonnegative():
    bars = candles([10, 10, 10, 0.01, 0.01])
    cfg = SpotReplayConfig(100, 10, 5, min_notional=1)
    result = run_spot_replay(bars, Targets((0.001, 1, 1, 0, None)), cfg)
    assert len(result.trades) == 1
    assert result.trades[0].side == "buy"
    assert 0 <= result.cash < 1e-10
    assert result.quantity > 0


def test_future_changes_do_not_change_earlier_replay_and_final_target_does_not_fill():
    original = load_demo()
    new_tail = [Candle(bar.timestamp, 1, 10000, 1, 10000, 1) for bar in original[150:]]
    for rule in (ChannelBreakout(), VolatilityScaledMomentum(), PeriodicRebalance()):
        prefix = run_spot_replay(original[:150], rule)
        for series in (original, original[:150] + new_tail):
            full = run_spot_replay(series, rule)
            assert full.equity_curve[:150] == prefix.equity_curve
            assert tuple(t for t in full.trades if t.timestamp <= original[149].timestamp) == prefix.trades
    assert not run_spot_replay(original[:1], PeriodicRebalance()).trades


def test_replay_warmup_hides_decisions_and_history_prefix_does_not_grow():
    seen = []

    class Record:
        warmup_bars = 3

        def target(self, history):
            seen.append(history)
            return 1

    bars = candles([10, 11, 12, 13])
    assert not run_spot_replay(bars[:2], Record()).trades
    fill, = run_spot_replay(bars, Record()).trades
    assert fill.timestamp == bars[-1].timestamp
    assert [tuple(history) for history in seen] == [tuple(bars[:3]), tuple(bars)]


@pytest.mark.parametrize("params,match", [
    ({"initial_cash": 0}, "positive"),
    ({"slippage_bps": 10_000}, "basis points"),
    ({"fee_bps": -1}, "basis points"),
    ({"min_notional": -1}, "min_notional"),
])
def test_replay_config_validation(params, match):
    with pytest.raises(ValueError, match=match):
        SpotReplayConfig(**params)


@pytest.mark.parametrize("target", [True, float("inf"), -0.01, 1.01])
def test_replay_rejects_invalid_targets(target):
    with pytest.raises(ValueError, match="target allocation"):
        run_spot_replay(candles([10]), Targets((target,)))


def test_replay_rejects_bad_inputs():
    bars = candles([10, 11, 12, 13])
    for bad in ([bars[0], bars[0]], [bars[1], bars[0]], [bars[0], bars[1], bars[3]]):
        with pytest.raises(ValueError, match="contiguous"):
            run_spot_replay(bad, PeriodicRebalance())
    with pytest.raises(ValueError, match="at least one"):
        run_spot_replay([], PeriodicRebalance())
    with pytest.raises(ValueError, match="Candle"):
        run_spot_replay([{}], PeriodicRebalance())
    with pytest.raises(ValueError, match="warmup_bars"):
        run_spot_replay(bars, Targets((), 0))
    with pytest.raises(TypeError, match="SpotReplayConfig"):
        run_spot_replay(bars, PeriodicRebalance(), {})


def test_cli_reports_demo_and_user_csv(tmp_path, capsys):
    assert main(["--demo", "--strategy", "periodic-rebalance", "--params",
                 '{"every_bars":48}']) == 0
    demo = json.loads(capsys.readouterr().out)
    assert demo["mode"] == "spot-paper-replay"
    assert demo["source"] == "bundled-synthetic-hourly"
    assert demo["bar_count"] == 240
    assert demo["parameters"]["every_bars"] == 48
    assert demo["result"]["trades"][0]["timestamp"] == "2024-01-01T01:00:00+00:00"

    path = tmp_path / "sample.csv"
    save_csv(candles([10, 11, 12]), path)
    assert main(["--csv", str(path), "--interval-seconds", "3600", "--strategy",
                 "channel-breakout"]) == 0
    csv_report = json.loads(capsys.readouterr().out)
    assert csv_report["source"] == "local-csv"
    assert csv_report["bar_count"] == 3
    assert csv_report["result"]["trades"] == []


@pytest.mark.parametrize("args,match", [
    (["--params", "[]"], "JSON object"),
    (["--params", '{"missing":1}'], "invalid parameter"),
    (["--interval-seconds", "3600"], "applies to --csv only"),
])
def test_cli_validates_options(args, match, capsys):
    with pytest.raises(SystemExit) as error:
        main(["--demo", "--strategy", "periodic-rebalance", *args])
    assert error.value.code == 2
    assert match in capsys.readouterr().err
