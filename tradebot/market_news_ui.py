"""Loopback-only, read-only display of normalized public news and market context."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from hashlib import sha256
import ipaddress
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

from .dashboard import _policy
from .experiment_config import _reject_constant, _unique_object

VERSION = "market-news-ui.v1"
MAX_BYTES = 512*1024
MAX_ITEMS = 200
CATEGORIES = {"market","exchange","regulation","security","macro","protocol","other"}
STATES = {"ok","partial","stale","error","offline"}
RISK_LEVELS = {"unknown","low","moderate","high","critical"}
SYMBOL = re.compile(r"[A-Z0-9][A-Z0-9._/-]{0,39}")
HOST = re.compile(r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}")


def _now():
    return datetime.now(timezone.utc)


def _stamp(raw, label, *, optional=False):
    if optional and raw is None:
        return None
    if not isinstance(raw,str) or len(raw)>40:
        raise ValueError(f"invalid {label} timestamp")
    value = datetime.fromisoformat(raw.replace("Z","+00:00"))
    if value.utcoffset() is None or value.utcoffset()!=timedelta(0):
        raise ValueError(f"{label} needs UTC")
    return value.astimezone(timezone.utc)


def _text(raw, label, maxlen, *, optional=False):
    if optional and raw is None:
        return None
    if (not isinstance(raw,str) or not 1 <= len(raw) <= maxlen or not raw.strip()
            or any(unicodedata.category(c) in ("Cc","Cf","Cs") for c in raw)):
        raise ValueError(f"invalid {label}")
    return raw


def _link(raw):
    """Render only plain external HTTPS links. Never make a network request."""
    if not isinstance(raw,str) or not raw.isascii() or len(raw)>1024 or any(c.isspace() or ord(c)<32 or c=="\\" for c in raw):
        raise ValueError("invalid source link")
    parts = urlsplit(raw)
    host = parts.hostname or ""
    if (parts.scheme!="https" or parts.username is not None or parts.password is not None
            or parts.port not in (None,443) or not HOST.fullmatch(host)
            or host.endswith((".localhost",".local",".internal",".test",".invalid",".example"))):
        raise ValueError("external HTTPS source required")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return raw, host
    raise ValueError("numeric source host forbidden")


def _load_bound(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("feed exceeds 512 KiB")
    value = json.loads(raw,object_pairs_hook=_unique_object,parse_constant=_reject_constant)
    if not isinstance(value,dict):
        raise ValueError("feed must be an object")
    return value,sha256(raw).hexdigest()


def _load(path):
    return _load_bound(path)[0]


def _items(obj, now, generated):
    raw = obj.get("items")
    if not isinstance(raw,list) or len(raw)>MAX_ITEMS:
        raise ValueError("invalid news item count")
    seen, items = set(), []
    for row in raw:
        if not isinstance(row,dict):
            raise ValueError("invalid item")
        ident = _text(row.get("id"),"item id",128)
        if ident in seen:
            raise ValueError("duplicate item id")
        seen.add(ident)
        title = _text(row.get("title"),"headline",400)
        source = _text(row.get("source"),"publisher",100)
        url, host = _link(row.get("url"))
        observed = _stamp(row.get("observed_at"),"observed")
        published = _stamp(row.get("published_at"),"published",optional=True)
        if observed > generated or observed > now or (published is not None and published>observed):
            raise ValueError("future or inconsistent article timestamp")
        category = row.get("category")
        symbols = row.get("symbols")
        if (not isinstance(category,str) or category not in CATEGORIES or not isinstance(symbols,list)
                or len(symbols)>12 or any(not isinstance(s,str) or not SYMBOL.fullmatch(s) for s in symbols)):
            raise ValueError("invalid category or market symbols")
        synthetic = row.get("is_synthetic")
        if type(synthetic) is not bool:
            raise ValueError("explicit synthetic label required")
        # Never pass embedded article HTML, arbitrary metadata or unbounded full text.
        # Only headline, publisher and source URL are necessary.
        event = _stamp(row.get("event_at"),"event",optional=True)
        expires = _stamp(row.get("expires_at"),"expiry",optional=True)
        if event is not None and expires is not None and expires <= event:
            raise ValueError("inconsistent event interval")
        items.append({"id":ident,"title":title,"source":source,"url":url,"host":host,
                      "event_at":None if event is None else event.isoformat(),
                      "expires_at":None if expires is None else expires.isoformat(),
                      "broad_market":row.get("scope")=="broad_market",
                      "observed_at":observed.isoformat(),
                      "published_at":None if published is None else published.isoformat(),
                      "category":category,"symbols":sorted(set(symbols)),"is_synthetic":synthetic})
    return sorted(items,key=lambda x:(x["published_at"] or x["observed_at"],x["id"]),reverse=True)


def _sources(obj, generated):
    rows = obj.get("sources",[])
    if not isinstance(rows,list) or len(rows)>32:
        raise ValueError("invalid publisher status list")
    result, seen = [], set()
    for row in rows:
        if not isinstance(row,dict):
            raise ValueError("invalid publisher status")
        key, status = row.get("source"),row.get("status")
        if (not isinstance(key,str) or not re.fullmatch("[a-z][a-z0-9._-]{0,39}",key)
                or key in seen or not isinstance(status,str) or status not in STATES):
            raise ValueError("invalid publisher status identity")
        seen.add(key)
        success = _stamp(row.get("last_success"),"last successful poll",optional=True)
        if success is not None and success > generated:
            raise ValueError("publisher timestamp after snapshot")
        accepted,rejected = row.get("accepted"),row.get("rejected")
        if any(type(v) is not int or not 0 <= v <= 100000 for v in (accepted,rejected)):
            raise ValueError("invalid publisher counts")
        result.append({"source":key,"status":status,"accepted":accepted,"rejected":rejected,
                       "last_success":None if success is None else success.isoformat()})
    return result


def _risks(path, ids, now, generated, stale_after, *, feed_state, snapshot_digest):
    base = {"state":"offline","generated_at":None,"items":{},"symbol":None,"venue":None}
    if path is None:
        return base
    # A successful older evaluation cannot override a degraded current feed.
    if feed_state!="ok":
        return {**base,"state":feed_state}
    try:
        value = _load(path)
        stamp = _stamp(value.get("as_of"),"event report")
        if (type(value.get("schema_version")) is not int or value["schema_version"] != 1
                or value.get("paper_only") is not True or type(value.get("is_synthetic")) is not bool
                or stamp > now):
            raise ValueError("invalid event report")
        symbol, venue = value.get("symbol"), value.get("venue")
        if (not isinstance(symbol,str) or not SYMBOL.fullmatch(symbol)
                or (venue is not None and not _text(venue,"venue",40))):
            raise ValueError("invalid context market")
        source = value.get("source_status")
        if source not in STATES:
            raise ValueError("unavailable source context")
        base.update(generated_at=stamp.isoformat(),symbol=symbol,venue=venue)
        if source!="ok":
            return {**base,"state":source}
        if stamp < generated or (now-stamp).total_seconds()>stale_after:
            return {**base,"state":"stale"}
        # Require exact-byte binding from the news_context adapter. A timestamp
        # alone does not prove the evaluator read THIS version of the snapshot.
        digest = value.get("input_sha256")
        if (not isinstance(digest,str) or not re.fullmatch("[0-9a-f]{64}",digest)
                or digest!=snapshot_digest or value.get("execution_authorized") is not False):
            return {**base,"state":"unverified"}
        try:
            bound_generated = _stamp(value.get("snapshot_generated_at"),"snapshot binding")
        except ValueError:
            return {**base,"state":"unverified"}
        if bound_generated!=generated:
            return {**base,"state":"unverified"}
        if value["is_synthetic"]:
            return {**base,"state":"synthetic"}
        rows = value.get("events")
        if not isinstance(rows,list) or len(rows)>MAX_ITEMS:
            raise ValueError("invalid event context")
        indexed = {}
        for row in rows:
            ident, level, status = row["item_id"],row["risk_level"],row["status"]
            if ident is None and status=="refused":
                continue
            if (not isinstance(ident,str) or not isinstance(level,str) or level not in RISK_LEVELS
                    or not isinstance(status,str) or status not in ("active","scheduled","refused","excluded")):
                raise ValueError("invalid event level")
            if ident in indexed:
                raise ValueError("duplicate event context")
            if ident in ids:
                indexed[ident] = {"risk_level":level,"status":status}
        return {**base,"state":"ok","items":indexed}
    except (ValueError,OSError,TypeError,KeyError,RecursionError):
        return {**base,"state":"error"}


def read_news(feed_path=None, *, events_path=None, stale_after=600, now=None):
    """Read one bounded normalized JSON snapshot; never follow URLs from it."""
    if type(stale_after) is not int or not 60 <= stale_after <= 86400:
        raise ValueError("stale_after must be 60–86400 seconds")
    if now is not None and (not isinstance(now,datetime) or now.utcoffset() is None):
        raise ValueError("aware observation time required")
    now = _now() if now is None else now.astimezone(timezone.utc)
    base = {"version":VERSION,"read_at":now.isoformat(),"stale_after_seconds":stale_after,
            "generated_at":None,"age_seconds":None,"snapshot_sha256":None,"items":[],"sources":[],
            "event_context":{"state":"offline","generated_at":None,"items":{},"symbol":None,"venue":None},
            "state":"offline","source_status":"offline"}
    if feed_path is None:
        return base
    try:
        obj,digest = _load_bound(feed_path)
        if type(obj.get("schema_version")) is not int or obj["schema_version"]!=1:
            raise ValueError("unsupported news schema")
        stamp = _stamp(obj.get("generated_at"),"feed")
        if stamp > now:
            raise ValueError("future feed snapshot")
        state = obj.get("source_status")
        if not isinstance(state,str) or state not in STATES:
            raise ValueError("invalid collection state")
        items = _items(obj,now,stamp)
        sources = _sources(obj,stamp)
        age = max(0,(now-stamp).total_seconds())
        effective = "partial" if state=="ok" and any(pub["status"]!="ok" for pub in sources) else state
        if effective in ("ok","partial") and age>stale_after:
            effective="stale"
        risks = _risks(events_path,{r["id"] for r in items if not r["is_synthetic"]},now,stamp,stale_after,
                       feed_state=effective,snapshot_digest=digest)
        return {**base,"source_status":state,"state":effective,
                "generated_at":stamp.isoformat(),"age_seconds":age,"snapshot_sha256":digest,"items":items,"sources":sources,
                "event_context":risks}
    except FileNotFoundError:
        return base
    except (ValueError,OSError,TypeError,RecursionError):
        return {**base,"state":"error","source_status":"error"}


def create_server(feed_path=None, *, events_path=None, stale_after=600, port=8769):
    if type(port) is not int or not 0<=port<=65535:
        raise ValueError("invalid News port")
    read_news(None,stale_after=stale_after)  # validate before starting server
    document = files("tradebot").joinpath("resources","market_news.html").read_bytes()
    document = document.replace(b"\r\n",b"\n").replace(b"\r",b"\n")
    policy = _policy(document)

    class Handler(BaseHTTPRequestHandler):
        server_version = "PaperNews"
        sys_version = ""
        timeout = 5

        def log_message(self,*_args):
            pass

        def _write(self,status,data,mime="application/json; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy",policy)
            self.send_header("Connection","close")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            origin = f"http://127.0.0.1:{self.server.server_address[1]}"
            if (self.headers.get_all("Host") != [origin.removeprefix("http://")]
                    or self.headers.get("Origin") not in (None,origin)
                    or self.headers.get("Sec-Fetch-Site")=="cross-site"):
                return self._write(403,b'{"error":"loopback only"}')
            if self.path in ("/","/news/"):
                return self._write(200,document,"text/html; charset=utf-8")
            if self.path == "/news/feed":
                data = read_news(feed_path,events_path=events_path,stale_after=stale_after)
                return self._write(200,json.dumps(data,ensure_ascii=False,allow_nan=False).encode())
            return self._write(404,b'{"error":"unknown endpoint"}')

        def do_POST(self):
            return self._write(405,b'{"error":"read-only endpoint"}')

        def do_OPTIONS(self):
            return self._write(405,b'{"error":"cross-origin API disabled"}')

    return ThreadingHTTPServer(("127.0.0.1",port),Handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed",type=Path,help="preselected normalized local JSON")
    parser.add_argument("--events",type=Path,help="optional preselected local event context JSON")
    parser.add_argument("--stale-after",type=int,default=600)
    parser.add_argument("--port",type=int,default=8769)
    args=parser.parse_args(argv)
    try:
        server = create_server(args.feed,events_path=args.events,stale_after=args.stale_after,port=args.port)
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
    print(f"Market News: http://127.0.0.1:{server.server_address[1]}/news/",flush=True)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
