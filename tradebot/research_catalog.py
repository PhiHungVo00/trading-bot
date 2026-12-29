"""Offline view of pinned paper research reports distributed with tradebot."""
from __future__ import annotations

import csv
from hashlib import sha256
from importlib.resources import files
from io import StringIO
import json
import re


CATALOG_PATH = "/api/research"
_CATALOG_SCHEMA = "tradebot.research-catalog.v1"
_REPORT_SCHEMA = "tradebot.research-report.v1"
_REPORT_IDS = frozenset({
    "stability", "holdout-2026", "exit-policy", "entry-filter", "winrate-validation",
    "selective-confidence", "regime-ensemble", "prospective-audit",
})
_REPORT_PATHS = {f"{CATALOG_PATH}/{report_id}": report_id for report_id in _REPORT_IDS}
_REPOSITORY = "https://github.com/PhiHungVo00/trading-bot"
_ARTIFACT_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_REVISION = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_AUDIT_REPORT = "prospective-audit"
_AUDIT_SUMMARY = "historical-audit-summary"
_GATE_FIELDS = {
    "status": str,
    "win_rate_target": float,
    "paper_only": bool,
    "auto_promotion": bool,
    "exchange_orders": bool,
    "independent_review_required": bool,
    "source_url": str,
    "threshold_source_url": str,
    "legacy_gate_source_url": str,
    "historical_audit_report_id": str,
    "thresholds": dict,
}
_AVAILABILITY_FIELDS = {
    "scope": str,
    "archived_reports_available": bool,
    "archived_historical_holdout_available": bool,
    "prospective_data_available": bool,
    "prospective_evaluation_status": str,
    "prospective_data_requirement": str,
}


class ResearchArchiveError(ValueError):
    """The packaged research archive could not be read or validated."""


def _resources():
    return files("tradebot").joinpath("resources", "research")


def _strings(value, fields):
    return isinstance(value, dict) and all(
        isinstance(value.get(field), str) and value[field] for field in fields
    )


def _artifact_valid(artifact, source):
    return (
        _strings(artifact, ("id", "path", "format", "sha256", "source_url"))
        and _ARTIFACT_ID.fullmatch(artifact["id"])
        and artifact["format"] in {"csv", "json"}
        and _SHA256.fullmatch(artifact["sha256"])
        and artifact["path"].startswith("docs/research/")
        and artifact["path"].endswith("." + artifact["format"])
        and artifact["source_url"] == source + artifact["path"]
    )


def _validate_manifest(manifest):
    if not isinstance(manifest, dict) or not all(
        isinstance(manifest.get(key), cls)
        for key, cls in (("gate", dict), ("data_availability", dict), ("reports", list))
    ):
        raise ResearchArchiveError("invalid research archive manifest")

    for section, fields in (("gate", _GATE_FIELDS), ("data_availability", _AVAILABILITY_FIELDS)):
        if any(type(manifest[section].get(key)) is not cls for key, cls in fields.items()):
            raise ResearchArchiveError("invalid research gate or data availability metadata")

    reports = {}
    for report in manifest["reports"]:
        if not _strings(report, ("id", "title", "revision", "source_url", "protocol_url", "status", "summary")):
            raise ResearchArchiveError("invalid research report metadata")
        report_id = report["id"]
        if report_id not in _REPORT_IDS or report_id in reports or not _REVISION.fullmatch(report["revision"]):
            raise ResearchArchiveError("invalid research report identity")
        source = f"{_REPOSITORY}/blob/{report['revision']}/"
        if not all(report[field].startswith(source + "docs/") for field in ("source_url", "protocol_url")):
            raise ResearchArchiveError("invalid research report provenance")
        artifacts = report.get("artifacts")
        if not isinstance(artifacts, list) or not artifacts or not all(
            _artifact_valid(artifact, source) for artifact in artifacts
        ):
            raise ResearchArchiveError("invalid research artifact metadata")
        ids = {artifact["id"]: artifact["format"] for artifact in artifacts}
        if len(ids) != len(artifacts) or (report_id == _AUDIT_REPORT and ids.get(_AUDIT_SUMMARY) != "json"):
            raise ResearchArchiveError("invalid research artifact identity")
        reports[report_id] = report

    if reports.keys() != _REPORT_IDS:
        raise ResearchArchiveError("missing research report")
    return reports


def _manifest():
    try:
        manifest = json.loads(_resources().joinpath("catalog.json").read_bytes())
    except (OSError, ValueError, RecursionError) as exc:
        raise ResearchArchiveError("unreadable research archive manifest") from exc
    return manifest, _validate_manifest(manifest)


def _verified_artifact(report, artifact):
    # Both parts of the resource name come from the validated shipped manifest.
    name = f"{report['id']}--{artifact['id']}.{artifact['format']}"
    try:
        raw = _resources().joinpath(name).read_bytes()
    except OSError as exc:
        raise ResearchArchiveError("unreadable research artifact") from exc
    if sha256(raw).hexdigest() != artifact["sha256"]:
        raise ResearchArchiveError("research archive checksum mismatch")
    return raw


def _decode_artifact(raw, format_name):
    try:
        if format_name == "json":
            return json.loads(raw)
        columns, *rows = csv.reader(StringIO(raw.decode("utf-8"), newline=""), strict=True)
    except (ValueError, csv.Error, RecursionError) as exc:
        raise ResearchArchiveError("invalid research artifact content") from exc
    return {"columns": columns, "rows": rows}


def _report(report):
    return {
        "schema": _REPORT_SCHEMA,
        "report": report,
        "artifacts": [
            {**artifact, "data": _decode_artifact(_verified_artifact(report, artifact), artifact["format"])}
            for artifact in report["artifacts"]
        ],
    }


def _catalog(manifest):
    for report in manifest["reports"]:
        for artifact in report["artifacts"]:
            raw = _verified_artifact(report, artifact)
            if report["id"] == _AUDIT_REPORT and artifact["id"] == _AUDIT_SUMMARY:
                counts = _decode_artifact(raw, "json")
                if not isinstance(counts, dict) or not all(
                    type(counts.get(key)) is int and counts[key] >= 0 for key in ("passed", "blocked")
                ):
                    raise ResearchArchiveError("invalid historical audit counts")
                manifest["gate"]["historical_audit"] = {
                    "passed": counts["passed"],
                    "blocked": counts["blocked"],
                }
    return {
        "schema": _CATALOG_SCHEMA,
        "gate": manifest["gate"],
        "data_availability": manifest["data_availability"],
        "reports": manifest["reports"],
    }


def read_research_catalog(report_id: str | None = None):
    """Read the current packaged catalog or one report by its public ID."""
    if report_id is not None and report_id not in _REPORT_IDS:
        raise ValueError("unknown research report")
    manifest, reports = _manifest()
    if report_id is None:
        return _catalog(manifest)
    return _report(reports[report_id])


def research_payload(path: str):
    """Resolve an exact HTTP request target to a research response, or None."""
    if path == CATALOG_PATH:
        return read_research_catalog()
    report_id = _REPORT_PATHS.get(path)
    if report_id is not None:
        return read_research_catalog(report_id)
    return None
