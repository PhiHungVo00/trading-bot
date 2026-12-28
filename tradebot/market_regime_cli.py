"""Command-line entry point for offline paper research eligibility."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .market_regime import Thresholds, evaluate, utc_timestamp


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON object key")
    return obj


def _read_json(path: Path) -> object:
    with path.open(encoding="utf-8") as stream:
        return json.load(stream, object_pairs_hook=_unique_object)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="local market snapshot JSON")
    parser.add_argument("--as-of", required=True, help="explicit UTC decision cutoff")
    parser.add_argument("--thresholds", type=Path, help="optional versioned threshold JSON")
    args = parser.parse_args(argv)
    try:
        thresholds = Thresholds()
        if args.thresholds is not None:
            config = _read_json(args.thresholds)
            if not isinstance(config, dict) or not {"schema_version", "profile"} <= config.keys():
                raise ValueError("threshold file must supply schema_version and profile")
            thresholds = Thresholds(**config)
        decision = evaluate(_read_json(args.input), as_of=utc_timestamp(args.as_of),
                            thresholds=thresholds)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(decision, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
