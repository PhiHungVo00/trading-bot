"""Tests for the CI gate itself; synthetic coverage reports are not bot results."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.coverage_gate import changed_lines, main, score


class CoverageGateTests(unittest.TestCase):
    def test_zero_context_diff_including_deletion(self):
        patch = "\n".join((
            "@@ -2,2 +1,0 @@",
            "@@ -10,0 +9,2 @@",
            "+alpha",
            "+beta",
            "@@ -20 +20 @@",
            "-old",
            "+new",
        ))
        self.assertEqual(changed_lines(patch), {9, 10, 20})

    def report(self):
        return {
            "meta": {"branch_coverage": True},
            "totals": {"num_statements": 10, "covered_lines": 9,
                       "num_branches": 5, "covered_branches": 4},
            "files": {"tradebot/example.py": {
                "executed_lines": [2, 3, 4, 5],
                "missing_lines": [6],
                "executed_branches": [[3, 4], [7, 8]],
                "missing_branches": [[3, -1]],
            }},
        }

    def test_changed_branch_source_and_changed_statements(self):
        data = self.report()
        metrics, missed = score(data, {"tradebot/example.py": {1, 3, 6, 8}})
        self.assertEqual(metrics["combined"], (13, 15))
        self.assertEqual(metrics["branches"], (4, 5))
        self.assertEqual(metrics["changed_statements"], (1, 2))
        self.assertEqual(metrics["changed_branches"], (1, 2))
        self.assertEqual(len(missed), 2)

    def test_no_code_changes_is_not_100_percent(self):
        metrics, _ = score(self.report(), {})
        self.assertEqual(metrics["changed_statements"], (0, 0))
        self.assertEqual(metrics["changed_branches"], (0, 0))

    def test_missing_module_and_nonbranch_report_fail(self):
        with self.assertRaises(ValueError):
            score(self.report(), {"tradebot/not_measured.py": {1}})
        report = self.report()
        report["meta"]["branch_coverage"] = False
        with self.assertRaises(ValueError):
            score(report)

    def test_changed_excluded_code_fails(self):
        data = self.report()
        data["files"]["tradebot/example.py"]["excluded_lines"] = [99]
        with self.assertRaises(ValueError):
            score(data, {"tradebot/example.py": {99}})

    def test_process_exit_detects_changed_branch_regression(self):
        data = self.report()
        data["totals"]["covered_lines"] = 10
        data["totals"]["covered_branches"] = 5
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "coverage.json")
            path.write_text(json.dumps(data))
            with (patch("scripts.coverage_gate._git_diff", return_value={"tradebot/example.py": {3}}),
                  contextlib.redirect_stdout(io.StringIO()),
                  contextlib.redirect_stderr(io.StringIO()) as stderr):
                self.assertEqual(main([str(path), "--base", "a" * 40]), 1)
                self.assertIn("changed_branches", stderr.getvalue())
