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
from threading import BoundedSemaphore, Lock, Thread
import time
from urllib.parse import urlsplit
import webbrowser

from .dashboard import _demo_result, _policy, _snapshot
from . import lab_scenarios
from .brand_art import BRAND_ART, load_brand_art
from .futures_dashboard import read_futures_snapshot
from .experiment_config import _reject_constant, _unique_object
from .paired_app import mount_doc, news_settings, normalize, root_nav
from .strategy_lab import MAX_BODY as LAB_MAX_BODY, build_catalog, catalog_payload, run_lab
from .market_news_ui import read_news
from .news_polling import NewsPolling, unprovisioned_status
from .research_catalog import CATALOG_PATH, ResearchArchiveError, research_payload

SAFE_MARKET = re.compile(r"[A-Z0-9]{1,24}USDT")
FORM = {"markets", "strategy", "interval", "initial_cash", "allocation", "max_drawdown", "leverage"}
# Static route map only: the browser cannot request an arbitrary upstream URL
# or choose a packaged/local path. These are the catalog's eight public IDs.
RESEARCH_REPORT_IDS = ("stability", "holdout-2026", "exit-policy", "entry-filter",
                       "winrate-validation", "selective-confidence", "regime-ensemble", "prospective-audit")
RESEARCH_MOUNT_ROUTES = {"/lab/research": CATALOG_PATH, **{
    f"/lab/research/{name}": f"{CATALOG_PATH}/{name}" for name in RESEARCH_REPORT_IDS}}
ASSETS = {"/": ("control.html", "text/html; charset=utf-8"),
          "/manifest.webmanifest": ("paper.webmanifest", "application/manifest+json"),
          "/sw.js": ("paper-worker.js", "application/javascript"),
          "/icon192.png": ("paper192.png", "image/png"), "/icon512.png": ("paper512.png", "image/png"),
          **BRAND_ART}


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
color:var(--accent,#7654a6);background:var(--paper,#fffefc);font:650 14px system-ui;text-decoration:none}
.paper-return:focus-visible{outline:3px solid #7654a6}.paper-return [lang=en]{display:none}
html[lang=en] .paper-return [lang=vi]{display:none}html[lang=en] .paper-return [lang=en]{display:inline}"""
    link = f'<a class="paper-return" href="/#{dest}"><span lang="vi">‹ Về bot</span><span lang="en">‹ Back to bot</span></a>'
    return re.sub(r"(<body\b[^>]*>)", lambda found: found[0] + link,
                  html.replace("</style>", style + "</style>", 1), count=1, flags=re.I)


def market_doc():
    raw = files("tradebot").joinpath("resources", "futures_dashboard.html").read_text(encoding="utf-8")
    return mount_doc(home_link(raw, "bot"), "watch", {"/api/result": "./result"}, market=True)


def create_control(root, *, supervisor, port=8770, public_origin=None, announce=print,
                   lab_catalog=None, news_file=None, news_events=None, news_stale_after=600, news_poller=None):
    external = checked_origin(public_origin)
    # Paths/catalog are selected by the local process owner, never clients.
    lab_catalog = build_catalog() if lab_catalog is None else lab_catalog
    read_news(None, stale_after=news_stale_after)
    if news_poller is not None:
        if news_file is not None:
            raise ValueError("autocollected news uses its own dedicated snapshot")
        news_file = news_poller.feed_path
    lab_slot = BoundedSemaphore(1)
    pairing = Pairing(announce)
    root = Path(root)
    assets = {k: (files("tradebot").joinpath("resources", name).read_bytes(), mime)
              for k, (name, mime) in ASSETS.items() if k not in BRAND_ART}
    assets.update(load_brand_art())
    market_html = market_doc()
    lab = mount_doc(files("tradebot").joinpath("resources", "strategy_lab.html").read_text(encoding="utf-8"),
                    "lab", {"/lab/catalog": "/api/lab/catalog", "/lab/backtest": "/api/lab/backtest",
                            "/lab/scenarios": lab_scenarios.CATALOG_PATH,
                            "/lab/scenarios/run": lab_scenarios.RUN_PATH,
                            **RESEARCH_MOUNT_ROUTES})
    news = mount_doc(files("tradebot").joinpath("resources", "market_news.html").read_text(encoding="utf-8"),
                     "news", {"/news/feed": "/api/news"})
    for route, html in (("/lab/", lab), ("/lab", lab), ("/news/", news), ("/news", news)):
        assets[route] = (html, "text/html; charset=utf-8")
    demo_html = home_link(files("tradebot").joinpath("resources", "dashboard.html").read_text(encoding="utf-8").replace(
        "/api/result", "/sample/result"), "bot").encode()
    demo_json = _snapshot(_demo_result())
    assets["/sample/"] = (demo_html, "text/html; charset=utf-8")
    assets["/sample/result"] = (demo_json, "application/json")
    # Normalize HTML CRLF for browser CSP hashing on Windows.
    assets["/"] = (normalize(news_settings(root_nav(assets["/"][0].decode("utf-8")))), assets["/"][1])
    policies = {"/": _policy(assets["/"][0]) + "; manifest-src 'self'; worker-src 'self'",
                "market": _policy(market_html), "/sample/": _policy(demo_html),
                "/sw.js": "default-src 'none'; connect-src 'self'"}
    policies.update({route: _policy(assets[route][0]) for route in ("/lab/", "/lab", "/news/", "/news")})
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

        def empty_read_request(self):
            """This API has no GET/HEAD bodies; drain only bounded invalid ones."""
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get_all("Transfer-Encoding", []) or len(lengths) > 1:
                return False
            if not lengths or lengths == ["0"]:
                return True
            if re.fullmatch(r"[0-9]{1,4}", lengths[0]) and int(lengths[0]) <= 4096:
                # Closing a socket with unread received bytes can reset it and
                # truncate the response. Consume bounded bodies before denial.
                try:
                    self.rfile.read(int(lengths[0]))
                except OSError:
                    pass
            return False

        def do_GET(self):
            if not self.origin():
                return self.write(403)
            if not self.empty_read_request():
                return self.write(400)
            if self.path in assets:
                data, mime = assets[self.path]
                return self.write(200, data, mime, policies.get(self.path, "default-src 'none'"))
            if self.path in BRAND_ART:
                return self.write(404)
            m = re.fullmatch(r"/market/([A-Z0-9]{1,24}USDT)/(result)?", self.path)
            if m and not m[2]:
                return self.write(200, market_html, "text/html; charset=utf-8", policies["market"])
            origin = self.origin()
            if self.headers.get_all("Origin", []) not in ([], [origin]) or self.headers.get("Sec-Fetch-Site") == "cross-site":
                return self.write(403)
            if not self.authorized():
                return self.write(401)
            if self.path == lab_scenarios.CATALOG_PATH:
                return self.write(200, lab_scenarios.catalog_payload())
            if self.path.startswith((lab_scenarios.CATALOG_PATH + "/", lab_scenarios.CATALOG_PATH + "?")):
                return self.write(400, {"error": "invalid-scenario-request"})
            try:
                if self.path == "/api/lab/catalog":
                    return self.write(200, catalog_payload(lab_catalog))
                if self.path.startswith(CATALOG_PATH):
                    # Same paired auth/Origin guard as all private data.
                    # Do not consult the user ledger or resolve request paths.
                    try:
                        research = research_payload(self.path)
                        if research is None:
                            return self.write(404)
                        raw = json.dumps(research, ensure_ascii=False, allow_nan=False,
                                         separators=(",", ":")).encode()
                    except (ResearchArchiveError, ValueError, TypeError, RecursionError):
                        return self.write(503, {"error": "research archive unavailable"})
                    return self.write(200, raw)
                if self.path == "/api/news/status":
                    return self.write(200, news_poller.status() if news_poller is not None else unprovisioned_status())
                if self.path == "/api/news":
                    data = (news_poller.read_snapshot(events_path=news_events, stale_after=news_stale_after)
                            if news_poller is not None else
                            read_news(news_file, events_path=news_events, stale_after=news_stale_after))
                    return self.write(200, data)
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

        def run_scenario(self):
            if not self.authorized():
                return self.write(401)
            if self.path != lab_scenarios.RUN_PATH:
                return self.write(400, {"error": "invalid-scenario-request"})
            if self.headers.get_all("Content-Type", []) != ["application/json"]:
                return self.write(415)
            lengths = self.headers.get_all("Content-Length", [])
            if (len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,5}", lengths[0])
                    or int(lengths[0]) > lab_scenarios.MAX_BODY
                    or self.headers.get_all("Transfer-Encoding", [])):
                return self.write(413)
            try:
                length = int(lengths[0])
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError("incomplete request")
                body = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                                  parse_constant=_reject_constant)
            except (OSError, ValueError, RecursionError):
                return self.write(400, {"error": "invalid-scenario-request"})
            scenario_id = lab_scenarios.requested_scenario(body)
            if scenario_id is None:
                return self.write(400, {"error": "invalid-scenario-request"})
            if not lab_slot.acquire(blocking=False):
                return self.write(429, {"error": "one-paper-replay-at-a-time"})
            try:
                result = lab_scenarios.run(scenario_id)
            except lab_scenarios.ScenarioUnavailable:
                return self.write(503, {"error": lab_scenarios.UNAVAILABLE})
            finally:
                lab_slot.release()
            return self.write(200, result)

        def do_POST(self):
            origin = self.origin()
            if not origin or self.headers.get_all("Origin", []) != [origin]:
                return self.write(403)
            if self.path.partition("?")[0] in (lab_scenarios.CATALOG_PATH, lab_scenarios.RUN_PATH):
                if self.headers.get("Sec-Fetch-Site") == "cross-site":
                    return self.write(403)
                return self.run_scenario()
            if self.headers.get_all("Content-Type", []) != ["application/json"]:
                return self.write(415)
            lengths = self.headers.get_all("Content-Length", [])
            limit = LAB_MAX_BODY if self.path == "/api/lab/backtest" else 4096
            if (len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,5}", lengths[0])
                    or int(lengths[0]) > limit or self.headers.get_all("Transfer-Encoding", [])):
                return self.write(413)
            try:
                body = json.loads(self.rfile.read(int(lengths[0])), object_pairs_hook=_unique_object,
                                  parse_constant=_reject_constant)
                if type(body) is not dict:
                    return self.write(400)
                if self.path == "/api/pair" and set(body) == {"code"}:
                    return self.write(*pairing.pair(body["code"]))
                if not self.authorized():
                    return self.write(401)
                if self.path.startswith(CATALOG_PATH):
                    return self.write(405)
                if self.path == "/api/news/poll" and set(body) == {"enabled"} and type(body["enabled"]) is bool:
                    if news_poller is None:
                        return self.write(409, {"error":"news-polling-not-provisioned"})
                    return self.write(200, news_poller.set_enabled(body["enabled"]))
                if self.path == "/api/lab/backtest":
                    if not lab_slot.acquire(blocking=False):
                        return self.write(429, {"error": "one-paper-replay-at-a-time"})
                    try:
                        return self.write(200, run_lab(lab_catalog, body))
                    finally:
                        lab_slot.release()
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
    p.add_argument("--lab-spot-csv", type=Path)
    p.add_argument("--lab-spot-symbol")
    p.add_argument("--lab-spot-interval")
    p.add_argument("--lab-futures-dataset", type=Path)
    p.add_argument("--news-file", type=Path, help="preselected normalized local JSON")
    p.add_argument("--news-events", type=Path, help="optional preselected events JSON")
    p.add_argument("--news-stale-after", type=int, default=600)
    p.add_argument("--collect-news", action="store_true", help="opt in to bounded official RSS collection")
    p.add_argument("--news-every", type=int, default=300, help="poll interval (at least 300 seconds)")
    p.add_argument("--worker", action="store_true", help="run a paper supervisor with this process")
    p.add_argument("--open", action="store_true", help="open the control center in your browser")
    a = p.parse_args(argv)
    checked_origin(a.private_https_origin)
    if a.collect_news and a.news_file is not None:
        p.error("--collect-news uses a dedicated snapshot, not --news-file")
    if not 300 <= a.news_every <= 86400:
        p.error("--news-every must be 300–86400 seconds")
    if not (a.root / "control.sqlite").exists():
        supervisor.initialize(a.root, {})
    def show(code):
        print(f"Pairing code (one use, keep private): {code}", flush=True)
    catalog = build_catalog(spot_csv=a.lab_spot_csv, spot_symbol=a.lab_spot_symbol,
                            spot_interval=a.lab_spot_interval, futures_dataset=a.lab_futures_dataset)
    try:
        poller = NewsPolling(a.root, every=a.news_every) if a.collect_news else None
    except ValueError as exc:
        p.error(str(exc))
    with create_control(a.root, supervisor=supervisor, port=a.port, public_origin=a.private_https_origin,
                        announce=show, lab_catalog=catalog, news_file=a.news_file,
                        news_events=a.news_events, news_stale_after=a.news_stale_after,
                        news_poller=poller) as server:
        if poller is not None:
            poller.start()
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
        finally:
            if poller is not None:
                poller.close()


if __name__ == "__main__":
    main()
