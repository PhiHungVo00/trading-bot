"""Strict, offline configuration for built-in research strategies."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType

from .futures_cli import trend_target
from .models import Candle, finite_number
from .strategy import BuyAndHold, RSIMeanReversion, SMACrossover, Strategy

SCHEMA_VERSION = 1


class ConfigError(ValueError):
    """The input is outside the offline experiment configuration schema."""


class SignalSemantics(StrEnum):
    SPOT_EVENT = "spot-event"
    FUTURES_TARGET = "futures-target"


@dataclass(frozen=True, slots=True)
class TrendParameters:
    fast: int = 8
    slow: int = 24


StrategyParameters = BuyAndHold | SMACrossover | RSIMeanReversion | TrendParameters | None
FuturesTarget = Callable[[Sequence[Candle]], int]


def _parameter_dict(parameters: StrategyParameters) -> dict[str, int | float]:
    return {} if parameters is None else asdict(parameters)


def _minimum_warmup(parameters: StrategyParameters) -> int:
    if isinstance(parameters, SMACrossover):
        return parameters.slow + 1
    if isinstance(parameters, RSIMeanReversion):
        return parameters.period + 2
    if isinstance(parameters, TrendParameters):
        return parameters.slow
    return 1


@dataclass(frozen=True, slots=True)
class StrategyDefinition:
    name: str
    version: int
    signal_semantics: SignalSemantics
    defaults: StrategyParameters
    fixed_target: int | None = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "signal_semantics": self.signal_semantics.value,
            "parameters": _parameter_dict(self.defaults),
            "minimum_warmup_bars": _minimum_warmup(self.defaults),
        }


STRATEGY_REGISTRY = MappingProxyType({
    (definition.name, definition.version): definition
    for definition in (
        StrategyDefinition("buy-and-hold", 1, SignalSemantics.SPOT_EVENT, BuyAndHold()),
        StrategyDefinition("sma", 1, SignalSemantics.SPOT_EVENT, SMACrossover()),
        StrategyDefinition("rsi", 1, SignalSemantics.SPOT_EVENT, RSIMeanReversion()),
        StrategyDefinition("trend", 1, SignalSemantics.FUTURES_TARGET, TrendParameters()),
        StrategyDefinition("always-long", 1, SignalSemantics.FUTURES_TARGET, None, 1),
        StrategyDefinition("always-short", 1, SignalSemantics.FUTURES_TARGET, None, -1),
        StrategyDefinition("cash", 1, SignalSemantics.FUTURES_TARGET, None, 0),
    )
})


@dataclass(frozen=True, slots=True)
class ExperimentConfig:
    schema_version: int
    strategy: StrategyDefinition
    parameters: StrategyParameters
    warmup_bars: int

    @property
    def signal_semantics(self) -> SignalSemantics:
        return self.strategy.signal_semantics

    @property
    def minimum_warmup_bars(self) -> int:
        return _minimum_warmup(self.parameters)

    def to_dict(self) -> dict:
        """Return a fresh schema document with defaults resolved."""
        return {
            "schema_version": self.schema_version,
            "signal_semantics": self.signal_semantics.value,
            "strategy": {
                "name": self.strategy.name,
                "version": self.strategy.version,
                "parameters": _parameter_dict(self.parameters),
            },
            "warmup_bars": self.warmup_bars,
        }

    def canonical_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False)

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()

    def build_spot_strategy(self) -> Strategy:
        if not isinstance(self.parameters, Strategy):
            raise ConfigError("spot strategy requires spot-event semantics")
        return self.parameters

    def build_futures_target(self) -> FuturesTarget:
        if self.signal_semantics != SignalSemantics.FUTURES_TARGET:
            raise ConfigError("futures strategy requires futures-target semantics")
        if isinstance(self.parameters, TrendParameters):
            return trend_target(self.parameters.fast, self.parameters.slow)
        direction = self.strategy.fixed_target
        if direction is None:
            raise ConfigError("futures strategy has no target")
        return lambda _history: direction


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ConfigError("duplicate JSON object field")
        result[key] = value
    return result


def _reject_constant(_value: str) -> None:
    raise ConfigError("non-finite JSON number")


def _checked_object(
    value: object,
    path: str,
    required: set[str],
    optional: set[str] | None = None,
) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{path} must be an object")
    if value.keys() - required - (optional or set()):
        raise ConfigError(f"{path} contains unknown fields")
    missing = required - value.keys()
    if missing:
        raise ConfigError(f"{path} is missing {', '.join(sorted(missing))}")
    return value


def _integer(path: str, value: object) -> int:
    if type(value) is not int:
        raise ConfigError(f"{path} must be an integer")
    return value


def _parse_parameters(value: object, strategy: StrategyDefinition) -> StrategyParameters:
    defaults = _parameter_dict(strategy.defaults)
    params = _checked_object(value, "strategy.parameters", set(), set(defaults))
    if strategy.defaults is None or not params:
        return strategy.defaults
    normalized: dict[str, int | float] = {}
    try:
        for key, supplied in params.items():
            path = f"strategy.parameters.{key}"
            if type(defaults[key]) is int:
                normalized[key] = _integer(path, supplied)
            else:
                normalized[key] = finite_number(path, supplied) or 0.0
        parameters = replace(strategy.defaults, **normalized)
        if isinstance(parameters, TrendParameters):
            trend_target(parameters.fast, parameters.slow)
    except ConfigError:
        raise
    except ValueError as exc:
        raise ConfigError(f"invalid parameters for {strategy.name}: {exc}") from exc
    return parameters


def parse_config(source: str) -> ExperimentConfig:
    """Parse one versioned JSON document, including strict duplicate detection."""
    try:
        document = json.loads(
            source, object_pairs_hook=_unique_object, parse_constant=_reject_constant,
        )
    except ConfigError:
        raise
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON at line {exc.lineno}, column {exc.colno}") from exc
    except (ValueError, RecursionError) as exc:
        raise ConfigError("JSON number or nesting exceeds parser limits") from exc

    root = _checked_object(
        document, "config", {"schema_version", "signal_semantics", "strategy"}, {"warmup_bars"},
    )
    schema_version = _integer("schema_version", root["schema_version"])
    if schema_version != SCHEMA_VERSION:
        raise ConfigError(f"unsupported schema_version (expected {SCHEMA_VERSION})")
    try:
        semantics = SignalSemantics(root["signal_semantics"])
    except ValueError:
        raise ConfigError("signal_semantics must be spot-event or futures-target") from None
    entry = _checked_object(root["strategy"], "strategy", {"name", "version"}, {"parameters"})
    name = entry["name"]
    if not isinstance(name, str):
        raise ConfigError("strategy.name must be a string")
    version = _integer("strategy.version", entry["version"])
    strategy = STRATEGY_REGISTRY.get((name, version))
    if strategy is None:
        raise ConfigError("strategy name/version is not registered")
    if strategy.signal_semantics != semantics:
        raise ConfigError(f"{strategy.name} requires {strategy.signal_semantics.value} semantics")
    parameters = _parse_parameters(entry.get("parameters", {}), strategy)
    minimum = _minimum_warmup(parameters)
    warmup = _integer("warmup_bars", root.get("warmup_bars", minimum))
    if minimum > sys.maxsize or warmup > sys.maxsize:
        raise ConfigError("warmup_bars exceeds the supported candle count")
    if warmup < minimum:
        raise ConfigError(f"warmup_bars must be at least {minimum}")
    return ExperimentConfig(schema_version, strategy, parameters, warmup)


def load_config(path: str | Path) -> ExperimentConfig:
    return parse_config(Path(path).read_text(encoding="utf-8"))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list the allowed strategies and defaults")
    validate = commands.add_parser("validate", help="validate an offline JSON configuration")
    validate.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    if args.command == "list":
        output = {
            "schema_version": SCHEMA_VERSION,
            "strategies": [STRATEGY_REGISTRY[key].to_dict() for key in sorted(STRATEGY_REGISTRY)],
        }
    else:
        try:
            config = load_config(args.path)
        except UnicodeDecodeError:
            parser.error("configuration must be UTF-8")
        except (ConfigError, OSError) as exc:
            parser.error(str(exc))
        output = {
            "config": config.to_dict(),
            "fingerprint": config.fingerprint,
            "minimum_warmup_bars": config.minimum_warmup_bars,
        }
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
