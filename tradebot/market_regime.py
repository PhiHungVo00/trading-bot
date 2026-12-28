"""Point-in-time eligibility labels for offline crypto paper research."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from statistics import median

from .models import Candle, finite_number

_POLICY_VERSION = 1
_FAMILIES = {"trend_following": {"trend_up", "trend_down"}, "range_reversion": {"range"}}


@dataclass(frozen=True, slots=True)
class Thresholds:
    """Versioned research thresholds, constrained by fixed policy limits."""

    schema_version: int = 1
    profile: str = "default-v1"
    recent_bars: int = 12
    baseline_bars: int = 48
    trend_efficiency: float = 0.65
    trend_move_bps: float = 150
    range_efficiency: float = 0.30
    range_move_bps: float = 100
    volatility_multiplier: float = 2.5
    volatility_floor_bps: float = 35
    volatility_ceiling_bps: float = 450
    shock_bps: float = 900
    max_spread_bps: float = 20
    max_round_trip_bps: float = 65
    min_range_to_cost: float = 2.5
    max_depth_fraction: float = 0.01
    max_evidence_age_seconds: int = 60

    def __post_init__(self) -> None:
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError("unsupported threshold schema_version")
        if not isinstance(self.profile, str) or not self.profile.strip() or len(self.profile) > 100:
            raise ValueError("profile must be a nonempty identifier of up to 100 characters")
        for name, low, high in (
            ("recent_bars", 8, 96), ("baseline_bars", 24, 512),
            ("max_evidence_age_seconds", 1, 120),
        ):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{name} must be an integer in [{low}, {high}]")
        if self.baseline_bars < 2 * self.recent_bars:
            raise ValueError("baseline_bars must be at least twice recent_bars")
        for name, low, high in (
            ("trend_efficiency", 0.50, 1), ("trend_move_bps", 1, 2500),
            ("range_efficiency", 0, 0.45), ("range_move_bps", 0, 1000),
            ("volatility_multiplier", 1.25, 5), ("volatility_floor_bps", 1, 200),
            ("volatility_ceiling_bps", 10, 600), ("shock_bps", 25, 1200),
            ("max_spread_bps", 1, 50), ("max_round_trip_bps", 1, 100),
            ("min_range_to_cost", 2, 20), ("max_depth_fraction", 0.00001, 0.02),
        ):
            value = finite_number(name, getattr(self, name))
            if not low <= value <= high:
                raise ValueError(f"{name} must be in [{low}, {high}]")
        if self.range_move_bps >= self.trend_move_bps:
            raise ValueError("range_move_bps must be below trend_move_bps")
        if not self.volatility_floor_bps <= self.volatility_ceiling_bps <= self.shock_bps:
            raise ValueError("volatility floor, ceiling, and shock thresholds must be ascending")


def utc_timestamp(value: object) -> datetime:
    """Parse an ISO 8601 UTC timestamp with an explicit offset."""
    if not isinstance(value, str) or "T" not in value or not value.endswith(("Z", "+00:00")):
        raise ValueError("expected an ISO 8601 UTC timestamp")
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _closed_window(
    rows: list, as_of: datetime, interval: timedelta, count: int,
) -> tuple[list[Candle], str | None]:
    visible = []
    try:
        for row in rows:
            opened = utc_timestamp(row["timestamp"])
            if opened + interval > as_of:
                continue
            available = utc_timestamp(row["available_at"])
            if available > as_of:
                continue
            if available < opened + interval:
                return [], "bar_available_before_close"
            if visible and opened <= visible[-1][0]:
                return [], "duplicate_or_out_of_order_bars"
            visible.append((opened, row))
    except (KeyError, TypeError, ValueError, OverflowError):
        return [], "invalid_bar_timing"

    if not visible:
        return [], "not_enough_closed_bars"
    if as_of - (visible[-1][0] + interval) >= interval:
        return [], "stale_closed_bars"
    if len(visible) < count:
        return [], "not_enough_closed_bars"
    window = visible[-count:]
    if any(after - before != interval for (before, _), (after, _) in zip(window, window[1:])):
        return [], "missing_or_irregular_bars"
    try:
        candles = [Candle(opened, row["open"], row["high"], row["low"], row["close"], row["volume"])
                   for opened, row in window]
    except (KeyError, TypeError, ValueError, OverflowError):
        return [], "invalid_ohlcv"
    if any(bar.volume == 0 for bar in candles):
        return [], "zero_volume_bar"
    return candles, None


def _measure(candles: list[Candle], thresholds: Thresholds) -> tuple[str, dict]:
    closes = [math.log(bar.close) for bar in candles]
    returns = [(right - left) * 10_000 for left, right in zip(closes, closes[1:])]
    baseline = returns[:-thresholds.recent_bars]
    recent = returns[-thresholds.recent_bars:]
    recent_candles = candles[-thresholds.recent_bars:]
    widths = [(math.log(bar.high) - math.log(bar.low)) * 10_000 for bar in recent_candles]
    rms = math.sqrt(math.fsum(value * value for value in recent) / len(recent))
    baseline_rms = math.sqrt(math.fsum(value * value for value in baseline) / len(baseline))
    move = math.fsum(recent)
    path = math.fsum(abs(value) for value in recent)
    efficiency = min(1.0, abs(move) / path) if path else 0.0
    max_move = max(max(widths), max(abs(value) for value in recent))
    metrics = {
        "last_bar_open_time": candles[-1].timestamp.isoformat(),
        "window_bars": len(candles),
        "recent_rms_bps": rms,
        "baseline_rms_bps": baseline_rms,
        "recent_move_bps": move,
        "directional_efficiency": efficiency,
        "median_bar_range_bps": median(widths),
        "max_recent_bar_move_bps": max_move,
    }
    volatility_limit = min(
        thresholds.volatility_ceiling_bps,
        max(thresholds.volatility_floor_bps, baseline_rms * thresholds.volatility_multiplier),
    )
    if rms >= volatility_limit or max_move >= thresholds.shock_bps:
        return "volatile", metrics
    midpoint = len(recent) // 2
    first_half = math.fsum(recent[:midpoint])
    second_half = math.fsum(recent[midpoint:])
    if efficiency >= thresholds.trend_efficiency and abs(move) >= thresholds.trend_move_bps:
        if first_half > 0 and second_half > 0:
            return "trend_up", metrics
        if first_half < 0 and second_half < 0:
            return "trend_down", metrics
    if efficiency <= thresholds.range_efficiency and abs(move) <= thresholds.range_move_bps:
        return "range", metrics
    return "uncertain", metrics


def _market_gates(
    market: str, product: str, evidence: object, as_of: datetime, max_age: float,
    typical_range: float | None, thresholds: Thresholds,
) -> tuple[list[str], dict]:
    if evidence is None:
        return ["missing_cost_and_liquidity_evidence"], {}
    try:
        available = utc_timestamp(evidence["available_at"])
        if available > as_of:
            return ["missing_cost_and_liquidity_evidence"], {}
        observed = utc_timestamp(evidence["observed_at"])
        if observed > as_of or available < observed:
            return ["invalid_evidence_timing"], {}
        age = (as_of - observed).total_seconds()
        if age > max_age:
            return ["stale_cost_and_liquidity_evidence"], {}
        if evidence["market"] != market:
            return ["evidence_market_mismatch"], {}
        spread = finite_number("spread_bps", evidence["spread_bps"])
        fee = finite_number("taker_fee_bps_per_side", evidence["taker_fee_bps_per_side"])
        slippage = finite_number("slippage_bps_per_side", evidence["slippage_bps_per_side"])
        notional = finite_number("paper_notional_quote", evidence["paper_notional_quote"])
        bid = finite_number("bid_depth_quote", evidence["bid_depth_quote"])
        ask = finite_number("ask_depth_quote", evidence["ask_depth_quote"])
        carry = 0.0
        if product == "linear_perpetual":
            if "funding_bps_round_trip" not in evidence:
                return ["missing_funding_cost_evidence"], {}
            carry = finite_number("funding_bps_round_trip", evidence["funding_bps_round_trip"])
        if not (0 < spread <= 10_000 and 0 <= fee <= 10_000 and 0 < slippage <= 10_000
                and 0 <= carry <= 10_000 and notional > 0 and bid >= 0 and ask >= 0):
            return ["invalid_cost_or_liquidity_evidence"], {}
    except (KeyError, TypeError, ValueError, OverflowError):
        return ["invalid_cost_or_liquidity_evidence"], {}

    round_trip = spread + 2 * fee + 2 * slippage + carry
    reasons = []
    if notional > thresholds.max_depth_fraction * min(bid, ask):
        reasons.append("depth_too_thin")
    if spread > thresholds.max_spread_bps:
        reasons.append("spread_too_wide")
    if round_trip > thresholds.max_round_trip_bps:
        reasons.append("round_trip_cost_too_high")
    if typical_range is not None and typical_range < thresholds.min_range_to_cost * round_trip:
        reasons.append("range_too_small_relative_to_cost")
    return reasons, {
        "evidence_age_seconds": age,
        "round_trip_cost_bps": round_trip,
        "spread_bps": spread,
        "paper_notional_quote": notional,
        "min_side_depth_quote": min(bid, ask),
        "funding_cost_bps": carry,
    }


def evaluate(snapshot: dict, *, as_of: datetime, thresholds: Thresholds = Thresholds()) -> dict:
    """Evaluate one market at an explicit cutoff using only then-available observations."""
    if not isinstance(as_of, datetime) or as_of.utcoffset() is None:
        raise ValueError("as_of must be a timezone-aware datetime")
    as_of = as_of.astimezone(timezone.utc)
    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be an object")
    market = snapshot.get("market")
    product = snapshot.get("product")
    interval_seconds = snapshot.get("interval_seconds")
    rows = snapshot.get("bars")
    if not isinstance(market, str) or not market.strip():
        raise ValueError("market must identify one venue and instrument")
    if product not in ("spot", "linear_perpetual"):
        raise ValueError("product must be spot or linear_perpetual")
    if type(interval_seconds) is not int or not 60 <= interval_seconds <= 86_400:
        raise ValueError("interval_seconds must be an integer from 60 through 86400")
    if not isinstance(rows, list):
        raise ValueError("bars must be an array")

    count = thresholds.recent_bars + thresholds.baseline_bars + 1
    interval = timedelta(seconds=interval_seconds)
    candles, data_issue = _closed_window(rows, as_of, interval, count)
    reasons = [data_issue] if data_issue else []
    regime, metrics = ("insufficient_data", {}) if data_issue else _measure(candles, thresholds)
    gate_reasons, cost_metrics = _market_gates(
        market, product, snapshot.get("evidence"), as_of,
        min(interval_seconds, thresholds.max_evidence_age_seconds),
        metrics.get("median_bar_range_bps"), thresholds,
    )
    reasons.extend(gate_reasons)
    if regime == "volatile":
        reasons.append("volatility_abstention")
    elif regime == "uncertain":
        reasons.append("mixed_regime_evidence")

    families = {}
    for family, regimes in _FAMILIES.items():
        family_reasons = list(reasons)
        if regime not in regimes:
            family_reasons.append("regime_mismatch")
        families[family] = {"eligible": not family_reasons, "reasons": family_reasons}

    eligible = [family for family, result in families.items() if result["eligible"]]
    return {
        "mode": "paper_research_only",
        "policy_version": _POLICY_VERSION,
        "thresholds": asdict(thresholds),
        "as_of": as_of.isoformat(),
        "market": market,
        "product": product,
        "interval_seconds": interval_seconds,
        "required_bars": count,
        "regime": regime,
        "decision": "eligible_for_research" if eligible else "abstain",
        "eligible_families": eligible,
        "gate_reasons": reasons,
        "families": families,
        "metrics": metrics | cost_metrics,
    }
