from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import http.client
import json
import sqlite3
import subprocess
import sys
import ssl
import threading
import time
from unittest.mock import MagicMock, patch
from xml.sax.saxutils import escape

import pytest

from tradebot import official_news as news

FED, SEC, KRAKEN = news.SOURCES
NOW = datetime(2026, 12, 28, 8, tzinfo=timezone.utc)


def rss(source=FED, *rows):
    if not rows:
        rows = (("Test only: announcement", source.url.replace("/feeds/", "/news/")+"?item=1", "Mon, 28 Dec 2026 07:00:00 GMT"),)
    content = "".join(f"<item><title>{escape(t)}</title><link>{escape(u)}</link><pubDate>{d}</pubDate><description>FULL_BODY_NEVER_STORE</description></item>" for t,u,d in rows)
    return ("<rss version='2.0'><channel>"+content+"</channel></rss>").encode()


def fails(_):
    raise OSError("PRIVATE_ERROR_NEVER_STORE")


@pytest.fixture
def paths(tmp_path):
    return tmp_path/"headlines.sqlite",tmp_path/"snapshot.json"


def test_normalization():
    rows, bad = news.normalize(FED, rss(), NOW)
    assert bad == 0
    assert rows[0]["scope"] == "broad_market"
    assert rows[0]["id"] == news.normalize(FED,rss(),NOW)[0][0]["id"]
    assert rows[0]["published_at"] == "2026-12-28T07:00:00.000000Z"
    assert rows[0]["observed_at"] == news.stamp(NOW)
    assert rows[0]["is_synthetic"] is False
    assert "FULL_BODY" not in str(rows)
    assert len(news.normalize(FED,rss(FED, *[(r["title"],r["url"],r["published_at"]) for r in rows]*2),NOW)[0])==1


def test_atom_and_missing_date():
    data = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Test atom</title><link rel="self" href="/feed"/><link href="/incidents/1"/></entry></feed>'
    rows, bad = news.normalize(KRAKEN,data,NOW)
    assert bad == 0
    assert rows[0]["url"] == "https://status.kraken.com/incidents/1"
    assert rows[0]["published_at"] is None
    assert "scope" not in rows[0]


@pytest.mark.parametrize("u",["http://www.federalreserve.gov/news/1","https://evil.example/news","//evil.example/news",
 "https://www.federalreserve.gov@evil.example/news","https://x@www.federalreserve.gov/news",
 "https://www.federalreserve.gov:444/news","https://www.federalreserve.gov:xyz/news","https://127.0.0.1/news","https://www.federalreserve.gov/",
 "/bad path","\\evil.example", "/x\x7f","/x"*600])
def test_link_rejection(u):
    with pytest.raises(ValueError):
        news.source_link(FED,u)


def test_bad_no_guess_or_markup():
    blob = rss(FED,("Future","/future","2027-01-01T00:00:00Z"),("Bad title <x>","/bad",""),
               ("Timezone unknown","/date","2026-12-27"),("A\u202eB","/ctrl",""),("Good","/ok",""))
    rows,bad=news.normalize(FED,blob,NOW)
    assert bad==4 and len(rows)==1 and rows[0]["published_at"] is None


@pytest.mark.parametrize("raw",[
    b"<!DOCTYPE rss [<!ENTITY x 'hidden'>]><rss><channel><item><title>&x;</title></item></channel></rss>",
    b'<?xml version="1.0"?><!DOCTYPE feed SYSTEM "http://localhost/private"><feed/>',
    b"<html>blocked</html>", b"<rss>", b"<rss/>",
    b"<rss><channel>"+b"<x>"*40+b"</x>"*40+b"</channel></rss>",
    b"<rss><channel>" + b"<item/>"*501+b"</channel></rss>",
    b"<rss><channel>" + b"<n/>"*30001+b"</channel></rss>",
    b"x"*(news.MAX_FEED+1),
], ids=[
    "internal-dtd", "external-dtd", "html", "truncated-xml", "empty-rss",
    "excessive-depth", "excessive-items", "excessive-nodes", "oversized-feed",
])
def test_reject_xml(raw):
    with pytest.raises(ValueError):
        news.normalize(FED,raw,NOW)


def test_state_and_first_observed(paths):
    db,out=paths
    first=news.collect(db,out,selected=(FED,SEC),clock=lambda:NOW,fetcher=rss)
    assert first["source_status"]=="ok" and len(first["items"])==2
    assert first["items"][0]["is_synthetic"] is True
    later=NOW+timedelta(minutes=5)
    again=news.collect(db,out,selected=(FED,SEC),clock=lambda:later,fetcher=lambda s:rss(s) if s==FED else fails(s))
    assert again["source_status"]=="partial" and len(again["items"])==2
    assert {r["observed_at"] for r in again["items"]}=={news.stamp(NOW)}
    off=news.collect(db,out,clock=lambda:later,offline=True,fetcher=fails)
    assert off["source_status"]=="offline"
    assert "PRIVATE_ERROR" not in out.read_text()
    assert news.collect(db,out,clock=lambda:later,fetcher=fails)["source_status"]=="stale"
    assert news.collect(db,out,clock=lambda:NOW+timedelta(days=15),fetcher=fails)["source_status"]=="error"
    assert not json.loads(out.read_text())["items"]


def test_source_subset_history_cap_and_changed_title(paths,monkeypatch):
    db,out=paths
    monkeypatch.setattr(news,"MAX_HISTORY",3)
    monkeypatch.setattr(news,"MAX_ITEMS",2)
    for j in range(5):
        news.collect(db,out,selected=(FED,),clock=lambda:NOW,
                     fetcher=lambda s:rss(s,(f"title {j}","/same","")))
    with closing(sqlite3.connect(db)) as c:
        assert c.execute("SELECT count(*) FROM headlines").fetchone()[0] == 3
    assert len(json.loads(out.read_text())["items"])==2
    assert news.collect(db,out,selected=(SEC,),offline=True,clock=lambda:NOW)["items"]==[]
    assert len(list(out.parent.glob(".news-*")))==0
    with pytest.raises(ValueError):
        news.collect(db,db)
    with pytest.raises(ValueError):
        news.collect(db,out,selected=(FED,FED))


def test_partial_and_snapshot_size(paths,monkeypatch):
    db,out=paths
    one=("Good","/one","")
    bad=("Invalid","https://foreign.example/","")
    state=news.collect(db,out,selected=(FED,),fetcher=lambda s:rss(s,one,bad),clock=lambda:NOW)
    assert state["source_status"]=="partial" and state["sources"][0]["rejected"]==1
    initial=len(out.read_bytes())
    monkeypatch.setattr(news,"MAX_SNAPSHOT",initial+80)
    state=news.collect(db,out,selected=(FED,),fetcher=lambda s:rss(s,one,("A"*350,"/second","")),clock=lambda:NOW)
    assert len(out.read_bytes())<=initial+80 and len(state["items"])<2


def dns(peer):
    return [(2,1,6,"",(peer,443))]


@pytest.mark.parametrize("peer",["10.0.0.1","127.0.0.1","::1","169.254.169.254","100.64.0.1","224.0.0.1","240.0.0.1",
    "64:ff9b::7f00:1","64:ff9b::a00:1","64:ff9b:1::7f00:1","2002:7f00:1::1",
    "2001:0:4136:e378:8000:63bf:3fff:fdd2","fec0::1","::ffff:10.0.0.1",
    "::ffff:8.8.8.8","::8.8.8.8","2001:db8::1","ff02::1",
    "2606:4700:4700::1111%eth0"])
def test_non_public_dns(peer):
    with patch.object(news.socket,"getaddrinfo",return_value=dns(peer)), pytest.raises(OSError):
        news.public_address("www.federalreserve.gov")


def test_public_pinned_tls():
    raw=MagicMock()
    context=MagicMock(spec=ssl.SSLContext)
    with patch.object(news.socket,"getaddrinfo",return_value=dns("8.8.8.8")), patch.object(news.socket,"create_connection",return_value=raw) as connect:
        c=news._PinnedHTTPS("www.federalreserve.gov",context=context,timeout=3)
        c.connect()
        connect.assert_called_once_with(("8.8.8.8",443),timeout=3)
        context.wrap_socket.assert_called_once_with(raw,server_hostname="www.federalreserve.gov")
        context.wrap_socket.side_effect=ssl.SSLError()
        with pytest.raises(ssl.SSLError):
            c.connect()
        raw.close.assert_called_once()


@contextmanager
def fixture_server(data, *, code=200, encoding=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_GET(self):
            self.send_response(code)
            self.send_header("Content-Length",str(len(data)))
            if encoding:self.send_header("Content-Encoding",encoding)
            self.end_headers()
            self.wfile.write(data)
    with HTTPServer(("127.0.0.1",0),Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown();thread.join()


def read_http(port):
    with closing(http.client.HTTPConnection("127.0.0.1",port,timeout=3)) as c:
        c.request("GET","/")
        return news._read_response(c,time.monotonic()+3)


def test_real_local_http_to_atomic_snapshot(paths):
    db,out=paths
    with fixture_server(rss()) as port:
        snapshot=news.collect(db,out,selected=(FED,),fetcher=lambda _:read_http(port),clock=lambda:NOW)
    assert snapshot["source_status"]=="ok" and snapshot==json.loads(out.read_text())
    assert snapshot["items"][0]["is_synthetic"] is True
    with closing(sqlite3.connect(db)) as c:
        stored=c.execute("SELECT item FROM headlines").fetchone()[0]
        assert "FULL_BODY" not in stored and "Test only" in stored


@pytest.mark.parametrize("data,code,encoding,err",[(b"blocked",403,None,OSError),(b"redirect",302,None,OSError),(b"gzip",200,"gzip",ValueError)])
def test_http_errors(data,code,encoding,err):
    with fixture_server(data,code=code,encoding=encoding) as port,pytest.raises(err):
        read_http(port)


def test_response_caps(monkeypatch):
    with fixture_server(b"abcd") as port:
        monkeypatch.setattr(news,"MAX_FEED",3)
        with pytest.raises(ValueError):
            read_http(port)
    response=MagicMock();response.__enter__.return_value=response
    response.status=200;response.getheader.side_effect=lambda name,default=None:default
    response.read1.return_value=b"xxxx"
    c=MagicMock();c.getresponse.return_value=response
    with pytest.raises(ValueError):
        news._read_response(c,time.monotonic()+1)
    with pytest.raises(TimeoutError):
        news._read_response(c,time.monotonic()-1)


def test_cli_offline_and_invalid(paths,capsys):
    db,out=paths
    args=["--db",str(db),"--out",str(out)]
    assert news.main(args+["--offline"])==0
    assert json.loads(capsys.readouterr().out)["source_status"]=="offline"
    with pytest.raises(SystemExit):
        news.main(args+["--every","1"])
    assert news.main(["--db",str(db),"--out",str(db),"--offline"])==2


def test_fetch_allowlist():
    with pytest.raises(ValueError):
        news.fetch(news.Source("bad","bad","https://bad.example/","market"))


def test_no_updated_date_as_published():
    blob=b'<feed><entry><title>Test</title><link href="/incident"/><updated>2026-12-27T00:00:00Z</updated></entry></feed>'
    assert news.normalize(KRAKEN,blob,NOW)[0][0]["published_at"] is None
    blob=b'<feed><entry><title>unsafe <x>markup</x></title><link href="/incident"/></entry></feed>'
    assert news.normalize(KRAKEN,blob,NOW)[1]==1


@pytest.mark.parametrize("error,reason",[(news.HTTPFeedError(429),"http_429"),(news.socket.gaierror(),"dns"),
    (ssl.SSLError(),"tls"),(TimeoutError(),"timeout"),(ValueError("secret raw value"),"invalid_feed"),
    (http.client.BadStatusLine("secret"),"network_or_protocol")])
def test_public_error_reason(paths,error,reason):
    db,out=paths
    def raise_error(_):
        raise error
    result=news.collect(db,out,selected=(FED,),fetcher=raise_error,clock=lambda:NOW)
    assert result["sources"][0]["issue"]==reason
    assert "secret" not in out.read_text()


def test_fetch_fixed_path():
    conn=MagicMock()
    with patch.object(news,"_PinnedHTTPS",return_value=conn) as make, patch.object(news,"_read_response",return_value=b"rss"):
        assert news._fetch_https(FED)==b"rss"
    make.assert_called_once()
    assert make.call_args.args==("www.federalreserve.gov",)
    assert conn.request.call_args.args==("GET","/feeds/press_monetary.xml")
    headers=conn.request.call_args.kwargs["headers"]
    assert headers["Accept-Encoding"]=="identity" and "Authorization" not in headers
    conn.close.assert_called_once()

def test_native_public_ipv6_and_mixed_dns_fail_closed():
    # Pure DNS fixtures: no sockets opened to these addresses.
    public = "2606:4700:4700::1111"
    with patch.object(news.socket,"getaddrinfo",return_value=dns(public)):
        assert news.public_address("www.federalreserve.gov")==public
    mixed = dns("8.8.8.8")+dns("64:ff9b::a00:1")
    with patch.object(news.socket,"getaddrinfo",return_value=mixed), pytest.raises(OSError):
        news.public_address("www.federalreserve.gov")

def test_child_success_and_fixed_process_boundary():
    with patch.object(news,"_fetch_https",return_value=b"rss"):
        assert news._child_payload("fed")==b"Orss"
        assert news._child_payload("bad")==b"Enetwork_or_protocol"
    with patch.object(news,"_fetch_https",side_effect=news.HTTPFeedError(403)):
        assert news._child_payload("fed")==b"Ehttp_403"
    with patch.object(news,"_bounded_process",return_value=subprocess.CompletedProcess([],0,stdout=b"Orss")) as call:
        assert news.fetch(FED)==b"rss"
    assert call.call_args.args==([sys.executable,"-m","tradebot.official_news","--fetch-source-internal","fed"],news.NETWORK_TIMEOUT)


@pytest.mark.parametrize("payload,code,reason",[(b"Ehttp_403",0,"http_403"),(b"Etls",0,"tls"),(b"",1,"network_or_protocol"),
    (b"Ehttp_999",0,"network_or_protocol"),(b"E\xff",0,"network_or_protocol"),(b"Xanything",0,"network_or_protocol"),
    (b"Epayload never exported",0,"network_or_protocol")])
def test_process_failure_reason_is_safe(payload,code,reason):
    with patch.object(news,"_bounded_process",return_value=subprocess.CompletedProcess([],code,stdout=payload)):
        with pytest.raises(news.FetchProcessError) as e:
            news.fetch(FED)
    assert news._issue(e.value)==reason


def test_timeout_mapped():
    with patch.object(news,"_bounded_process",side_effect=subprocess.TimeoutExpired("cmd",1)),pytest.raises(TimeoutError):
        news.fetch(FED)


def test_absolute_deadline_kills_header_trickle_process(tmp_path):
    # A real socketpair isolated in the child. Header fragments arrive within
    # per-read timeout but the assembled header exceeds the parent deadline.
    marker=tmp_path/"began"
    script=r"""
import http.client,socket,threading,time,sys
from pathlib import Path
from tradebot import official_news
a,b=socket.socketpair()
a.settimeout(.5)
def slow():
    try:
        for part in [b"HTTP/1.1 200 OK\r\n",b"X-Test: a\r\n",b"X-Test: b\r\n",b"Content-Length: 2\r\n",b"\r\n",b"OK"]:
            b.sendall(part);time.sleep(.25)
    except OSError:
        pass
threading.Thread(target=slow,daemon=True).start()
Path(sys.argv[1]).touch()
class FromSocket:
    def getresponse(self):
        r=http.client.HTTPResponse(a);r.begin();return r
official_news._read_response(FromSocket(),time.monotonic()+.6)
"""
    started=time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        news._bounded_process([sys.executable,"-c",script,str(marker)],.65)
    assert marker.exists()
    assert time.monotonic()-started<1.8


def test_resolution_stall_process_reaped(tmp_path):
    marker=tmp_path/"resolving"
    script=r"""
from pathlib import Path
import socket,sys,time
from tradebot import official_news
Path(sys.argv[1]).touch()
def never(*a,**k): time.sleep(10)
socket.getaddrinfo=never
official_news.public_address("www.federalreserve.gov")
"""
    started=time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        news._bounded_process([sys.executable,"-c",script,str(marker)],.65)
    assert marker.exists()
    assert time.monotonic()-started<1.8
