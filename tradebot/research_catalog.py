"""Offline view of pinned paper research reports distributed with tradebot."""
from __future__ import annotations

import csv
from hashlib import sha256
from importlib.resources import files
from io import StringIO
import json


CATALOG_PATH = "/api/research"
_CATALOG_SCHEMA = "tradebot.research-catalog.v1"
_REPORT_SCHEMA = "tradebot.research-report.v1"


def _resources():
    return files("tradebot").joinpath("resources", "research")


def _manifest():
    return json.loads(_resources().joinpath("catalog.json").read_bytes())


def _verified_artifact(report, artifact):
    # Both parts of the resource name come from the shipped manifest.
    name = f"{report['id']}--{artifact['id']}.{artifact['format']}"
    data = _resources().joinpath(name).read_bytes()
    if sha256(data).hexdigest() != artifact["sha256"]:
        raise ValueError("research archive checksum mismatch")
    return data


def _artifact_data(report, artifact):
    raw = _verified_artifact(report, artifact)
    if artifact["format"] == "json":
        return json.loads(raw)
    columns, *rows = csv.reader(StringIO(raw.decode("utf-8"), newline=""), strict=True)
    return {"columns": columns, "rows": rows}


def _report(report):
    return {
        "schema": _REPORT_SCHEMA,
        "report": report,
        "artifacts": [
            {**artifact, "data": _artifact_data(report, artifact)}
            for artifact in report["artifacts"]
        ],
    }


def _catalog(manifest):
    for report in manifest["reports"]:
        for artifact in report["artifacts"]:
            _verified_artifact(report, artifact)
    audit = next(report for report in manifest["reports"] if report["id"] == "prospective-audit")
    summary = next(artifact for artifact in audit["artifacts"] if artifact["id"] == "historical-audit-summary")
    counts = _artifact_data(audit, summary)
    manifest["gate"]["historical_audit"] = {
        "passed": counts["passed"],
        "blocked": counts["blocked"],
    }
    return {"schema": _CATALOG_SCHEMA, **manifest}


def report_ids():
    """IDs suitable for a CLI choice list."""
    return tuple(report["id"] for report in _manifest()["reports"])


def read_research_catalog(report_id=None):
    """Read the current packaged catalog or one report by its public ID."""
    manifest = _manifest()
    if report_id is None:
        return _catalog(manifest)
    for report in manifest["reports"]:
        if report_id == report["id"]:
            return _report(report)
    raise ValueError("unknown research report")


def research_payload(path):
    """Resolve an exact HTTP request target to a research response, or None."""
    if path == CATALOG_PATH:
        return read_research_catalog()
    if path.startswith(CATALOG_PATH + "/"):
        for report in _manifest()["reports"]:
            if path == f"{CATALOG_PATH}/{report['id']}":
                return _report(report)
    return None
