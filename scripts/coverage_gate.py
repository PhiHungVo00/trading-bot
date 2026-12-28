"""Exact coverage floors and PR changed-statement/changed-branch gates.

Measure executable statements and arcs from coverage.py. Never count comments
or newly added uncovered code as covered simply because a diff exists.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


_FLOORS = {"combined": 87, "branches": 80, "changed_statements": 80, "changed_branches": 75}
_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def changed_lines(patch: str) -> set[int]:
    """Return target-side line numbers for zero-context unified diff hunks."""
    lines: set[int] = set()
    for line in patch.splitlines():
        match = _HUNK.match(line)
        if match:
            start = int(match[1])
            count = int(match[2] or 1)
            lines.update(range(start, start + count))
    return lines


def _git_diff(base: str) -> dict[str, set[int]]:
    if not re.fullmatch(r"[0-9a-f]{40}", base):
        raise ValueError("base must be a Git commit SHA")
    common = ["git", "diff", "--no-ext-diff", "--no-color", "--no-renames",
              "--diff-filter=AM", base, "HEAD"]
    names = subprocess.check_output([*common, "--name-only", "-z", "--", "tradebot/"])
    diff = {}
    for raw in names.split(b"\0"):
        if raw and raw.endswith(b".py"):
            path = raw.decode("utf-8")
            patch = subprocess.check_output([*common, "--unified=0", "--", path], text=True)
            if "Binary files " in patch or "GIT binary patch" in patch:
                raise ValueError(f"cannot measure binary Python diff: {path}")
            diff[path] = changed_lines(patch)
    return diff


def score(report: dict, changed: dict[str, set[int]] | None = None):
    """Return exact counts and missing changed code; zero denominators are N/A."""
    if report.get("meta", {}).get("branch_coverage") is not True:
        raise ValueError("branch coverage was not measured")
    totals = report["totals"]
    lines, branches = totals["num_statements"], totals["num_branches"]
    if not lines or not branches:
        raise ValueError("empty global coverage report")
    scores = {
        "combined": (totals["covered_lines"] + totals["covered_branches"], lines + branches),
        "branches": (totals["covered_branches"], branches),
    }
    missed = []
    if changed is not None:
        good_lines = all_lines = good_arcs = all_arcs = 0
        for path, numbers in changed.items():
            if path not in report["files"]:
                raise ValueError(f"changed Python module missing from coverage report: {path}")
            data = report["files"][path]
            excluded = numbers.intersection(data.get("excluded_lines", []))
            if excluded:
                raise ValueError(f"new or changed excluded code is not allowed: {path}:{sorted(excluded)}")
            covered = numbers.intersection(data["executed_lines"])
            missing = numbers.intersection(data["missing_lines"])
            covered_arcs = {tuple(arc) for arc in data["executed_branches"] if arc[0] in numbers}
            missing_arcs = {tuple(arc) for arc in data["missing_branches"] if arc[0] in numbers}
            good_lines += len(covered)
            all_lines += len(covered | missing)
            good_arcs += len(covered_arcs)
            all_arcs += len(covered_arcs | missing_arcs)
            if missing:
                missed.append(f"{path}: uncovered changed statements {sorted(missing)}")
            if missing_arcs:
                missed.append(f"{path}: uncovered changed branch arcs {sorted(missing_arcs)}")
        scores["changed_statements"] = good_lines, all_lines
        scores["changed_branches"] = good_arcs, all_arcs
    return scores, missed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--base", help="PR base commit SHA; required for changed-code gates on PRs")
    args = parser.parse_args(argv)
    try:
        report = json.loads(args.report.read_text())
        metrics, missed = score(report, _git_diff(args.base) if args.base else None)
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print(f"Coverage gate unavailable: {exc}", file=sys.stderr)
        return 1
    failed = []
    for name, (covered, total) in metrics.items():
        if total == 0:
            print(f"{name}: N/A (no changed executable statements/branch arcs)")
            continue
        floor = _FLOORS[name]
        print(f"{name}: {covered}/{total} ({100 * covered / total:.2f}%) · floor {floor}%")
        if covered * 100 < floor * total:
            failed.append(name)
    if failed:
        print(*missed, sep="\n")
        print("Coverage gate failed: " + ", ".join(failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
