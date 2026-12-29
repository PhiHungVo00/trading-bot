"""Offline synthetic risk-budget study, not a venue, fill engine, or trading signal."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from dataclasses import asdict, dataclass

Q = 10_000
MAX_CASH = 10**12
OBS = frozenset("event_ms received_ms decision_ms direction regime support_bps volatility_bps "
                "depth_unit bid_depth_quote ask_depth_quote fee_bps slippage_bps "
                "funding_debit_bps maintenance_bps".split())
SETTLEMENT = frozenset(("settled_ms", "directional_return_bps", "adverse_excursion_bps"))


def _integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("integer outside research bounds")
    return value


def _fields(obj, keys):
    if not isinstance(obj, dict) or set(obj) != keys:
        raise ValueError("invalid research fields")


def _ceil(n, d):
    return -(-n // d)


@dataclass(frozen=True)
class Config:
    initial_cash: int = 1_000_000
    risk_bps: int = 100
    margin_bps: int = 1000
    gross_bps: int = 5000
    max_leverage: int = 6
    max_drawdown_bps: int = 800
    max_age_ms: int = 5000

    def __post_init__(self):
        _integer(self.initial_cash, 1, MAX_CASH)
        _integer(self.risk_bps, 10, 200)
        _integer(self.margin_bps, 10, 2500)
        _integer(self.gross_bps, 10, Q)
        _integer(self.max_leverage, 1, 10)
        _integer(self.max_drawdown_bps, 100, 1000)
        _integer(self.max_age_ms, 1, 60_000)


def _abstain(reason):
    return {"action": "abstain", "reason": reason, "notional_quote": 0, "leverage": None}


def _observation(obs):
    _fields(obs, OBS)
    decision = _integer(obs["decision_ms"], 1, 2**53)
    for k in ("event_ms", "received_ms"):
        if obs[k] is not None:
            _integer(obs[k], 1, 2**53)
    for k, low, high in (("direction", -1, 1), ("support_bps", 0, Q),
                         ("volatility_bps", 1, Q), ("fee_bps", 0, 1000),
                         ("slippage_bps", 0, 1000), ("funding_debit_bps", 0, Q),
                         ("maintenance_bps", 1, Q), ("bid_depth_quote", 1, MAX_CASH),
                         ("ask_depth_quote", 1, MAX_CASH)):
        if obs[k] is not None:
            _integer(obs[k], low, high)
    if obs["regime"] not in (None, "aligned", "neutral", "adverse"):
        raise ValueError("unknown regime")
    if obs["depth_unit"] not in (None, "synthetic_quote_units", "native_unknown"):
        raise ValueError("unknown depth unit")
    return decision


def _drawdown(equity, peak):
    return _ceil(max(0, peak - equity) * Q, peak)


def size(config, obs, equity, peak, *, policy, cost_multiplier):
    """Compute a local risk ceiling using ONLY observations known at decision time."""
    _observation(obs)
    _integer(equity, 0, MAX_CASH)
    _integer(peak, max(1, equity), MAX_CASH)
    _integer(cost_multiplier, 1, 2)
    if policy not in ("fixed2", "adaptive"):
        raise ValueError("unknown paper study policy")
    dd = _drawdown(equity, peak)
    if dd >= config.max_drawdown_bps or not equity:
        return _abstain("drawdown-stop")
    if any(v is None for v in obs.values()):
        return _abstain("missing-evidence")
    if obs["depth_unit"] != "synthetic_quote_units":
        return _abstain("unverified-depth-unit")
    if not obs["event_ms"] <= obs["received_ms"] <= obs["decision_ms"]:
        return _abstain("future-or-reversed-observation")
    if obs["decision_ms"] - obs["event_ms"] > config.max_age_ms:
        return _abstain("stale-observation")
    if not obs["direction"] or obs["regime"] == "adverse" or obs["support_bps"] < 6000:
        return _abstain("weak-or-adverse-signal")
    planning_move = 2 * obs["volatility_bps"] + 100
    costs = 2 * cost_multiplier * (obs["fee_bps"] + obs["slippage_bps"]) + obs["funding_debit_bps"]
    loss_bps = planning_move + costs
    margin_need = loss_bps + obs["maintenance_bps"] + 200
    buffer_cap = Q // margin_need
    if policy == "fixed2":
        signal_cap, weight = 2, 100
    elif obs["regime"] == "neutral":
        signal_cap, weight = 1, 25
    elif obs["support_bps"] < 8000:
        signal_cap, weight = 2, 50
    else:
        signal_cap, weight = config.max_leverage, 100
    leverage = min(buffer_cap, signal_cap, config.max_leverage)
    if leverage < 1:
        return _abstain("insufficient-margin-buffer")
    budget = (equity * config.risk_bps * weight * (config.max_drawdown_bps - dd)
              // (Q * 100 * config.max_drawdown_bps))
    margin_budget = equity * config.margin_bps // Q
    # Reserve two extra whole units for independent upward margin/cost rounding.
    margin_limited = max(0, margin_budget - 2) * leverage * Q // (Q + leverage * costs)
    bounds = {
        "risk": budget * Q // loss_bps,
        "margin": margin_limited,
        "gross": equity * config.gross_bps // Q,
        "depth": min(obs["bid_depth_quote"], obs["ask_depth_quote"]) // 2,
    }
    notional = min(bounds.values())
    if not notional:
        return _abstain("no-room-in-risk-envelope")
    return {
        "action": "scenario-exposure", "reason": "bounded-synthetic-only", "leverage": leverage,
        "notional_quote": notional, "margin_reserve_quote": _ceil(notional, leverage) + _ceil(notional * costs, Q),
        "planning_loss_quote": _ceil(notional * loss_bps, Q), "risk_budget_quote": budget,
        "adverse_planning_bps": planning_move, "cost_reserve_bps": costs,
        "liquidation_screen_margin_bps": margin_need, "drawdown_bps": dd,
        "bounds_quote": bounds, "selected_bounds": [k for k in bounds if bounds[k] == notional],
    }


def _settlement(row, decision):
    _fields(row, SETTLEMENT)
    settled = _integer(row["settled_ms"], decision + 1, 2**53)
    pnl = _integer(row["directional_return_bps"], -10*Q, 10*Q)
    excursion = _integer(row["adverse_excursion_bps"], max(0, -pnl), 10*Q)
    return settled, pnl, excursion


def _check_episodes(episodes):
    if not isinstance(episodes, list) or not 1 <= len(episodes) <= 1000:
        raise ValueError("invalid number of research episodes")
    end = 0
    for episode in episodes:
        _fields(episode, {"observation", "settlement"})
        decision = _observation(episode["observation"])
        if decision <= end:
            raise ValueError("overlapping or out-of-order episode")
        end, ret, excursion = _settlement(episode["settlement"], decision)
        direction = episode["observation"]["direction"]
        if ((direction == 1 and (ret < -Q or excursion > Q))
                or (direction == -1 and ret > Q)):
            raise ValueError("directional move implies a negative synthetic underlying price")


def _replay(config, episodes, policy, multiplier):
    cash = peak = config.initial_cash
    max_dd = wins = losses = ties = 0
    stopped = None
    records = []
    unknown = False
    for index, episode in enumerate(episodes):
        obs = episode["observation"]
        if stopped is None:
            plan = size(config, obs, cash, peak, policy=policy, cost_multiplier=multiplier)
        else:
            plan = _abstain(stopped)
        row = {"episode": index, "decision_ms": obs["decision_ms"], **plan, "net_quote": None}
        if plan["action"] == "abstain":
            if plan["reason"] == "drawdown-stop":
                stopped = "drawdown-stop"
        else:
            settled, ret, excursion = _settlement(episode["settlement"], obs["decision_ms"])
            notional, lev = plan["notional_quote"], plan["leverage"]
            screen = excursion + plan["cost_reserve_bps"] + obs["maintenance_bps"]
            row["settled_ms"] = settled
            # Unknown market effect, never assume a fictional liquidation fill or capped loss.
            if screen * lev >= Q:
                row["action"] = "unknown-outcome"
                row["reason"] = "potential-liquidation-buffer-breach"
                stopped, unknown = "unknown-outcome-stop", True
            else:
                charge = _ceil(notional * plan["cost_reserve_bps"], Q)
                net = notional * ret // Q - charge
                cash += net
                peak = max(peak, cash)
                dd = _drawdown(cash, peak)
                max_dd = max(max_dd, dd)
                wins += int(net > 0)
                ties += int(net == 0)
                losses += int(net < 0)
                row.update({"gross_quote": notional * ret // Q, "cost_quote": charge,
                            "net_quote": net, "equity_quote": cash, "settlement_drawdown_bps": dd})
                if dd >= config.max_drawdown_bps:
                    stopped = "drawdown-stop"
        records.append(row)
    closed = wins + losses + ties
    return {"policy": policy, "cost_multiplier": multiplier, "records": records, "closed": closed,
            "wins": wins, "losses": losses, "ties": ties, "win_rate": wins/closed if closed else None,
            "net_quote": None if unknown else cash-config.initial_cash,
            "return_bps": None if unknown else (cash-config.initial_cash)*Q/config.initial_cash,
            "max_sampled_drawdown_bps": None if unknown else max_dd,
            "halt_reason": stopped, "unquantified_outcome": unknown,
            "abstentions": sum(r["action"] == "abstain" for r in records)}


def study(packet):
    _fields(packet, {"schema", "kind", "config", "episodes"})
    if packet["schema"] != "adaptive-risk-study/1" or packet["kind"] != "synthetic":
        raise ValueError("only explicit synthetic research is supported")
    _fields(packet["config"], set(asdict(Config())))
    config = Config(**packet["config"])
    episodes = packet["episodes"]
    _check_episodes(episodes)
    return {"schema": packet["schema"], "kind": "synthetic", "currency": "normalized-fictional-units",
            "config": asdict(config), "venue_orders": 0, "automatic_promotion": False,
            "measured_market_performance": False,
            "scenarios": [_replay(config, episodes, policy, cost) for policy in ("fixed2", "adaptive")
                          for cost in (1, 2)]}


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON fields")
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="explicit synthetic scenario file, never venue data")
    args = parser.parse_args(argv)
    try:
        with args.file.open("rb") as fh:
            raw = fh.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError("scenario file too large")
        result = study(json.loads(raw, object_pairs_hook=_unique))
    except (ValueError, OSError, UnicodeError, RecursionError):
        parser.exit(2, "invalid synthetic research input\n")
    print(json.dumps(result, allow_nan=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
