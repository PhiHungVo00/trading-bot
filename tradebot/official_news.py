"""Free official headlines, collected only from fixed public HTTPS RSS endpoints."""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time
import unicodedata
from urllib.parse import urljoin, urlsplit
from xml.parsers import expat

MAX_FEED = 2 * 1024 * 1024
MAX_ITEMS = 160
MAX_HISTORY = 1000
MAX_SNAPSHOT = 512 * 1024
HISTORY_DAYS = 14
MIN_POLL = 300
NETWORK_TIMEOUT = 12
# IPv6 transport must be native public unicast: globally classified transition
# addresses can encapsulate loopback/private IPv4 on a deployment's NAT route.
_IPV6_LOCAL_OR_TRANSITION = tuple(ipaddress.ip_network(prefix) for prefix in (
    "::/96", "::ffff:0:0/96", "64:ff9b::/96", "64:ff9b:1::/48",
    "2001::/32", "2002::/16", "fec0::/10",
))


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    url: str
    category: str
    scope: str | None = None


SOURCES = (
    Source("fed", "Federal Reserve", "https://www.federalreserve.gov/feeds/press_monetary.xml", "macro", "broad_market"),
    Source("sec", "US SEC", "https://www.sec.gov/news/pressreleases.rss", "regulation"),
    Source("kraken", "Kraken Status", "https://status.kraken.com/history.rss", "exchange"),
)


def utc_now():
    return datetime.now(timezone.utc)


def stamp(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("timezone required")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def source_link(source, raw):
    """An article's link is displayed, never fetched. Accept only the publisher's host."""
    if not raw or len(raw) > 1024 or not raw.isascii() or any(
        ch.isspace() or ord(ch) < 32 or ch in "\\\x7f" for ch in raw
    ):
        raise ValueError("invalid article link")
    u = urlsplit(urljoin(source.url, raw))
    if (u.scheme != "https" or u.hostname != urlsplit(source.url).hostname
            or u.username is not None or u.password is not None or u.port not in (None, 443)):
        raise ValueError("foreign article link")
    if not u.path.startswith("/") or u.path == "/":
        raise ValueError("article path required")
    return u._replace(netloc=u.hostname, fragment="").geturl()


def public_address(host):
    """Resolve once; reject private/special targets and pin a numeric peer for TLS."""
    peers = {record[4][0] for record in socket.getaddrinfo(
        host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)}
    if not peers:
        raise OSError("no publisher address")
    for peer in peers:
        ip = ipaddress.ip_address(peer)
        if (not ip.is_global or ip.is_multicast or ip.is_reserved
                or (isinstance(ip, ipaddress.IPv6Address) and
                    (ip.scope_id is not None or ip.ipv4_mapped is not None
                     or any(ip in block for block in _IPV6_LOCAL_OR_TRANSITION)))):
            raise OSError("non-public or translated publisher address")
    return sorted(peers, key=lambda x: (":" in x, x))[0]


class _PinnedHTTPS(http.client.HTTPSConnection):
    def connect(self):
        peer = public_address(self.host)
        raw = socket.create_connection((peer, 443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


class HTTPFeedError(OSError):
    """Expose a status code, never an external response or exception message."""
    def __init__(self, status):
        self.status = status
        super().__init__("publisher HTTP response")


def _read_response(connection, deadline):
    with connection.getresponse() as response:
        if response.status != 200:
            raise HTTPFeedError(response.status)
        if response.getheader("Content-Encoding", "identity").lower() != "identity":
            raise ValueError("unexpected compression")
        size = response.getheader("Content-Length")
        if size is not None and not 0 <= int(size) <= MAX_FEED:
            raise ValueError("feed size")
        out = bytearray()
        while True:
            if time.monotonic() >= deadline:
                raise TimeoutError("feed deadline")
            data = response.read1(min(16384, MAX_FEED + 1 - len(out)))
            if not data:
                break
            out.extend(data)
            if len(out) > MAX_FEED:
                raise ValueError("oversized feed")
        return bytes(out)


def _fetch_https(source):
    """Child-only network request; parent owns the absolute process deadline."""
    if source not in SOURCES:
        raise ValueError("unknown official feed")
    u = urlsplit(source.url)
    deadline = time.monotonic() + NETWORK_TIMEOUT
    # Construct a verified client explicitly; do not inherit SSLKEYLOGFILE.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs()
    with closing(_PinnedHTTPS(u.hostname, port=443, timeout=NETWORK_TIMEOUT,
                              context=context)) as conn:
        # No redirect, custom URL, proxy, cookies or credentials.
        conn.request("GET", u.path, headers={"User-Agent": "TradingBot-PaperNews/1.0 (public RSS headlines)",
                                              "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
                                              "Accept-Encoding": "identity", "Connection": "close"})
        return _read_response(conn, deadline)



_ALLOWED_ISSUES = {"dns", "tls", "timeout", "invalid_feed", "network_or_protocol"}


class FetchProcessError(OSError):
    def __init__(self, issue):
        self.issue = issue
        super().__init__("official feed worker unavailable")


def _issue(exc):
    if isinstance(exc, HTTPFeedError):
        return "http_" + str(exc.status)
    if isinstance(exc, FetchProcessError):
        return exc.issue
    if isinstance(exc, socket.gaierror):
        return "dns"
    if isinstance(exc, ssl.SSLError):
        return "tls"
    if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)):
        return "timeout"
    if isinstance(exc, ValueError):
        return "invalid_feed"
    return "network_or_protocol"


def _bounded_process(command, timeout):
    # A subprocess (not a timed-out thread) bounds DNS, connect/TLS, headers
    # and body together. subprocess.run kills/reaps the direct child on timeout.
    return subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=timeout, check=False)


def fetch(source):
    if source not in SOURCES:
        raise ValueError("unknown official feed")
    # Command and source are constants; never accept a URL, shell string or path.
    try:
        result = _bounded_process([sys.executable, "-m", "tradebot.official_news",
                                   "--fetch-source-internal", source.key], NETWORK_TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("official feed worker deadline") from exc
    if result.returncode or not result.stdout or len(result.stdout) > MAX_FEED + 1:
        raise FetchProcessError("network_or_protocol")
    marker, payload = result.stdout[:1], result.stdout[1:]
    if marker == b"O":
        return payload
    if marker == b"E":
        try:
            issue = payload.decode("ascii")
            if issue in _ALLOWED_ISSUES or (len(issue) == 8 and issue.startswith("http_")
                    and issue[5:].isdigit() and 100 <= int(issue[5:]) <= 599):
                raise FetchProcessError(issue)
        except UnicodeDecodeError:
            pass
    raise FetchProcessError("network_or_protocol")


def _child_payload(key):
    source = next((s for s in SOURCES if s.key == key), None)
    if source is None:
        return b"Enetwork_or_protocol"
    try:
        return b"O" + _fetch_https(source)
    except (OSError, ValueError, http.client.HTTPException) as exc:
        return b"E" + _issue(exc).encode("ascii")


def _date(text):
    if not text:
        return None
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        value = parsedate_to_datetime(text)
    return stamp(value)


def _title(text):
    # Do not interpret or render HTML markup or controls in external headlines.
    clean = " ".join(unicodedata.normalize("NFC", text).split())
    if (not clean or len(clean) > 400 or "<" in clean or ">" in clean
            or any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in clean)):
        raise ValueError("invalid headline")
    return clean


def _parse_xml(raw):
    """Streaming parser with forbidden DTD/entities, bounded structure and no article body."""
    if not isinstance(raw, bytes) or len(raw) > MAX_FEED:
        raise ValueError("invalid feed bytes")
    parser = expat.ParserCreate(namespace_separator=" ")
    stack, rows = [], []
    state = None
    fields = {"title", "link", "pubDate", "published", "updated", "date"}
    count = 0
    root = None
    seen_container = False

    def forbid(*_):
        raise ValueError("DTD/entities forbidden")

    def start(name, attrs):
        nonlocal state, count, root, seen_container
        tag = name.split(" ")[-1]
        stack.append(tag)
        count += 1
        if count > 30000 or len(stack) > 32:
            raise ValueError("XML structure limit")
        if len(stack) == 1:
            root = tag
            if root not in ("rss", "feed"):
                raise ValueError("expected RSS or Atom")
        if stack == ["rss", "channel"] or stack == ["feed"]:
            seen_container = True
        if stack in (["rss", "channel", "item"], ["feed", "entry"]):
            state = {"depth": len(stack), "data": {}}
        if state is not None and len(stack) == state["depth"] + 2 and stack[-2] == "title":
            state["data"]["title"] = "<embedded>"
        if state is not None and len(stack) == state["depth"] + 1 and tag in fields:
            if tag == "link" and "href" in attrs:
                if attrs.get("rel", "alternate") == "alternate":
                    state["data"].setdefault("link", attrs["href"])
            else:
                state["data"].setdefault(tag, "")

    def chars(value):
        if state is not None and len(stack) == state["depth"] + 1 and stack[-1] in fields:
            tag = stack[-1]
            if tag in state["data"]:
                state["data"][tag] = (state["data"][tag] + value)[:2049]

    def end(_):
        nonlocal state
        if state is not None and len(stack) == state["depth"]:
            rows.append(state["data"])
            state = None
            if len(rows) > 500:
                raise ValueError("too many feed entries")
        stack.pop()

    parser.StartDoctypeDeclHandler = forbid
    parser.EntityDeclHandler = forbid
    parser.ExternalEntityRefHandler = forbid
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = chars
    try:
        parser.Parse(raw, True)
    except expat.ExpatError as exc:
        raise ValueError("malformed RSS/Atom") from exc
    if not seen_container:
        raise ValueError("feed container missing")
    return rows


def normalize(source, raw, observed):
    rows, rejected, seen = [], 0, set()
    for item in _parse_xml(raw):
        try:
            title = _title(item.get("title", ""))
            link = source_link(source, item.get("link", "").strip())
            published = _date((item.get("pubDate") or item.get("published") or "").strip())
            if published is not None and published > stamp(observed):
                raise ValueError("future publication")
        except (ValueError, TypeError, OverflowError):
            rejected += 1
            continue
        ident = hashlib.sha256((source.key + "\n" + link + "\n" + title).encode()).hexdigest()
        if ident in seen:
            continue
        seen.add(ident)
        row = dict(id=ident, title=title, source=source.name, url=link, category=source.category,
                   symbols=[], published_at=published, observed_at=stamp(observed), is_synthetic=False)
        if source.scope:
            row["scope"] = source.scope
        rows.append(row)
    return rows, rejected


def _atomic(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    if len(raw) > MAX_SNAPSHOT:
        raise ValueError("snapshot too large")
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".news-", delete=False) as f:
            name = Path(f.name)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if name is not None:
            name.unlink(missing_ok=True)


def collect(db_path, out_path, *, selected=SOURCES, offline=False, fetcher=fetch, clock=utc_now, may_fetch=None):
    """One bounded transaction. Only a test caller may inject a transport or clock."""
    db_path, out_path = Path(db_path), Path(out_path)
    if db_path.resolve() == out_path.resolve() or (db_path.exists() and out_path.exists() and db_path.samefile(out_path)):
        raise ValueError("snapshot and archive paths must differ")
    if not selected or len(set(selected)) != len(selected) or any(s not in SOURCES for s in selected):
        raise ValueError("invalid publisher selection")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path, timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS headlines (id TEXT PRIMARY KEY, source_key TEXT NOT NULL, observed TEXT NOT NULL, sort_time TEXT NOT NULL, item TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS publishers (source_key TEXT PRIMARY KEY, last_success TEXT)")
        db.execute("BEGIN IMMEDIATE")
        states = []
        for source in selected:
            status, rejected, n, issue = "offline", 0, 0, None
            before = db.execute("SELECT last_success FROM publishers WHERE source_key=?", (source.key,)).fetchone()
            last = before[0] if before else None
            # Host pause is checked immediately before admission to each fixed source.
            if not offline and (may_fetch is None or may_fetch()):
                try:
                    raw = fetcher(source)
                    observed = clock()
                    rows, rejected = normalize(source, raw, observed)
                    n = len(rows)
                    status = "partial" if rejected else "ok"
                    if n or not rejected:
                        last = stamp(observed)
                        db.execute("INSERT INTO publishers VALUES (?,?) ON CONFLICT(source_key) DO UPDATE SET last_success=excluded.last_success", (source.key, last))
                    for row in rows:
                        if fetcher is not fetch:
                            row["is_synthetic"] = True
                        t = row["published_at"] or row["observed_at"]
                        db.execute("INSERT OR IGNORE INTO headlines VALUES (?,?,?,?,?)",
                                   (row["id"], source.key, row["observed_at"], t, json.dumps(row, ensure_ascii=False)))
                except (OSError, ValueError, http.client.HTTPException) as exc:
                    # Never export response bodies, URLs with credentials, or exception text.
                    status = "error"
                    issue = _issue(exc)
            states.append(dict(source=source.key, status=status, last_success=last, accepted=n, rejected=rejected, issue=issue))
        now = clock()
        generated = stamp(now)
        cutoff = stamp(now - timedelta(days=HISTORY_DAYS))
        db.execute("DELETE FROM headlines WHERE observed < ? OR sort_time < ?", (cutoff, cutoff))
        db.execute("DELETE FROM headlines WHERE id NOT IN (SELECT id FROM headlines ORDER BY observed DESC,id LIMIT ?)", (MAX_HISTORY,))
        found = db.execute("SELECT source_key,item FROM headlines ORDER BY sort_time DESC,id LIMIT ?", (MAX_HISTORY,)).fetchall()
        keys = {source.key for source in selected}
        items = [json.loads(item) for key, item in found if key in keys][:MAX_ITEMS]
        if offline or all(s["status"] == "offline" for s in states):
            status = "offline"
        elif all(s["status"] == "ok" for s in states):
            status = "ok"
        elif any(s["status"] in ("ok", "partial") for s in states):
            status = "partial"
        else:
            status = "stale" if items else "error"
        payload = {"schema_version": 1, "generated_at": generated, "source_status":status,
                   "items": items, "sources": states}
        # Unicode can expand the byte count; the UI accepts at most 512 KiB.
        while len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()) > MAX_SNAPSHOT:
            payload["items"].pop()
        _atomic(out_path, payload)
    return payload


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=Path("run/market-news.sqlite"))
    p.add_argument("--out", type=Path, default=Path("run/market-news.json"))
    p.add_argument("--source", action="append", choices=[s.key for s in SOURCES],
                   help="repeat to select specific official sources; default all")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true")
    mode.add_argument("--every", type=int, metavar="SECONDS")
    mode.add_argument("--offline", action="store_true")
    args = p.parse_args(argv)
    if args.every is not None and not MIN_POLL <= args.every <= 86400:
        p.error(f"poll interval must be {MIN_POLL}–86400 seconds")
    selected = tuple(s for s in SOURCES if not args.source or s.key in args.source)
    try:
        while True:
            result = collect(args.db, args.out, selected=selected, offline=args.offline)
            print(json.dumps({k: result[k] for k in ("generated_at", "source_status", "sources")}), flush=True)
            if args.every is None:
                return 2 if result["source_status"] == "error" else 0
            time.sleep(args.every)
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, sqlite3.Error):
        print("News snapshot unavailable; check writable distinct output paths.")
        return 2


if __name__ == "__main__":
    # Only the parent process uses this fixed source selector. No arbitrary input.
    if len(sys.argv) == 3 and sys.argv[1] == "--fetch-source-internal":
        sys.stdout.buffer.write(_child_payload(sys.argv[2]))
        raise SystemExit(0)
    raise SystemExit(main())
