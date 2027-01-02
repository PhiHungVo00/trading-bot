"""Evaluate structured event risk from a local news snapshot for paper research."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, fields
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


@dataclass(frozen=True, slots=True)
class Rule:
    category: str
    hosts: frozenset[str]
    score: int
    scheduled: bool = False


FED = frozenset({"www.federalreserve.gov"})
BLS = frozenset({"www.bls.gov"})
SEC = frozenset({"www.sec.gov"})
COINBASE = frozenset({"status.coinbase.com"})
ETHEREUM = frozenset({"blog.ethereum.org"})
RULES = {
    "rate_decision": Rule("macro", FED, 3, scheduled=True),
    "inflation_release": Rule("macro", BLS, 3, scheduled=True),
    "exchange_maintenance": Rule("exchange", COINBASE, 2, scheduled=True),
    "exchange_degraded": Rule("exchange", COINBASE, 2),
    "exchange_outage": Rule("exchange", COINBASE, 4),
    "market_structure_decision": Rule("regulation", SEC, 2),
    "trading_suspension": Rule("regulation", SEC, 3),
    "protocol_upgrade": Rule("protocol", ETHEREUM, 2, scheduled=True),
    "network_disruption": Rule("protocol", ETHEREUM, 3),
    "confirmed_security_incident": Rule("security", ETHEREUM | COINBASE, 4),
}
VENUE_HOSTS = {"status.coinbase.com": "coinbase"}
RISK_LEVELS = ("unknown", "low", "moderate", "high", "critical")
UTC_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)")
SYMBOL_PATTERN = re.compile(r"[A-Z0-9][A-Z0-9._/-]{0,39}")
ID_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}")
VENUE_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")


@dataclass(frozen=True, slots=True)
class Policy:
    schema_version: int = 1
    max_snapshot_age_seconds: int = 900
    max_observation_age_seconds: int = 86400
    scheduled_lead_seconds: int = 1800
    reduce_score: int = 2
    pause_score: int = 4

    def __post_init__(self) -> None:
        if any(type(getattr(self, field.name)) is not int for field in fields(self)):
            raise ValueError("policy values must be integers")
        if self.schema_version != 1:
            raise ValueError("unsupported policy schema version")
        ages = (self.max_snapshot_age_seconds, self.max_observation_age_seconds)
        if any(not 1 <= age <= 604800 for age in ages):
            raise ValueError("policy maximum ages must be between 1 and 604800 seconds")
        if not 0 <= self.scheduled_lead_seconds <= 86400:
            raise ValueError("policy scheduled lead must be between 0 and 86400 seconds")
        if not 1 <= self.reduce_score < self.pause_score <= 4:
            raise ValueError("policy scores must satisfy 1 <= reduce_score < pause_score <= 4")


def utc(value: object) -> datetime:
    if not isinstance(value, str) or not UTC_PATTERN.fullmatch(value):
        raise ValueError("expected UTC timestamp with Z or +00:00")
    return datetime.fromisoformat(value)


def matches(pattern: re.Pattern[str], value: object) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def official_host(url: object) -> str | None:
    if not isinstance(url, str) or not url.isascii() or any(c.isspace() or ord(c) < 33 for c in url):
        return None
    try:
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.hostname == parts.netloc.lower():
            return parts.hostname
    except ValueError:
        pass
    return None


def result_row(item_id: str | None, status: str, reason: str, score: int = 0) -> dict:
    return {
        "item_id": item_id,
        "status": status,
        "risk_level": RISK_LEVELS[score],
        "reason": reason,
        "score": score or None,
    }


def assess_item(item: dict, observed: datetime | None, as_of: datetime, symbol: str,
                venue: str | None, synthetic: bool, policy: Policy) -> tuple[str, str, int]:
    scope = item.get("scope")
    symbols = item.get("symbols")
    if isinstance(symbols, list) and all(matches(SYMBOL_PATTERN, tag) for tag in symbols):
        if scope in ("symbols", None) and symbols and symbol not in symbols:
            return "excluded", "other_symbol", 0
    if (not isinstance(symbols, list) or not all(matches(SYMBOL_PATTERN, tag) for tag in symbols)
            or len(set(symbols)) != len(symbols)
            or not ((scope == "broad_market" and not symbols) or (scope == "symbols" and symbols))):
        return "refused", "ambiguous_scope", 0
    if item.get("is_synthetic") is not synthetic:
        return "refused", "synthetic_mode_mismatch", 0

    event_type = item.get("event_type")
    rule = RULES.get(event_type) if isinstance(event_type, str) else None
    if rule is None or item.get("category") != rule.category:
        return "refused", "unsupported_event_metadata", 0
    host = official_host(item.get("url"))
    if host not in rule.hosts:
        return "refused", "unverified_source", 0
    source_venue = VENUE_HOSTS.get(host)
    if source_venue:
        if item.get("venue") != source_venue:
            return "refused", "ambiguous_venue", 0
        if venue is None:
            return "refused", "evaluation_venue_required", 0
        if venue != source_venue:
            return "excluded", "other_venue", 0
    elif item.get("venue") is not None:
        return "refused", "unsupported_venue_scope", 0

    try:
        published, event, expires = (utc(item.get(key)) for key in ("published_at", "event_at", "expires_at"))
    except ValueError:
        return "refused", "invalid_event_times", 0
    if observed is None or published > observed or expires <= max(event, observed):
        return "refused", "inconsistent_event_times", 0
    if expires <= as_of:
        return "refused", "event_expired", 0
    if as_of - observed > timedelta(seconds=policy.max_observation_age_seconds):
        return "refused", "observation_stale", 0
    if rule.scheduled:
        if event < published:
            return "refused", "schedule_before_announcement", 0
        if event - as_of > timedelta(seconds=policy.scheduled_lead_seconds):
            return "excluded", "outside_scheduled_window", 0
        return "scheduled", "scheduled_risk_window", rule.score
    if event > observed:
        return "refused", "incident_after_observation", 0
    return "active", "official_event_in_risk_window", rule.score


def report(*, as_of: datetime, symbol: str, venue: str | None, synthetic: bool, policy: Policy) -> dict:
    return {
        "schema_version": 1,
        "paper_only": True,
        "is_synthetic": synthetic,
        "as_of": as_of.isoformat(),
        "symbol": symbol,
        "venue": venue,
        "policy": {field.name: getattr(policy, field.name) for field in fields(policy)},
        "recommendation": "abstain",
        "source_status": None,
        "warnings": [],
        "events": [],
    }


def evaluate(snapshot: object, *, as_of: datetime, symbol: str, venue: str | None = None,
             synthetic: bool = False, policy: Policy = Policy()) -> dict:
    """Return the risk context at the requested UTC cutoff using only visible observations."""
    current = report(as_of=as_of, symbol=symbol, venue=venue, synthetic=synthetic, policy=policy)
    warnings = current["warnings"]
    if (not isinstance(snapshot, dict) or type(snapshot.get("schema_version")) is not int
            or snapshot["schema_version"] != 1 or not isinstance(snapshot.get("items"), list)):
        warnings.append("invalid_snapshot_schema")
        return current
    try:
        generated = utc(snapshot.get("generated_at"))
    except ValueError:
        warnings.append("invalid_snapshot_timestamp")
        return current
    if generated > as_of:
        warnings.append("snapshot_after_cutoff")
        return current

    source_status = snapshot.get("source_status")
    if source_status not in ("ok", "partial", "stale", "error", "offline"):
        warnings.append("unknown_source_status")
        return current
    current["source_status"] = source_status
    if source_status in ("error", "offline"):
        current["recommendation"] = "pause"
        warnings.append("source_unavailable")
        return current
    if source_status == "stale" or as_of - generated > timedelta(seconds=policy.max_snapshot_age_seconds):
        warnings.append("snapshot_stale")
        return current
    if source_status == "partial":
        warnings.append("source_partial")
        return current

    visible = []
    for item in snapshot["items"]:
        if not isinstance(item, dict):
            current["events"].append(result_row(None, "refused", "invalid_item"))
            continue
        try:
            observed = utc(item.get("observed_at"))
        except ValueError:
            observed = None
        # Filter before grouping IDs or validating other fields to preserve causal replay.
        if observed is not None and observed > as_of:
            continue
        item_id = item.get("id")
        if not matches(ID_PATTERN, item_id):
            current["events"].append(result_row(None, "refused", "invalid_item_id"))
            continue
        visible.append((item_id, observed, item))

    counts = Counter(item_id for item_id, _, _ in visible)
    duplicate_ids = sorted(item_id for item_id, count in counts.items() if count > 1)
    for item_id in duplicate_ids:
        current["events"].append(result_row(item_id, "refused", "duplicate_id"))
    for item_id, observed, item in visible:
        if counts[item_id] > 1:
            continue
        if observed is not None and observed > generated:
            status, reason, score = "refused", "observation_after_snapshot", 0
        else:
            status, reason, score = assess_item(item, observed, as_of, symbol, venue, synthetic, policy)
        current["events"].append(result_row(item_id, status, reason, score))
    current["events"].sort(key=lambda row: (row["item_id"] or "", row["reason"]))
    highest = max((row["score"] or 0 for row in current["events"]), default=0)
    if any(row["status"] == "refused" for row in current["events"]):
        warnings.append("event_metadata_refused")
    if highest >= policy.pause_score:
        current["recommendation"] = "pause"
    elif highest >= policy.reduce_score:
        current["recommendation"] = "reduce"
    elif not warnings:
        warnings.append("no_qualifying_event")
    return current


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def reject_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant {value}")


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="local news snapshot JSON")
    parser.add_argument("--as-of", required=True, help="evaluation cutoff in UTC")
    parser.add_argument("--symbol", required=True, help="exact market symbol, e.g. BTCUSDT")
    parser.add_argument("--venue", help="market venue, e.g. coinbase")
    parser.add_argument("--policy", type=Path, help="version 1 policy overrides as JSON")
    parser.add_argument("--synthetic", action="store_true", help="evaluate explicitly synthetic items")
    args = parser.parse_args(argv)
    try:
        as_of = utc(args.as_of)
    except ValueError as exc:
        parser.error(str(exc))
    if not matches(SYMBOL_PATTERN, args.symbol):
        parser.error("--symbol must be an uppercase market identifier")
    if args.venue is not None and not matches(VENUE_PATTERN, args.venue):
        parser.error("--venue must be a lowercase venue identifier")

    kwargs = dict(as_of=as_of, symbol=args.symbol, venue=args.venue, synthetic=args.synthetic)
    current = report(**kwargs, policy=Policy())
    exit_code = 2
    try:
        overrides = read_json(args.policy) if args.policy else {"schema_version": 1}
        if not isinstance(overrides, dict) or "schema_version" not in overrides:
            raise ValueError("policy version is required")
        policy = Policy(**overrides)
    except (OSError, ValueError, TypeError):
        current["warnings"].append("invalid_policy")
    else:
        current["policy"] = report(**kwargs, policy=policy)["policy"]
        try:
            snapshot = read_json(args.input)
        except OSError:
            current["recommendation"] = "pause"
            current["warnings"].append("snapshot_unavailable")
        except (ValueError, RecursionError):
            current["warnings"].append("invalid_snapshot_json")
        else:
            current = evaluate(snapshot, **kwargs, policy=policy)
            exit_code = 0 if current["source_status"] is not None else 2

    print(json.dumps(current, indent=2, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
