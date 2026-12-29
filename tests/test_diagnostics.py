from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import errno
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.metadata import PackageNotFoundError
import json
import socket
import sqlite3
from threading import Thread

import pytest

from tradebot import diagnostics, paper_control
from tradebot.cli import main


PRIVATE = "private-diagnostics-fixture"
UNVERIFIED = "listening (Paper Lab unverified)"


@contextmanager
def running(server):
    with server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join(3)


def test_report_on_real_controller_uses_only_public_routes(tmp_path, monkeypatch, capsys):
    root = tmp_path / PRIVATE
    root.mkdir()
    db = root / "control.sqlite"
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("CREATE TABLE account (secret TEXT)")
        conn.execute("INSERT INTO account VALUES (?)", (PRIVATE,))
    before = db.read_bytes()
    connections = []
    original = socket.getaddrinfo

    def loopback_only(host, *args, **kwargs):
        assert host == "127.0.0.1"
        connections.append(host)
        return original(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", loopback_only)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.2:1")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.2:1")
    monkeypatch.setenv("PAPER_SUPPORT_TEST_TOKEN", PRIVATE)
    server = paper_control.create_control(root, supervisor=None, port=0, announce=lambda _: None)
    routes = []
    original_get = server.RequestHandlerClass.do_GET

    def capture(handler):
        assert "Authorization" not in handler.headers and "Cookie" not in handler.headers
        routes.append(handler.path)
        original_get(handler)

    server.RequestHandlerClass.do_GET = capture
    with running(server) as port:
        assert main(["doctor", "--root", str(root), "--port", str(port), "--json"]) == 0
    result = capsys.readouterr()
    assert PRIVATE not in result.out and str(tmp_path) not in result.out and not result.err
    report = json.loads(result.out)
    assert report["mode"] == "paper simulation only"
    assert report["control_sqlite"] == "ok"
    assert report["local_service"] == "listening (Paper Lab assets verified)"
    assert report["pwa_assets"] == "present"
    assert report["manifest_version"] == "unversioned"
    assert report["browser_installability"].startswith("unverified")
    assert report["external_network"] == "unknown (unchecked)"
    assert report["news_snapshot"] == {"state": "offline", "generated_at": None}
    assert routes == list(diagnostics.PWA_ASSETS) and connections
    assert db.read_bytes() == before
    assert list(root.iterdir()) == [db]


def test_bad_arguments_never_echo_input(capsys):
    for args in (["--port", PRIVATE], ["--port", "0"], ["--no-such-option", PRIVATE]):
        with pytest.raises(SystemExit, match="2"):
            main(["doctor", *args])
        captured = capsys.readouterr()
        assert PRIVATE not in captured.err and "Invalid diagnostics options" in captured.err
    with pytest.raises(SystemExit, match="0"):
        main(["doctor", "--help"])
    assert "usage: tradebot doctor" in capsys.readouterr().out


def test_default_path_and_human_report(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(diagnostics, "default_root", lambda: tmp_path / PRIVATE)
    monkeypatch.setattr(diagnostics, "loopback_service", lambda *_: "unknown")
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "local Python" in out and "unknown (unchecked)" in out and "missing" in out
    assert "tradebot.paper_control --open" in out and PRIVATE not in out
    assert not list(tmp_path.iterdir())

    def failing_home():
        raise RuntimeError(PRIVATE)

    monkeypatch.setattr(diagnostics, "default_root", failing_home)
    assert main(["doctor"]) == 2
    assert PRIVATE not in capsys.readouterr().err


def test_read_only_sqlite_reports_missing_corrupt_locked_and_wal(tmp_path):
    path = tmp_path / "data # ồ" / "control.sqlite"
    assert diagnostics.sqlite_integrity(path) == "missing" and not path.parent.exists()
    path.parent.mkdir()
    assert diagnostics.sqlite_integrity(path.parent) == "unavailable"
    path.write_bytes(b"not a database")
    assert diagnostics.sqlite_integrity(path) == "corrupt"
    path.write_bytes(b"SQLite format 3\0" + b"bad header" * 30)
    assert diagnostics.sqlite_integrity(path) == "corrupt"
    path.unlink()
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("CREATE TABLE app (state)")
        conn.execute("BEGIN EXCLUSIVE")
        assert diagnostics.sqlite_integrity(path) == "locked"
        conn.rollback()
        assert diagnostics.sqlite_integrity(path) == "ok"
        conn.execute("PRAGMA journal_mode=WAL")
    existing = sorted(p.name for p in path.parent.iterdir())
    assert diagnostics.sqlite_integrity(path) == "unverified (WAL mode)"
    assert sorted(p.name for p in path.parent.iterdir()) == existing


def test_listener_does_not_follow_redirect_or_expose_headers():
    class OtherService(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "https://example.invalid/" + PRIVATE)
            self.send_header("Set-Cookie", PRIVATE)
            self.end_headers()

        def log_message(self, *_):
            pass

    _, _, assets = diagnostics.packaged_pwa()
    with running(HTTPServer(("127.0.0.1", 0), OtherService)) as port:
        assert diagnostics.loopback_service(port, assets) == UNVERIFIED
        assert diagnostics.loopback_service(port, {}) == UNVERIFIED
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        assert diagnostics.loopback_service(sock.getsockname()[1], assets) == "not listening"


def test_service_probe_uses_fixed_errors(monkeypatch):
    def socket_error(_):
        raise OSError(errno.EACCES, PRIVATE)

    monkeypatch.setattr(diagnostics.HTTPConnection, "connect", socket_error)
    assert diagnostics.loopback_service(8770, {}) == "unknown"

    def protocol_error(*_):
        raise diagnostics.HTTPException(PRIVATE)

    monkeypatch.setattr(diagnostics.HTTPConnection, "connect", lambda _: None)
    monkeypatch.setattr(diagnostics.HTTPConnection, "request", protocol_error)
    assert diagnostics.loopback_service(8770, {"/sw.js": b"worker"}) == UNVERIFIED


def test_local_news_fresh_stale_failed_and_sanitized(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "news"
    folder.mkdir()
    feed = folder / "feed.json"
    marker = folder / "incomplete-poll.json"
    checked = datetime.now(timezone.utc) - timedelta(seconds=90)
    snapshot = {
        "schema_version": 1, "generated_at": checked.isoformat(), "source_status": "ok",
        "items": [{
            "id": "news-1", "title": PRIVATE, "url": "https://www.sec.gov/news",
            "source": "SEC", "category": "regulation", "symbols": ["BTCUSDT"],
            "published_at": checked.isoformat(), "observed_at": checked.isoformat(),
            "is_synthetic": False,
        }],
    }
    feed.write_text(json.dumps(snapshot), encoding="utf-8")
    assert diagnostics.local_news(tmp_path, None, 60) == {"state": "stale", "generated_at": checked.isoformat()}
    marker.write_text(PRIVATE, encoding="utf-8")
    assert diagnostics.local_news(tmp_path, None, 600)["state"] == "incomplete poll"
    assert diagnostics.local_news(tmp_path, folder, 600)["state"] == "unavailable"
    monkeypatch.setattr(diagnostics, "loopback_service", lambda *_: "unknown")
    assert main(["doctor", "--root", str(tmp_path), "--news-file", str(feed)]) == 0
    out = capsys.readouterr().out
    assert f"ok ({checked.isoformat()})" in out and PRIVATE not in out
    feed.write_text(PRIVATE, encoding="utf-8")
    assert diagnostics.local_news(tmp_path, feed, 600)["state"] == "error"


def test_only_numeric_release_and_manifest_versions_are_shown(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "version", lambda _: "1.2.3")
    assert diagnostics.release_version() == "1.2.3"
    monkeypatch.setattr(diagnostics, "version", lambda _: PRIVATE)
    assert diagnostics.release_version() == "unknown"

    def missing(_):
        raise PackageNotFoundError()

    monkeypatch.setattr(diagnostics, "version", missing)
    assert diagnostics.release_version() == "unknown"
    monkeypatch.setattr(diagnostics, "files", lambda _: tmp_path)
    assert diagnostics.packaged_pwa() == ("missing", "unknown", {})
    folder = tmp_path / "resources"
    folder.mkdir()
    for name in diagnostics.PWA_ASSETS.values():
        (folder / name).write_bytes(b"fixture")
    assert diagnostics.packaged_pwa() == ("invalid", "unknown", {})
    manifest = folder / "paper.webmanifest"
    for display, start, version, expected in (
        ("browser", "/", "1.2.3", ("invalid", "unknown")),
        ("standalone", "/elsewhere", None, ("invalid", "unknown")),
        ("standalone", "/", PRIVATE, ("present", "unknown")),
        ("standalone", "/", "1.2.3", ("present", "1.2.3")),
    ):
        manifest.write_text(json.dumps({"display": display, "start_url": start, "version": version}))
        assert diagnostics.packaged_pwa()[:2] == expected
