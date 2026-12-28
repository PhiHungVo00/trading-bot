"""Read-only browser view of a simulated backtest, served strictly on loopback."""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import socket
from collections.abc import Callable, Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from .brand_art import load_brand_art
from typing import Any


def _loopback(host: str) -> str:
    if host == "localhost":
        return "127.0.0.1"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        raise ValueError("dashboard host must be a loopback address") from None
    if not ip.is_loopback:
        raise ValueError("dashboard host must be a loopback address")
    return str(ip)


def _demo_result():
    from .backtest import run_backtest
    from .data import load_demo
    from .strategy import make_strategy
    return {**run_backtest(load_demo(), make_strategy("sma")).to_dict(), "data_source": "synthetic_demo"}


def _snapshot(value: Any) -> bytes:
    if hasattr(value, "to_dict"):
        value = value.to_dict()
    if not isinstance(value, Mapping):
        raise TypeError("expected a simulated backtest result")
    if value.get("mode", "backtest") not in ("backtest", "paper"):
        raise ValueError("dashboard accepts simulated results only")
    # Whitelist the backtest structure rather than exposing arbitrary provider data.
    fields = ("initial_cash", "final_equity", "cash", "quantity", "total_return",
              "max_drawdown", "total_fees", "closed_trades")
    result = {k: value[k] for k in fields}
    for key, cols in (
        ("equity_curve", ("timestamp", "equity")),
        ("trades", ("signal_timestamp", "timestamp", "side", "price", "quantity", "fee", "cash_after")),
    ):
        result[key] = [{k: row[k] for k in cols} for row in value[key]]
    result["mode"] = "paper"
    source = value.get("data_source")
    result["data_source"] = source if source in ("synthetic_demo", "user_csv") else "supplied"
    return json.dumps(result, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode()


def _policy(document: bytes) -> str:
    # Permit only this file's exact inline script and stylesheet, never arbitrary inline code.
    def digest(tag: bytes) -> str:
        body = document.split(b"<" + tag + b">", 1)[1].split(b"</" + tag + b">", 1)[0]
        return "'sha256-" + base64.b64encode(hashlib.sha256(body).digest()).decode("ascii") + "'"
    return ("default-src 'none'; script-src " + digest(b"script") + "; style-src "
            + digest(b"style") + "; connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'none'")


def create_server(result: Any | Callable[[], Any] = None, host: str = "127.0.0.1",
                  port: int = 0) -> ThreadingHTTPServer:
    """Construct (but do not run) a loopback server. A callable is read on each refresh."""
    host = _loopback(host)
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("port must be an integer between 0 and 65535")
    document = files("tradebot").joinpath("resources", "dashboard.html").read_bytes()
    # HTML parsing normalizes CRLF/CR before evaluating inline CSP hashes.
    document = document.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    policy = _policy(document)
    art = load_brand_art()
    if result is None:
        result = _demo_result()
    static = None if callable(result) else _snapshot(result)

    class DashboardHandler(BaseHTTPRequestHandler):
        server_version = "TradeLab"
        sys_version = ""

        def log_message(self, *_args) -> None:
            pass  # Do not log URLs, headers, or provider contents.

        def _write(self, status: int, mime: str, data: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Security-Policy", policy)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def do_GET(self):
            port_num = self.server.server_address[1]
            bound = f"[{host}]" if ":" in host else host
            allowed = {f"{bound}:{port_num}", f"localhost:{port_num}"}
            if port_num == 80:
                allowed.update((bound, "localhost"))
            if len(self.headers.get_all("Host", [])) != 1 or self.headers.get("Host", "").lower() not in allowed:
                return self._write(403, "text/plain; charset=utf-8", b"Local access only.")
            if self.path == "/":
                return self._write(200, "text/html; charset=utf-8", document)
            if self.path in art:
                data, mime = art[self.path]
                return self._write(200, mime, data)
            if self.path != "/api/result":
                return self._write(404, "text/plain; charset=utf-8", b"Not found.")
            try:
                payload = static if static is not None else _snapshot(result())
            except Exception:
                return self._write(503, "application/json", b'{"error":"snapshot unavailable"}')
            return self._write(200, "application/json; charset=utf-8", payload)

        do_HEAD = do_GET

        def do_POST(self):
            return self._write(405, "text/plain; charset=utf-8", b"Read-only view.")

        do_PUT = do_PATCH = do_DELETE = do_POST

    class DashboardServer(ThreadingHTTPServer):
        address_family = socket.AF_INET6 if ":" in host else socket.AF_INET
        daemon_threads = True

    return DashboardServer((host, port), DashboardHandler)


def serve_dashboard(result: Any | Callable[[], Any] = None, host: str = "127.0.0.1",
                    port: int = 8765) -> None:
    """Serve a read-only paper snapshot until interrupted; no broker or external data."""
    with create_server(result, host, port) as server:
        address, actual_port = server.server_address[:2]
        literal = f"[{address}]" if ":" in address else address
        print(f"Paper dashboard: http://{literal}:{actual_port}/ (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
