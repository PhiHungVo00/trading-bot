"""Regression tests for error-path disclosure in the read-only demo connector."""

import io
import traceback
import unittest
from http.client import BadStatusLine, HTTPException, IncompleteRead
from unittest.mock import Mock, patch

from tradebot import demo_exchange as demo


NOW = 1770000000123
MARKER = "sensitive-fake-response-marker"


class DemoSafety(unittest.TestCase):
    def test_malformed_signed_response_is_sanitized(self):
        for transport_error in (
            BadStatusLine(MARKER),
            HTTPException(MARKER),
            IncompleteRead(MARKER.encode(), 100),
        ):
            with self.subTest(error=type(transport_error).__name__):
                opener = Mock()
                opener.open.side_effect = transport_error
                with (patch.object(demo, "_server_time", return_value=NOW),
                      patch.object(demo.time, "time", return_value=NOW / 1000),
                      patch.object(demo, "build_opener", return_value=opener)):
                    with self.assertRaises(demo.DemoError) as raised:
                        demo.check_demo_balance("unit-fixture-key", "unit-fixture-hmac")
                    message = "".join(traceback.format_exception(raised.exception))
                    self.assertIn("No fallback to live", message)
                    for sensitive in (MARKER, "unit-fixture-key", "unit-fixture-hmac", "signature="):
                        self.assertNotIn(sensitive, message)
                    self.assertEqual(opener.open.call_count, 1)

    def test_interactive_signed_read_error_has_no_upstream_detail_or_traceback(self):
        stdin, stderr, stdout = io.StringIO(), io.StringIO(), io.StringIO()
        stdin.isatty = stderr.isatty = lambda: True
        opener = Mock()
        opener.open.side_effect = BadStatusLine(MARKER)
        with (patch.object(demo.sys, "stdin", stdin),
              patch.object(demo.sys, "stderr", stderr),
              patch.object(demo.sys, "stdout", stdout),
              patch.object(demo.getpass, "getpass", side_effect=["unit-fixture-key", "unit-fixture-hmac"]),
              patch.object(demo, "_server_time", return_value=NOW),
              patch.object(demo.time, "time", return_value=NOW / 1000),
              patch.object(demo, "build_opener", return_value=opener)):
            result = demo.main(["--account"])
        self.assertEqual(result, 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("No fallback to live", stderr.getvalue())
        for sensitive in (MARKER, "unit-fixture-key", "unit-fixture-hmac", "signature=", "Traceback"):
            self.assertNotIn(sensitive, stderr.getvalue())
        self.assertEqual(opener.open.call_count, 1)
