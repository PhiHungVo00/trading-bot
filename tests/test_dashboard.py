import hashlib
import base64
import http.client
import json
import re
import subprocess
import sys
import threading
import unittest
from contextlib import contextmanager
from importlib.resources import files
from unittest.mock import patch

from tradebot.dashboard import create_server


@contextmanager
def running(value=None):
    with create_server(value) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            thread.join(timeout=5)


def request(port, path="/", method="GET", headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def sample():
    return dict(initial_cash=1000, final_equity=999, cash=999, quantity=0,
                total_return=-.001, max_drawdown=.001, total_fees=1, closed_trades=0,
                trades=[], equity_curve=[{"timestamp": "2024-01-01T00:00:00+00:00", "equity": 999}])


class TestDashboard(unittest.TestCase):
    def test_entrypoint_serves_demo_document_and_result_over_http(self):
        with running() as port:
            status, headers, page = request(port)
            self.assertEqual(status, 200)
            self.assertIn(b"PAPER", page)
            self.assertIn(b'lang="vi"', page)
            self.assertNotIn(b"innerHTML", page)
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
            self.assertNotIn("Access-Control-Allow-Origin", headers)
            for tag in ("script", "style"):
                source = re.search(b"<" + tag.encode() + b">(.*?)</" + tag.encode() + b">", page, re.S).group(1)
                digest = base64.b64encode(hashlib.sha256(source).digest()).decode()
                self.assertIn(f"{tag}-src 'sha256-{digest}'", headers["Content-Security-Policy"])
            status, headers, body = request(port, "/api/result")
            self.assertEqual(status, 200)
            self.assertTrue(headers["Content-Type"].startswith("application/json"))
            result = json.loads(body)
            self.assertEqual(result["mode"], "paper")
            self.assertEqual(result["data_source"], "synthetic_demo")
            self.assertGreater(len(result["equity_curve"]), 1)
            self.assertAlmostEqual(result["final_equity"], result["equity_curve"][-1]["equity"])

    def test_blocking_entrypoint_reports_bound_url_and_returns_demo(self):
        code = "from tradebot.dashboard import serve_dashboard; serve_dashboard(port=0)"
        with subprocess.Popen([sys.executable, "-u", "-c", code], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as process:
            try:
                line = process.stdout.readline()
                match = re.search(r"http://127[.]0[.]0[.]1:(\d+)/", line)
                self.assertIsNotNone(match, line)
                port = int(match.group(1))
                self.assertEqual(json.loads(request(port, "/api/result")[2])["mode"], "paper")
            finally:
                process.terminate()
                process.communicate(timeout=5)

    def test_reject_result_explicitly_labeled_live(self):
        with self.assertRaisesRegex(ValueError, "simulated"):
            create_server({**sample(), "mode": "live"})

    def test_data_source_is_whitelisted_and_defaults_to_supplied(self):
        for supplied, expected in ((None, "supplied"), ("user_csv", "user_csv"),
                                   ("synthetic_demo", "synthetic_demo"),
                                   ("SECRET", "supplied")):
            with running({**sample(), "data_source": supplied}) as port:
                status, _, body = request(port, "/api/result")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)["data_source"], expected)
                self.assertNotIn(b"SECRET", body)

    def test_windows_line_endings_normalized_before_csp_hash(self):
        html = files("tradebot").joinpath("resources", "dashboard.html").read_bytes()
        windows_html = html.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        with patch("tradebot.dashboard.files") as mocked:
            mocked.return_value.joinpath.return_value.read_bytes.return_value = windows_html
            with running(sample()) as port:
                status, headers, body = request(port)
                self.assertEqual(status, 200)
                self.assertNotIn(b"\r", body)
                for tag in ("script", "style"):
                    content = body.split(("<" + tag + ">").encode(), 1)[1].split(("</" + tag + ">").encode(), 1)[0]
                    digest = base64.b64encode(hashlib.sha256(content).digest()).decode()
                    self.assertIn(f"{tag}-src 'sha256-{digest}'", headers["Content-Security-Policy"])

    def test_provider_can_refresh_and_not_leak_extra_fields(self):
        records = [sample(), sample()]
        records[-1].update(final_equity=1234, private_configuration="DO_NOT_EXPOSE")
        records[-1]["equity_curve"][0]["private_token"] = "DO_NOT_EXPOSE"
        with running(lambda: records.pop(0)) as port:
            self.assertEqual(json.loads(request(port, "/api/result")[2])["final_equity"], 999)
            status, _, raw = request(port, "/api/result")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw)["final_equity"], 1234)
            self.assertNotIn(b"DO_NOT_EXPOSE", raw)
            status, _, raw = request(port, "/api/result")
            self.assertEqual(status, 503)
            self.assertNotIn(b"IndexError", raw)

    def test_fixed_brand_art_routes(self):
        from tradebot.brand_art import load_brand_art
        with running(sample()) as port:
            for path, (expected, mime) in load_brand_art().items():
                status, headers, body = request(port, path)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"], mime)
                self.assertEqual(body, expected)
                self.assertEqual(request(port, path, "HEAD")[2], b"")
                self.assertEqual(request(port, path+"?path=secret")[0], 404)
                self.assertEqual(request(port, path, "POST")[0], 405)
            self.assertEqual(request(port, "/art/../config")[0], 404)

    def test_read_only_and_no_arbitrary_paths(self):
        with running(sample()) as port:
            for path in ("/../config", "/other", "/api/result?path=/etc/passwd", "//other"):
                with self.subTest(path=path):
                    self.assertEqual(request(port, path)[0], 404)
            for method in ("POST", "DELETE", "PUT", "PATCH"):
                self.assertEqual(request(port, "/api/result", method)[0], 405)
            status, headers, body = request(port, "/", method="HEAD")
            self.assertEqual((status, body), (200, b""))
            self.assertGreater(int(headers["Content-Length"]), 0)

    def test_provider_markup_not_present_in_document(self):
        data = sample()
        data["equity_curve"][0]["timestamp"] = "</script><svg/onload=alert(1)>"
        with running(data) as port:
            _, _, page = request(port)
            self.assertNotIn(b"onload=alert", page)
            self.assertNotIn(b"document.write", page)

    def test_rejects_non_loopback_hosts_and_untrusted_host_headers(self):
        for host in ("0.0.0.0", "::", "example.com", "192.0.2.1"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                create_server(sample(), host=host)
        for port in (True, -1, 65536):
            with self.assertRaises(ValueError):
                create_server(sample(), port=port)
        with running(sample()) as port:
            self.assertEqual(request(port, "/api/result", headers={"Host":"outside.example"})[0], 403)

    def test_invalid_snapshot_returns_503_without_provider_error(self):
        with running(lambda: {**sample(), "total_fees": float("inf")}) as port:
            status, _, body = request(port, "/api/result")
            self.assertEqual(status, 503)
            self.assertEqual(json.loads(body), {"error":"snapshot unavailable"})
