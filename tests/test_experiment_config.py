import json
import subprocess
import sys
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tradebot.experiment_config import (
    STRATEGY_REGISTRY,
    ConfigError,
    SignalSemantics,
    parse_config,
)
from tradebot.models import Candle

ROOT = Path(__file__).resolve().parents[1]


def document(name="sma", semantics="spot-event", params=None, **fields):
    strategy = {"name": name, "version": 1}
    if params is not None:
        strategy["parameters"] = params
    return {"schema_version": 1, "signal_semantics": semantics, "strategy": strategy, **fields}


def parse(*args, **kwargs):
    return parse_config(json.dumps(document(*args, **kwargs)))


@pytest.mark.parametrize(("name", "semantics", "params", "minimum"), [
    ("buy-and-hold", "spot-event", {}, 1),
    ("sma", "spot-event", {"fast": 2, "slow": 4}, 5),
    ("rsi", "spot-event", {"period": 6, "oversold": 20, "overbought": 78}, 8),
    ("trend", "futures-target", {"fast": 2, "slow": 4}, 4),
    ("always-long", "futures-target", {}, 1),
    ("always-short", "futures-target", {}, 1),
    ("cash", "futures-target", {}, 1),
])
def test_registry_warmup_is_derived_from_parameters(name, semantics, params, minimum):
    config = parse(name, semantics, params)
    assert config.signal_semantics is SignalSemantics(semantics)
    assert config.minimum_warmup_bars == config.warmup_bars == minimum
    assert config.to_dict()["strategy"]["parameters"] == params
    assert parse(name, semantics, params, warmup_bars=minimum + 2).warmup_bars == minimum + 2
    with pytest.raises(ConfigError, match=f"at least {minimum}"):
        parse(name, semantics, params, warmup_bars=minimum - 1)


def test_config_and_registry_are_immutable():
    config = parse("sma")
    with pytest.raises(FrozenInstanceError):
        config.warmup_bars = 99
    with pytest.raises(FrozenInstanceError):
        config.parameters.slow = 99
    with pytest.raises(FrozenInstanceError):
        config.strategy.version = 2
    with pytest.raises(TypeError):
        STRATEGY_REGISTRY["sma", 1] = None

    emitted = config.to_dict()
    emitted["strategy"]["parameters"]["slow"] = 99
    assert config.parameters.slow == 20


def test_fingerprint_canonicalizes_defaults_key_order_and_numeric_spelling():
    implicit = parse("rsi")
    explicit = parse_config('''
        {"warmup_bars": 16,
         "strategy": {"parameters": {"overbought": 7e1, "oversold": 30, "period": 14},
                      "version": 1, "name": "rsi"},
         "signal_semantics": "spot-event", "schema_version": 1}
    ''')
    assert implicit.canonical_json() == explicit.canonical_json()
    assert implicit.fingerprint == explicit.fingerprint
    assert parse_config(explicit.canonical_json()) == implicit
    assert len(implicit.fingerprint) == 64

    assert parse("rsi", params={"oversold": -0.0}).fingerprint == (
        parse("rsi", params={"oversold": 0}).fingerprint
    )
    for other in (
        parse("rsi", warmup_bars=17),
        parse("rsi", params={"overbought": 71}),
        parse("trend", "futures-target"),
    ):
        assert other.fingerprint != implicit.fingerprint


def test_builders_preserve_event_and_target_semantics():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    bars = [
        Candle(start + timedelta(hours=i), price, price, price, price, 1)
        for i, price in enumerate((4, 3, 2, 1, 1))
    ]
    spot = parse("sma", params={"fast": 2, "slow": 4})
    futures = parse("trend", "futures-target", {"fast": 2, "slow": 4})
    assert spot.build_spot_strategy().signal(bars) == 0
    target = futures.build_futures_target()
    assert target(bars[:3]) == 0
    assert target(bars[:4]) == target(bars) == -1
    assert [
        parse(name, "futures-target").build_futures_target()(bars)
        for name in ("always-long", "always-short", "cash")
    ] == [1, -1, 0]
    with pytest.raises(ConfigError, match="futures-target"):
        spot.build_futures_target()
    with pytest.raises(ConfigError, match="spot-event"):
        futures.build_spot_strategy()


@pytest.mark.parametrize(("source", "message"), [
    ("[]", "must be an object"),
    ("{}", "is missing"),
    ('{"strategy":', "invalid JSON"),
    ('{"schema_version": 1, "schema_version": 1}', "duplicate"),
    ('{"strategy": {"version": 1, "version": 1}}', "duplicate"),
    ('{"strategy": {"parameters": {"fast": 5, "fa\\u0073t": 5}}}', "duplicate"),
    ('{"strategy": {"parameters": {"extra": {"key": 1, "key": 1}}}}', "duplicate"),
    ('{"warmup_bars": NaN}', "non-finite"),
    ('{"warmup_bars": Infinity}', "non-finite"),
    ('{"warmup_bars": -Infinity}', "non-finite"),
])
def test_rejects_invalid_and_duplicate_json(source, message):
    with pytest.raises(ConfigError, match=message):
        parse_config(source)


@pytest.mark.parametrize(("payload", "message"), [
    (document(schema_version=2), "unsupported schema_version"),
    (document(schema_version=True), "must be an integer"),
    (document(warmup_bars=21.0), "must be an integer"),
    (document(warmup_bars=sys.maxsize + 1), "supported candle count"),
    (document(params={"slow": sys.maxsize}), "supported candle count"),
    (document("sma", "live"), "signal_semantics"),
    (document("trend"), "requires futures-target"),
    (document("sma", "futures-target"), "requires spot-event"),
    (document("tradebot.strategy.SMACrossover"), "name/version"),
    (document() | {"strategy": {"name": "sma", "version": 2}}, "name/version"),
    (document() | {"strategy": {"name": "sma", "version": True}}, "must be an integer"),
    (document() | {"strategy": {"name": "sma", "version": 1, "parameters": None}}, "must be an object"),
    (document() | {"strategy": {"name": "sma", "version": 1, "parameters": []}}, "must be an object"),
    (document(live=False), "unknown fields"),
    (document(mode="paper"), "unknown fields"),
    (document(dry_run=True), "unknown fields"),
    (document(auth={}), "unknown fields"),
    (document(exchange={"key": "test"}), "unknown fields"),
    (document() | {"strategy": {"name": "sma", "version": 1, "api_key": "test"}}, "unknown fields"),
    (document(params={"api_secret": "test"}), "unknown fields"),
    (document(params={"max_fast": 20}), "unknown fields"),
    (document("cash", "futures-target", {"slow": 20}), "unknown fields"),
    (document(params={"fast": True}), "must be an integer"),
    (document(params={"slow": "20"}), "must be an integer"),
    (document(params={"fast": 20}), "smaller than slow"),
    (document("trend", "futures-target", {"fast": 0}), "trend needs"),
    (document("trend", "futures-target", {"slow": 10001}), "trend needs"),
    (document("rsi", params={"oversold": True}), "finite number"),
    (document("rsi", params={"oversold": -1}), "thresholds"),
])
def test_rejects_invalid_schema_or_parameters(payload, message):
    with pytest.raises(ConfigError, match=message):
        parse_config(json.dumps(payload))


def test_rejects_json_number_overflow():
    source = json.dumps(document("rsi", params={"oversold": 12})).replace(": 12", ": 1e999")
    with pytest.raises(ConfigError, match="must be finite"):
        parse_config(source)


def cli(*args):
    return subprocess.run(
        [sys.executable, "-B", "-m", "tradebot.experiment_config", *args],
        cwd=ROOT, capture_output=True, text=True,
    )


def test_cli_lists_strategies_and_validates_example():
    listed = cli("list")
    assert listed.returncode == 0, listed.stderr
    catalog = json.loads(listed.stdout)
    assert catalog["schema_version"] == 1
    assert [(item["name"], item["version"]) for item in catalog["strategies"]] == sorted(STRATEGY_REGISTRY)
    assert {item["signal_semantics"] for item in catalog["strategies"]} == {"spot-event", "futures-target"}

    valid = cli("validate", "examples/experiment_config.json")
    assert valid.returncode == 0, valid.stderr
    result = json.loads(valid.stdout)
    config = parse_config((ROOT / "examples" / "experiment_config.json").read_text())
    assert result["config"] == config.to_dict()
    assert result["minimum_warmup_bars"] == 21
    assert result["fingerprint"] == config.fingerprint


def test_cli_reports_invalid_input_without_emitting_a_config(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(document(api_key="test-secret-value")), encoding="utf-8")
    invalid = cli("validate", str(path))
    assert invalid.returncode == 2
    assert not invalid.stdout
    assert "unknown fields" in invalid.stderr
    assert "test-secret-value" not in invalid.stderr

    path.write_bytes(b"\xff")
    invalid = cli("validate", str(path))
    assert invalid.returncode == 2
    assert "UTF-8" in invalid.stderr
