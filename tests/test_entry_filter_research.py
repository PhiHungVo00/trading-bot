"""Frozen candidate design, causal target admission, costs and CLI evidence."""
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from subprocess import run

import pytest

from tradebot.backtest import _History
from tradebot.entry_filter_research import (
    BASE,
    CANDIDATES,
    COST_MULTIPLIERS,
    MIN_CLOSED,
    REFERENCE,
    WARMUP,
    _Admission,
    _check,
    _interval,
    _slippage,
    main,
    report,
    study,
)
from tradebot.futures import FuturesFill
from tradebot.futures_cli import trend_target
from tradebot.futures_data import FundingEvent, FuturesDataset, save_dataset
from tradebot.models import Candle


def dataset(prices, *, venue="synthetic", funding_rate=.0001):
    start = datetime(2025, 1, 1, tzinfo=UTC)
    bars = tuple(Candle(start + i*timedelta(hours=1), p,p,p,p,0)
                 for i, p in enumerate(prices))
    events = tuple(FundingEvent(b.timestamp, funding_rate, b.close) for b in bars[8::8])
    return FuturesDataset("TESTUSDT", "1h", bars, bars, events, venue)


def test_direction_agreement_and_friction_then_hold_until_trend_flip():
    tiny = dataset([100 + i*.001 for i in range(40)]).trades
    cautious = _Admission(CANDIDATES[-1], BASE)
    assert trend_target(8,24)(tiny) == 1
    assert cautious.signal(tiny) == 0  # positive trend, below round-trip band
    assert cautious.blocked == 1

    flat = dataset([100]*24).trades
    assert cautious.signal(flat) == 0
    # Trend up but eight bar returns exactly flat; no volatility/momentum.
    assert cautious.signal(dataset([100]*17+[110]*9).trades) == 0
    # Recent reversal disagrees with the slower trend.
    pullback = dataset([100+i for i in range(30)] + [129-i*.2 for i in range(8)]).trades
    assert trend_target(8,24)(pullback) == 1
    assert cautious.signal(pullback) == 0
    # Positive aligned trend above both gates: admission.
    rising = [100+i for i in range(40)]
    fresh = _Admission(CANDIDATES[-1], BASE)
    assert fresh.signal(dataset(rising).trades) == 1
    assert fresh.admissions == 1
    pulling_back = dataset(rising + [139-i*.2 for i in range(8)]).trades
    assert trend_target(8,24)(pulling_back) == 1
    assert fresh.signal(pulling_back) == 1
    falling = dataset(rising + [139-i for i in range(1,35)]).trades
    assert trend_target(8,24)(falling) == -1
    assert fresh.signal(falling) == -1
    assert fresh.admissions == 2
    assert fresh.signal(dataset([100]*40).trades) == 0


def test_fixed_prefix_targets_ignore_appended_future_prices():
    base_prices = [100+(i%25)*(.6 if i//25%2 == 0 else -.6) for i in range(180)]
    prefix = list(dataset(base_prices).trades)
    extended = list(dataset(base_prices+[10,1000]*5).trades)
    a = _Admission(CANDIDATES[0],BASE)
    b = _Admission(CANDIDATES[0],BASE)
    left, right = [], []
    for end in range(30, len(prefix)+1):
        left.append(a.signal(_History(prefix[:end])))
        frozen = _History(extended[:end])
        right.append(b.signal(frozen))
    assert left == right
    assert a.admissions == b.admissions > 0
    assert 1 in left and -1 in left


def test_complete_matrix_counts_accounting_and_no_promotions():
    prices = [100+(i%20)*(.2 if i//20%2 == 0 else -.2) for i in range(1000)]
    ds = dataset(prices)
    summary = report([ds, dataset(prices, venue="custom")])
    assert summary["winner"] is None
    assert summary["selection_allowed"] is False
    assert summary["independent_validation"] is False
    assert summary["execution_authorized"] is False and summary["exchange_orders"] is False
    assert summary["studies"][0]["data_status"] == "synthetic"
    assert summary["studies"][1]["data_status"] == "user_supplied_unverified"
    assert {s["research_role"] for s in summary["studies"]} == {"development_descriptive_only"}
    assert len(summary["protocol_sha256"]) == 64
    all_rows = summary["studies"][0]["cases"]
    assert [(r["candidate"],r["cost_multiplier"]) for r in all_rows] == [
        (c,cost) for cost in COST_MULTIPLIERS for c in (REFERENCE,*(x.identifier for x in CANDIDATES))]
    for row in all_rows:
        assert row["entries"] == row["closed_trades"]
        wins, closes = row["wins"], row["closed_trades"]
        assert wins+row["losses"]+row["break_even"] == closes
        assert row["win_rate"] == (wins/closes if closes else None)
        assert row["evaluation_bars"] == len(ds.trades)-WARMUP
        assert row["fees_paid"] >= 0
        assert row["modeled_slippage_non_liquidation_fills"] >= 0
        if closes:
            assert row["mean_net_pnl"]*closes == pytest.approx(
                row["final_equity"]-row["initial_cash"], abs=1e-8)
        if row["descriptive_bootstrap"]:
            lo, hi = row["descriptive_bootstrap"]["nominal95_win_rate"]
            assert 0 <= lo <= hi <= 1
    assert any(r["funding_events_applied"] and r["funding_net"] for r in all_rows)
    assert any(r["sample_status"] == "descriptive_sample_only" for r in all_rows)
    assert report([ds]) == report([ds])


def test_sparse_flat_data_tiny_invalid_inputs_and_duplicate():
    ds = dataset([100]*31)
    rows = study(ds)["cases"]
    for row in rows:
        assert row["closed_trades"] == 0 and row["win_rate"] is None
        assert row["mean_net_pnl"] is None and row["descriptive_bootstrap"] is None
        assert row["total_return"] == 0 and row["sample_status"] == "insufficient_samples"
    assert all(not r["all_development_cells_pass"] for r in report([ds])["screens"])
    with pytest.raises(ValueError, match="duplicate"):
        report([ds,ds])
    with pytest.raises(ValueError, match="at least one"):
        report([])
    with pytest.raises(ValueError, match="31–5000"):
        study(dataset([100]*30))
    with pytest.raises(TypeError, match="validated"):
        study(ds.trades)


def test_screen_requires_return_expectancy_risk_count_and_win_rate():
    base = {"sample_status":"descriptive_sample_only", "total_return":.02,
            "mean_net_pnl":1, "max_drawdown":.06, "liquidations":0,
            "halt_reason":None, "win_rate":.25}
    improved = {**base, "total_return":.04, "mean_net_pnl":2,
                "max_drawdown":.05, "win_rate":.32}
    assert _check(improved, base) == []
    for key,value,reason in (
        ("sample_status","insufficient_samples","sample_floor"),
        ("total_return",.02,"net_return"),
        ("mean_net_pnl",None,"net_expectancy"),
        ("mean_net_pnl",.5,"net_expectancy"),
        ("max_drawdown",.07,"drawdown"),
        ("liquidations",1,"liquidation_or_halt"),
        ("halt_reason","drawdown","liquidation_or_halt"),
        ("win_rate",.2,"win_rate"),
        ("win_rate",None,"win_rate"),
    ):
        assert _check({**improved,key:value},base) == [reason]


def test_bootstrap_and_slippage_excludes_liquidation_trigger():
    assert _interval([1]*29) is None
    bounds = _interval([1]*MIN_CLOSED)
    assert bounds["nominal95_win_rate"] == [1,1]
    assert bounds["nominal95_mean_net_pnl"] == [1,1]
    t = datetime(2025,1,1,tzinfo=UTC)
    r = BASE.slippage_bps/10_000
    fills = [FuturesFill(t,"open",1,2,100*(1+r),0,None,"signal"),
             FuturesFill(t,"close",1,2,100*(1-r),0,-1,"terminal"),
             FuturesFill(t,"open",-1,2,100*(1-r),0,None,"signal"),
             FuturesFill(t,"close",-1,2,100*(1+r),0,-1,"signal"),
             FuturesFill(t,"close",-1,2,200,0,-1000,"liquidation")]
    assert _slippage(fills,BASE) == pytest.approx(4*2*100*r)


def test_cli_from_subprocess_and_invalid_input(tmp_path,capsys):
    p = tmp_path/"synthetic.json"
    save_dataset(dataset([100]*31),p)
    repo = Path(__file__).resolve().parents[1]
    cmd = [sys.executable,"-B","-m","tradebot.entry_filter_research","--dataset",str(p)]
    completed = run(cmd,cwd=repo,capture_output=True,text=True,check=True)
    assert json.loads(completed.stdout)["studies"][0]["data_status"] == "synthetic"
    assert main(["--dataset",str(p)]) == 0
    assert json.loads(capsys.readouterr().out)["winner"] is None
    p.write_text("{}")
    with pytest.raises(SystemExit) as exc:
        main(["--dataset",str(p)])
    assert exc.value.code == 2
    invalid = run(cmd,cwd=repo,capture_output=True,text=True,check=False)
    assert invalid.returncode == 2 and invalid.stdout == ""
