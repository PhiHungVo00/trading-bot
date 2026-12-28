"""Paired local UI for the paper-only supervisor. Never accepts broker keys or remote paths."""
from __future__ import annotations

import argparse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import json
from pathlib import Path
import re
import secrets
import sqlite3
from threading import Lock, Thread
import time
from urllib.parse import urlsplit
import webbrowser

from .dashboard import _demo_result, _policy, _snapshot
from .futures_dashboard import read_futures_snapshot

SAFE_MARKET = re.compile(r"[A-Z0-9]{1,24}USDT")
FORM = {"markets", "strategy", "interval", "initial_cash", "allocation", "max_drawdown", "leverage"}
ASSETS = {"/": ("control.html", "text/html; charset=utf-8"),
          "/manifest.webmanifest": ("paper.webmanifest", "application/manifest+json"),
          "/sw.js": ("paper-worker.js", "application/javascript"),
          "/icon192.png": ("paper192.png", "image/png"), "/icon512.png": ("paper512.png", "image/png")}


class Pairing:
    """Single-use codes; browser capabilities expire and never enter a URL or disk on server."""
    def __init__(self, announce, clock=time.monotonic):
        self.announce, self.clock = announce, clock
        self.lock, self.failures, self.sessions = Lock(), deque(), {}
        self.rotate()

    def rotate(self):
        self.code = secrets.token_urlsafe(12)
        self.announce(self.code)

    def pair(self, supplied):
        with self.lock:
            now = self.clock()
            while self.failures and self.failures[0] <= now - 60:
                self.failures.popleft()
            if len(self.failures) >= 6:
                return 429, {}
            if not isinstance(supplied, str) or not secrets.compare_digest(supplied.encode(), self.code.encode()):
                self.failures.append(now)
                return 403, {}
            self.failures.clear()
            self.sessions = {k: v for k, v in self.sessions.items() if v > now}
            if len(self.sessions) >= 8:
                del self.sessions[next(iter(self.sessions))]
            token = secrets.token_urlsafe(32)
            self.sessions[token] = now + 8 * 3600
            self.rotate()
            return 200, {"session": token}

    def authorized(self, header):
        with self.lock:
            return header.startswith("Bearer ") and self.sessions.get(header[7:], -1) > self.clock()

    def forget(self, header):
        with self.lock:
            self.sessions.pop(header[7:], None)


def checked_origin(value):
    if value is None:
        return None
    p = urlsplit(value)
    if (p.scheme != "https" or not p.hostname or p.username is not None or p.password is not None
            or p.path or p.query or p.fragment or p.netloc != p.netloc.lower()
            or not re.fullmatch(r"[a-z0-9.-]+(?::[0-9]{1,5})?", p.netloc) or p.port == 0):
        raise ValueError("expected exact HTTPS origin, without path, user or query")
    return value


def home_link(html, dest):
    """A controller-mounted detail page can really return to the same paired origin."""
    # Restyled dashboard has its own contextual navigation; upgrade that one,
    # rather than rendering a duplicate top bar when both PRs are combined.
    def owns(match):
        tag=match[0].replace('href="/"', f'href="/#{dest}"')
        return tag.replace('class="back"', 'class="back paper-return"')
    if 'id="back-control"' in html:
        return re.sub(r'<a\b[^>]*\bid="back-control"[^>]*>', owns, html, count=1)
    style = """.paper-return{display:inline-flex;min-height:44px;align-items:center;padding:5px 18px;
color:#175e48;background:#f5f7f2;font:650 14px system-ui;text-decoration:none}
.paper-return:focus-visible{outline:3px solid #96570f}.paper-return [lang=en]{display:none}
html[lang=en] .paper-return [lang=vi]{display:none}html[lang=en] .paper-return [lang=en]{display:inline}"""
    link = f'<a class="paper-return" href="/#{dest}"><span lang="vi">‹ Về bot</span><span lang="en">‹ Back to bot</span></a>'
    return re.sub(r"(<body\b[^>]*>)", lambda found: found[0] + link,
                  html.replace("</style>", style + "</style>", 1), count=1, flags=re.I)


def market_doc():
    raw = files("tradebot").joinpath("resources", "futures_dashboard.html").read_text(encoding="utf-8")
    # The read-only view already owns layout, i18n and chart behavior.
    # Route only its known /api/result read; keep the per-tab token in memory storage.
    shim = """<script>
const paperFetch=window.fetch.bind(window);
window.fetch=(url,options)=>url==='/api/result'?paperFetch('./result',{...options,
headers:{Authorization:'Bearer '+(sessionStorage.getItem('paper-session')||'')}}):paperFetch(url,options);
"""
    return home_link(raw.replace("<script>", shim, 1), "bot").encode()


def create_control(root, *, supervisor, port=8770, public_origin=None, announce=print):
    external = checked_origin(public_origin)
    pairing = Pairing(announce)
    root = Path(root)
    assets = {k: (files("tradebot").joinpath("resources", name).read_bytes(), mime)
              for k, (name, mime) in ASSETS.items()}
    market_html = market_doc()
    demo_html = home_link(files("tradebot").joinpath("resources", "dashboard.html").read_text(encoding="utf-8").replace(
        "/api/result", "/sample/result"), "bot").encode()
    demo_json = _snapshot(_demo_result())
    assets["/sample/"] = (demo_html, "text/html; charset=utf-8")
    assets["/sample/result"] = (demo_json, "application/json")
    # Normalize HTML CRLF for browser CSP hashing on Windows.
    assets["/"] = (assets["/"][0].replace(b"\r\n", b"\n"), assets["/"][1])
    policies = {"/": _policy(assets["/"][0]) + "; manifest-src 'self'; worker-src 'self'",
                "market": _policy(market_html), "/sample/": _policy(demo_html),
                "/sw.js": "default-src 'none'; connect-src 'self'"}
    class Handler(BaseHTTPRequestHandler):
        timeout = 4

        def log_message(self, *_):
            pass

        def write(self, code, data=b"", mime="application/json", policy="default-src 'none'; frame-ancestors 'none'"):
            if not isinstance(data, bytes):
                data = json.dumps(data, allow_nan=False, ensure_ascii=False).encode()
            self.send_response(code)
            for key, value in (("Content-Type", mime), ("Content-Length", str(len(data))),
                               ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                               ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"),
                               ("Content-Security-Policy", policy)):
                self.send_header(key, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def origin(self):
            hosts = self.headers.get_all("Host", [])
            if len(hosts) == 1:
                host = hosts[0]
                if host in (f"localhost:{self.server.server_port}", f"127.0.0.1:{self.server.server_port}"):
                    return "http://" + host
                if external and "https://" + host == external:
                    return external
            return None

        def authorized(self):
            auth = self.headers.get_all("Authorization", [])
            return len(auth) == 1 and pairing.authorized(auth[0])

        def do_GET(self):
            if not self.origin():
                return self.write(403)
            if self.path in assets:
                data, mime = assets[self.path]
                return self.write(200, data, mime, policies.get(self.path, "default-src 'none'"))
            m = re.fullmatch(r"/market/([A-Z0-9]{1,24}USDT)/(result)?", self.path)
            if m and not m[2]:
                return self.write(200, market_html, "text/html; charset=utf-8", policies["market"])
            if not self.authorized():
                return self.write(401)
            try:
                state = supervisor.status(root)
                if self.path == "/api/status":
                    for mkt in state["markets"]:
                        symbol = mkt["symbol"]
                        mkt["has_snapshot"] = bool(SAFE_MARKET.fullmatch(symbol)) and (root / (symbol+".sqlite")).is_file()
                    return self.write(200, state)
                if m and m[1] in state["config"]["markets"]:
                    return self.write(200, read_futures_snapshot(root / (m[1]+".sqlite")))
                return self.write(404)
            except (OSError, ValueError, sqlite3.Error):
                return self.write(503, {"error": "no-paper-snapshot"})

        do_HEAD = do_GET

        def do_POST(self):
            origin = self.origin()
            if not origin or self.headers.get_all("Origin", []) != [origin]:
                return self.write(403)
            if self.headers.get_all("Content-Type", []) != ["application/json"]:
                return self.write(415)
            lengths = self.headers.get_all("Content-Length", [])
            if (len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,4}", lengths[0])
                    or int(lengths[0]) > 4096 or self.headers.get_all("Transfer-Encoding", [])):
                return self.write(413)
            try:
                body = json.loads(self.rfile.read(int(lengths[0])))
                if type(body) is not dict:
                    return self.write(400)
                if self.path == "/api/pair" and set(body) == {"code"}:
                    return self.write(*pairing.pair(body["code"]))
                if not self.authorized():
                    return self.write(401)
                if self.path == "/api/session" and set(body) == {"enabled"} and type(body["enabled"]) is bool:
                    return self.write(200, supervisor.set_enabled(root, body["enabled"]))
                if self.path == "/api/config" and set(body) == FORM and isinstance(body["markets"], list):
                    existing = supervisor.status(root)["config"]
                    return self.write(200, supervisor.configure(root, {**existing, **body}))
                if self.path == "/api/logout" and not body:
                    pairing.forget(self.headers["Authorization"])
                    return self.write(200, {})
                return self.write(400)
            except (TypeError, ValueError, RecursionError, OverflowError):
                return self.write(400, {"error":"invalid-or-locked"})
            except (OSError, sqlite3.Error):
                return self.write(503, {"error":"worker-unavailable"})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main(argv=None):
    from . import paper_supervisor as supervisor
    p = argparse.ArgumentParser(description="Paired local controller. Paper only; no real orders.")
    p.add_argument("--root", type=Path, default=Path.home() / ".paper-lab" / "practice")
    p.add_argument("--port", type=int, default=8770)
    p.add_argument("--private-https-origin", help="exact origin behind your private TLS proxy, not a public listener")
    p.add_argument("--worker", action="store_true", help="run a paper supervisor with this process")
    p.add_argument("--open", action="store_true", help="open the control center in your browser")
    a = p.parse_args(argv)
    checked_origin(a.private_https_origin)
    if not (a.root / "control.sqlite").exists():
        supervisor.initialize(a.root, {})
    def show(code):
        print(f"Pairing code (one use, keep private): {code}", flush=True)
    with create_control(a.root, supervisor=supervisor, port=a.port, public_origin=a.private_https_origin, announce=show) as server:
        if a.worker:
            Thread(target=supervisor.serve, args=(a.root,), daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Paper Lab: {url} (Ctrl+C to close)", flush=True)
        if a.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
