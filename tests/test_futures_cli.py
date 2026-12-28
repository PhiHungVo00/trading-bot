"""User-facing futures commands must be explicit and never change spot defaults."""
import json
import subprocess
import sys

import pytest

from tradebot import cli
from tradebot.futures_cli import synthetic_inputs, trend_target
from tradebot.models import Candle


def command(*args):
    return subprocess.run([sys.executable, "-m", "tradebot", "futures", *args],
                          text=True, capture_output=True, timeout=20, check=False)


@pytest.mark.parametrize("strategy", ["trend", "always-long", "always-short", "cash"])
def test_offline_demo_end_to_end(strategy):
    run = command("demo", "--json", "--strategy", strategy)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert out["money"] == "simulated" and out["data_source"] == "synthetic_demo"
    assert out["mode"] == "futures_backtest" and out["bars"] == 240
    assert out["funding_event_count"] > 0 and len(out["equity_curve"]) == out["bars"]
    if strategy == "cash":
        assert out["final_equity"] == 10_000 and out["total_return"] == 0


def test_cli_does_not_alias_spot_or_execute_live():
    out = command("--help")
    assert out.returncode == 0 and "backtest" in out.stdout
    assert command("order", "--live").returncode != 0
    assert command("demo", "--live").returncode != 0
    assert command("backtest").returncode != 0


def test_trend_target_is_causal_and_symmetric():
    start, _, _ = synthetic_inputs()
    def bars(closes):
        return [Candle(c.timestamp, x, x, x, x, 0.) for c, x in zip(start, closes)]
    f = trend_target(2, 3)
    assert f(bars([1, 2])) == 0 and f(bars([1, 2, 3])) == 1 and f(bars([3, 2, 1])) == -1
    with pytest.raises(ValueError):
        trend_target(3, 3)


def test_existing_dataset_not_overwritten(tmp_path):
    path = tmp_path / 'keep.json'
    path.write_text('KEEP')
    assert cli.main(['futures', 'fetch', '--out', str(path)]) == 2
    assert path.read_text() == 'KEEP'


def test_research_outputs_all_oos_folds_and_benchmarks():
    p = command('research', '--synthetic', '--train-bars', '120', '--test-bars', '40', '--json')
    assert p.returncode == 0, p.stderr
    result = json.loads(p.stdout)
    assert len(result['folds']) == 3 and result['oos_bars'] == 120
    assert result['data_source'] == 'synthetic_demo'
    assert result['total_return'] == result['oos']['total_return']
    assert result['benchmarks']['cash']['total_return'] == 0
    assert 'total_return' in result['stress_double_cost']


def test_backtest_replays_perpetual_dataset(tmp_path):
    from tradebot.futures_data import FuturesDataset, FundingEvent, save_dataset
    bars, marks, events = synthetic_inputs()
    dataset = FuturesDataset('DEMOUSDT', '1h', tuple(bars), tuple(marks),
                             tuple(FundingEvent(e.timestamp, e.rate, e.mark_price) for e in events), 'synthetic')
    path = tmp_path/'sample.json'
    save_dataset(dataset, path)
    p = command('backtest', '--dataset', str(path), '--strategy', 'always-short', '--json')
    assert p.returncode == 0, p.stderr
    r = json.loads(p.stdout)
    assert r['data_source'] == 'user_supplied_dataset' and r['declared_venue'] == 'synthetic'
    assert r['funding_events'] > 0 and r['mark_source'] == 'mark-price candles'
