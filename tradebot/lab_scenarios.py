"""Bounded, synthetic-only scenarios for paired Control."""

from decimal import Decimal
from hashlib import sha256
from importlib import import_module
from importlib.resources import files
import json
from time import monotonic

from ._lab_scenario_fixtures import FIXTURE_MAX_BYTES, FIXTURES
from .experiment_config import _reject_constant, _unique_object

CATALOG_PATH = "/api/lab/scenarios"
RUN_PATH = CATALOG_PATH + "/run"
RUN_SCHEMA = "paper.lab.scenario-run.v1"
MAX_BODY = 512
MAX_RESPONSE = 32 * 1024
DEADLINE_SECONDS = 2
UNAVAILABLE = "scenario-unavailable"

_ENGINES = {
    "maker_queue_v1": (".maker_replay", "replay"),
    "spot_triangle_v1": (".spot_triangle_paper", "evaluate"),
}


class ScenarioUnavailable(Exception):
    """A pinned fixture or its engine is missing, invalid, or out of budget."""


def _check_deadline(deadline):
    if monotonic() >= deadline:
        raise ScenarioUnavailable(UNAVAILABLE)


def _within_bounds(scenario_id, document):
    if not isinstance(document, dict):
        return False
    if scenario_id == "maker_queue_v1":
        frames = document.get("frames")
        return (
            document.get("schema") == "tradebot.synthetic-maker.v1"
            and document.get("market") == "SYNTHETIC"
            and isinstance(frames, list) and 2 <= len(frames) <= 64
            and all(
                isinstance(frame, dict)
                and all(isinstance(frame.get(side), list) and 1 <= len(frame[side]) <= 16
                        for side in ("bids", "asks"))
                for frame in frames
            )
        )
    books = document.get("books")
    return (
        document.get("kind") == "synthetic-spot-triangle-v1"
        and isinstance(books, list) and len(books) == 3
    )


def _open_scenario(scenario_id):
    filename, expected_digest = FIXTURES[scenario_id]
    module, name = _ENGINES[scenario_id]
    with files("tradebot").joinpath("resources", "scenarios", filename).open("rb") as stream:
        raw = stream.read(FIXTURE_MAX_BYTES + 1)
    if len(raw) > FIXTURE_MAX_BYTES or sha256(raw).hexdigest() != expected_digest:
        raise ScenarioUnavailable(UNAVAILABLE)
    document = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=_reject_constant)
    if not _within_bounds(scenario_id, document):
        raise ScenarioUnavailable(UNAVAILABLE)
    engine = getattr(import_module(module, package=__package__), name, None)
    if not callable(engine):
        raise ScenarioUnavailable(UNAVAILABLE)
    return engine, document, expected_digest


# These are expected resource, input, or incompatible engine failures. Return
# the same public code without exposing exceptions or the installed paths.
_LOAD_ERRORS = (OSError, ImportError, ValueError, TypeError, RecursionError, ScenarioUnavailable)
_RUN_ERRORS = (*_LOAD_ERRORS, ArithmeticError, AttributeError, KeyError, RuntimeError)


def catalog_payload():
    scenarios = []
    for scenario_id in FIXTURES:
        try:
            _open_scenario(scenario_id)
        except _LOAD_ERRORS:
            reason = UNAVAILABLE
        else:
            reason = None
        scenarios.append({"id": scenario_id, "available": reason is None, "reason": reason})
    return {"schema": "paper.lab.scenarios.v1", "scenarios": scenarios}


def requested_scenario(body):
    if type(body) is not dict or body.keys() != {"schema", "id"} or body["schema"] != RUN_SCHEMA:
        return None
    scenario_id = body["id"]
    return scenario_id if isinstance(scenario_id, str) and scenario_id in FIXTURES else None


def _decimal_string(value):
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ScenarioUnavailable(UNAVAILABLE)
    return format(value, "f")


def _maker_result(report):
    if report["schema"] != "tradebot.synthetic-maker-report.v1":
        raise ScenarioUnavailable(UNAVAILABLE)
    result = {}
    for name in ("base", "cost_stress", "queue_stress"):
        case = report["scenarios"][name]
        result[name] = {
            "status": case["status"],
            "filled_quantity": _decimal_string(case["filled_quantity"]),
            "unfilled_quantity": _decimal_string(case["unfilled_quantity"]),
            "marked_net_pnl": _decimal_string(case["marked_net_pnl"]),
            "quote_unit": "synthetic_quote",
        }
    return result


def _triangle_result(report):
    if report["mode"] != "offline_synthetic_only":
        raise ScenarioUnavailable(UNAVAILABLE)
    result = {key: report[key] for key in ("route", "start_asset", "start_amount", "verdict")}
    preflight = {"future_or_impossible_timestamp", "unsynchronized", "locked_or_crossed_book"}
    for name in ("nominal", "adverse"):
        case = report[name]
        blocked_leg = None
        if case["state"] == "blocked" and case["reason"] not in preflight:
            blocked_leg = len(case["steps"]) + 1
        result[name] = {**case, "blocked_leg": blocked_leg}
    return result


def run(scenario_id):
    deadline = monotonic() + DEADLINE_SECONDS
    try:
        engine, document, digest = _open_scenario(scenario_id)
        # The digest pins the input byte-for-byte. Size, frame, and depth caps
        # also bound engine work independently of socket behavior.
        _check_deadline(deadline)
        report = engine(document)
        _check_deadline(deadline)
        result = _maker_result(report) if scenario_id == "maker_queue_v1" else _triangle_result(report)
        payload = {
            "schema": "paper.lab.scenario-result.v1",
            "id": scenario_id,
            "evidence": "synthetic",
            "fixtureSha256": digest,
            "winRate": None,
            "actualFills": 0,
            "result": result,
        }
        raw = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        if len(raw) > MAX_RESPONSE:
            raise ScenarioUnavailable(UNAVAILABLE)
        _check_deadline(deadline)
        return raw
    except _RUN_ERRORS as exc:
        raise ScenarioUnavailable(UNAVAILABLE) from exc
