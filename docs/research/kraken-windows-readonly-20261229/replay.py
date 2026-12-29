"""Replay a preregistered prospectively collected public-feed prefix; no network."""
import argparse
import hashlib
import json
import math
import statistics
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from tradebot.models import Candle
from tradebot.paper import run_paper
from tradebot.strategy import BuyAndHold, RSIMeanReversion, SMACrossover


def instant(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc)


def measure(history):
    closes = [b.close for b in history[-13:]]
    net = closes[-1] - closes[0]
    denom = math.fsum(abs(a - b) for a, b in zip(closes, closes[1:]))
    return abs(net) / denom if denom else 0.0, net


class Lagged:
    def __init__(self, name):
        self.name = name

    def _select(self, history, activation=False):
        history = history[:-1]  # one additional entire elapsed minute from received input
        if self.name == "cash":
            return 0
        strategy = {"hold": BuyAndHold(), "sma": SMACrossover(), "rsi": RSIMeanReversion()}.get(self.name)
        if strategy:
            decide = getattr(strategy, "activation_signal", strategy.signal) if activation else strategy.signal
            return decide(history)
        if len(history) < 20:
            return 0
        efficiency, move = measure(history)
        if efficiency >= .65:
            return 1 if move > 0 and history[-1].close > statistics.fmean(c.close for c in history[-20:]) else -1
        return RSIMeanReversion().signal(history) if efficiency <= .30 else 0

    def signal(self, history):
        return self._select(history)

    def activation_signal(self, history):
        return self._select(history, True)


def integer(value):
    if type(value) is not int or not 0 <= value:
        raise ValueError("expected non-negative integer")
    return value


def parse_rows(rows):
    if not isinstance(rows, list):
        raise ValueError("invalid rows shape")
    result = []
    for row in rows:
        if not isinstance(row, list) or len(row) != 6 or integer(row[0]) % 60:
            raise ValueError("invalid closed row")
        if any(type(v) not in (int, float) for v in row[1:]):
            raise ValueError("invalid numeric fields")
        result.append(Candle(instant(row[0] * 1000), *row[1:]))
    if any((b.timestamp - a.timestamp).total_seconds() != 60 for a, b in zip(result, result[1:])):
        raise ValueError("unclosed fragment or gap")
    return result


def parse_log(raw):
    if len(raw) > 262144:
        raise ValueError("observation log too large")
    records = [json.loads(line) for line in raw.splitlines()]
    if not records or len(records) > 17 or not all(isinstance(r, dict) for r in records):
        raise ValueError("invalid record count/shape")
    terminal = records[-1]
    if terminal.get("status") not in ("stopped", "complete"):
        raise ValueError("missing terminal event; no claim of successful run")
    observations = []
    prev = None
    end = None
    for i, r in enumerate(records[:-1]):
        if set(r) != {"status", "index", "start_ms", "receipt_ms", "rtt_ms", "rows"} or r["status"] != "accepted" or integer(r["index"]) != i:
            raise ValueError("invalid observation record")
        start, receipt, rtt = [integer(r[k]) for k in ("start_ms", "receipt_ms", "rtt_ms")]
        if rtt > 8000 or abs(receipt - start - rtt) > 250 or receipt // 60000 != start // 60000 or receipt < start or (end is not None and start <= end):
            raise ValueError("invalid poll timing")
        rows = parse_rows(r["rows"])
        if (i == 0 and not 60 <= len(rows) <= 65) or (i and len(rows) != 1):
            raise ValueError("invalid accepted row count")
        last = int(rows[-1].timestamp.timestamp())
        if last != start // 60000 * 60 - 60 or (prev is not None and last != prev + 60):
            raise ValueError("invalid closed-minute continuity")
        observations.append((rows, receipt, rtt))
        prev, end = last, receipt
    n = len(observations)
    attempts, accepted, observed = [integer(terminal[k]) for k in ("attempts", "accepted", "observed_ms")]
    if accepted != n or attempts not in (n, min(n+1, 16)) or (end is not None and observed < end):
        raise ValueError("invalid terminal state")
    if terminal["status"] == "complete" and (attempts != 16 or n != 16):
        raise ValueError("incomplete cohort")
    if terminal["status"] == "stopped" and terminal.get("reason") not in ("clock", "transport", "http", "payload", "market_validation", None):
        raise ValueError("unknown stop reason")
    return observations, terminal


def market(history):
    eff, move = measure(history)
    window = history[-16:]
    return {
        "move15m_pct": round((window[-1].close / window[0].close - 1) * 100, 5),
        "range15m_pct": round((max(b.high for b in window[1:]) / min(b.low for b in window[1:]) - 1) * 100, 5),
        "eff12": round(eff, 5),
        "regime": ("trend_up" if move > 0 else "trend_down") if eff >= .65 else ("range" if eff <= .30 else "uncertain"),
    }


def summarize(status):
    basis = real = 0.
    wins = losses = ties = 0
    for trade in status["trades"]:
        if trade["side"] == "buy":
            basis = trade["price"] * trade["quantity"] + trade["fee"]
        else:
            net = trade["price"] * trade["quantity"] - trade["fee"] - basis
            real += net
            wins += net > 1e-8
            losses += net < -1e-8
            ties += abs(net) <= 1e-8
            basis = 0.
    init = status["initial_cash"]
    pnl = status["final_equity"] - init
    vnd_scale = 10_000_000 / init  # not an FX rate; normalized to requested starting capital.
    return {
        "normalized_virtual_equity_vnd": round(status["final_equity"] * vnd_scale),
        "normalized_marked_pnl_vnd": round(pnl * vnd_scale),
        "normalized_realized_pnl_vnd": round(real * vnd_scale),
        "normalized_open_pnl_vnd": round((pnl - real) * vnd_scale),
        "normalized_charged_fees_vnd": round(status["total_fees"] * vnd_scale),
        "net_return_pct": round(pnl / init * 100, 6),
        "drawdown_pct": round(status["max_drawdown_pct"], 6),
        "open_position": status["quantity"] != 0,
        "fills": status["trade_count"],
        "closed": status["closed_trades"], "wins": wins, "losses": losses, "ties": ties,
        "win_rate": wins / status["closed_trades"] if status["closed_trades"] else None,
        "risk_halted": status["risk_halted"],
    }


def replay(raw):
    observations, terminal = parse_log(raw)
    output = {"purpose": "preregistered prospective-data replay; NOT live paper execution",
              "source": "Kraken public spot XBT/USD 1m", "initial_normalized_vnd": 10_000_000,
              "transcript_sha256": hashlib.sha256(raw).hexdigest(), "attempts": terminal["attempts"],
              "accepted": len(observations), "forward_updates": max(0, len(observations)-1),
              "terminal": terminal, "exchange_orders": 0, "observations": []}
    if not observations:
        return output
    history = []
    with tempfile.TemporaryDirectory(prefix="kraken-window-cohort-") as tmp:
        for i, (rows, receipt, rtt) in enumerate(observations):
            history.extend(rows)
            out = {"receive_utc": instant(receipt).isoformat(), "last_bar_end_utc": instant((int(history[-1].timestamp.timestamp())+60)*1000).isoformat(),
                   "rtt_ms": rtt, "warmup": i == 0, "market": market(history)}
            accounts = {}
            for cost, (fee, slip) in {"nominal": (80., 5.), "stress": (160., 10.)}.items():
                for name in ("cash", "hold", "sma", "rsi", "adaptive"):
                    key = cost + "-" + name
                    state = run_paper(rows, Lagged(name), Path(tmp)/(key+".sqlite"), initial_cash=10000.,
                                      fee_bps=fee, slippage_bps=slip, allocation=.1, symbol="KRAKEN:XBT/USD",
                                      strategy_id="windows-cohort-lag1-"+name, max_drawdown=.02,
                                      interval_seconds=60, warmup=True, as_of=instant(receipt))
                    accounts[key] = summarize(state)
            out["accounts"] = accounts
            output["observations"].append(out)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("transcript", type=Path, help="private collector JSON lines; do not commit")
    args = parser.parse_args()
    print(json.dumps(replay(args.transcript.read_bytes()), indent=2, allow_nan=False))
