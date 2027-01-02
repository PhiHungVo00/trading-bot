"""Offline tests at the real HTTP boundary, not just markup checks."""
import http.client
import json
from pathlib import Path
import sqlite3
import threading
import time
from unittest import mock

import pytest

from tradebot import paper_control as m


class Fake:
    def __init__(self):
        self.enabled = False
        self.config = dict(markets=["BTCUSDT"])

    def status(self, root):
        return {"money":"simulated","exchange_orders":False,"config":self.config,
                "enabled":self.enabled,"markets":[{"symbol":"BTCUSDT"}]}

    def set_enabled(self, root, enabled):
        self.enabled = enabled
        return self.status(root)

    def configure(self, root, c):
        if self.enabled:
            raise ValueError("locked")
        self.config.update(c)
        return self.status(root)


class _OpaqueCodes(list):
    def __repr__(self):
        # Pytest prints fixture repr on assertion failure; never expose local
        # one-time pairing codes in logs, even when they are test-only.
        return "<pairing codes redacted>"


@pytest.fixture
def service(tmp_path):
    codes, fake = _OpaqueCodes(), Fake()
    with m.create_control(tmp_path, supervisor=fake, port=0, public_origin="https://paper.example", announce=codes.append,
                          news_file=tmp_path/"news.json", news_events=tmp_path/"events.json") as server:
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        def request(path, *, method="GET", body=None, headers=None, raw=None, duplicates=(), split_body=False):
            conn = http.client.HTTPConnection("127.0.0.1",server.server_port, timeout=3)
            h = {"Origin":f"http://127.0.0.1:{server.server_port}","Content-Type":"application/json",**(headers or {})}
            data = (b"" if method in ("GET","HEAD") and body is None else json.dumps(body).encode()) if raw is None else raw
            conn.putrequest(method,path,skip_host="Host" in h)
            for k,v in h.items():
                conn.putheader(k,v)
            if "Content-Length" not in h:
                conn.putheader("Content-Length",str(len(data)))
            for k,v in duplicates:
                conn.putheader(k,v)
            if split_body:
                conn.endheaders()
                time.sleep(.002)
                conn.send(data)
            else:
                conn.endheaders(data)
            r=conn.getresponse()
            out=r.status,r.read(),dict(r.getheaders())
            conn.close()
            return out
        try:
            yield request,codes,fake,tmp_path
        finally:
            server.shutdown()
            t.join(4)


def test_assets_and_host(service):
    call,_,_,_=service
    for path in (*m.ASSETS,"/sample/","/sample/result","/market/BTCUSDT/"):
        n,b,h=call(path)
        assert n==200 and b and len(b)==int(h["Content-Length"]) and h["Cache-Control"]=="no-store" and h["X-Frame-Options"]=="DENY"
    assert b'href="/#bot"' in call("/market/BTCUSDT/")[1] and b'href="/#bot"' in call("/sample/")[1]
    assert "connect-src 'self'" in call("/sw.js")[2]["Content-Security-Policy"]
    assert call("/",method="HEAD")[1]==b""
    assert call("/",headers={"Host":"attacker.test"})[0]==403
    assert call("/",duplicates=[("Host","paper.example")])[0]==403
    assert call("/",headers={"Host":"paper.example"})[0]==200
    assert call("/api/status")[0]==401
    assert call("/any",headers={"Authorization":"Bearer wrong"})[0]==401


def test_actions(service):
    call,codes,fake,root=service
    def post(path,body,h=None):
        return call(path,method="POST",body=body,headers=h)
    first=codes[0]
    n,b,_=post("/api/pair",{"code":first},{"Host":"paper.example","Origin":"https://paper.example"})
    assert n==200 and codes[-1]!=first
    h={"Authorization":"Bearer "+json.loads(b)["session"]}
    assert post("/api/pair",{"code":first})[0]==403
    assert post("/api/pair",{"code":5})[0]==403
    assert call("/api/status",headers=h)[0]==200
    assert not json.loads(call("/api/status",headers=h)[1])["markets"][0]["has_snapshot"]
    (root/"BTCUSDT.sqlite").touch()
    assert json.loads(call("/api/status",headers=h)[1])["markets"][0]["has_snapshot"]
    assert post("/api/session",{"enabled":True})[0]==401
    assert post("/api/session",{"enabled":True},h)[0]==200 and fake.enabled
    config={"markets":["BTCUSDT"],"strategy":"cash","interval":"1h","initial_cash":10000,"allocation":.1,"max_drawdown":.1,"leverage":1}
    assert post("/api/config",config,h)[0]==400
    assert post("/api/session",{"enabled":False},h)[0]==200
    assert post("/api/config",config,h)[0]==200 and fake.config["interval"]=="1h"
    assert post("/api/session",{"enabled":1},h)[0]==400
    assert post("/api/config",{"unknown":True},h)[0]==400
    assert call("/market/ETHUSDT/result",headers=h)[0]==404
    assert call("/market/BTCUSDT/result",headers=h)[0]==503
    with mock.patch.object(m,"read_futures_snapshot",return_value={"demo":True}):
        assert json.loads(call("/market/BTCUSDT/result",headers=h)[1])=={"demo":True}
    with mock.patch.object(fake,"set_enabled",side_effect=sqlite3.OperationalError("not exposed")):
        n,b,_=post("/api/session",{"enabled":True},h)
        assert n==503 and b"not exposed" not in b
    assert post("/api/logout",{},h)[0]==200
    assert call("/api/status",headers=h)[0]==401


@pytest.mark.parametrize("headers,status", [({"Origin":"http://unknown.test"},403),({"Host":"attacker.test"},403),
                                             ({"Content-Type":"text/plain"},415),({"Content-Length":"4097"},413),
                                             ({"Transfer-Encoding":"chunked"},413)])
def test_request_shape(service,headers,status):
    assert service[0]("/api/pair",method="POST",body={},headers=headers)[0]==status


def test_invalid_bodies(service):
    call=service[0]
    assert call("/api/pair",method="POST",raw=b"{")[0]==400
    assert call("/api/pair",method="POST",body=[])[0]==400
    assert call("/api/pair",method="POST",duplicates=[("Origin","https://paper.example")])[0]==403
    assert call("/api/pair",method="POST",duplicates=[("Content-Length","1")])[0]==413


def test_secrets_rotation_expiry_and_pressure():
    now=[10.0];codes=[];a=m.Pairing(codes.append,lambda:now[0])
    for _ in range(6):
        assert a.pair("bad")[0]==403
    assert a.pair(codes[-1])[0]==429
    now[0]+=61
    sessions=[]
    for _ in range(9):
        n,b=a.pair(codes[-1]);assert n==200;sessions.append("Bearer "+b["session"])
    assert not a.authorized(sessions[0]) and a.authorized(sessions[-1])
    now[0]+=8*3600
    assert not a.authorized(sessions[-1])
    a.pair(codes[-1]);assert len(a.sessions)==1


@pytest.mark.parametrize("text",[None,"https://paper.example","https://box.private:8443"])
def test_private_origin_valid(text):
    assert m.checked_origin(text)==text


@pytest.mark.parametrize("text",["http://paper.example","https://user@host","https://x/y","https://x?token=a",
                                 "https://x#k","https://X","https://x:0","https://x:99999"])
def test_private_origin_invalid(text):
    with pytest.raises(ValueError):
        m.checked_origin(text)


def test_entry_point(tmp_path):
    import sys
    from types import SimpleNamespace
    backend=SimpleNamespace(initialize=mock.Mock(),serve=mock.Mock())
    stub=mock.MagicMock();stub.__enter__.return_value=stub
    stub.server_port=9212;stub.serve_forever.side_effect=KeyboardInterrupt
    import tradebot
    with mock.patch.object(tradebot,"paper_supervisor",backend,create=True), mock.patch.dict(sys.modules,{"tradebot.paper_supervisor":backend}), \
            mock.patch.object(m,"create_control",return_value=stub), mock.patch.object(m.webbrowser,"open") as op:
        m.main(["--root",str(tmp_path),"--worker","--open"])
        assert backend.initialize.called and op.call_args.args==("http://127.0.0.1:9212/",)
        Path(tmp_path,"control.sqlite").touch()
        m.main(["--root",str(tmp_path)])
        assert backend.initialize.call_count==1

def test_short_registered_market_does_not_lose_its_chart(service):
    call,codes,fake,_=service
    token=json.loads(call("/api/pair",method="POST",body={"code":codes[-1]})[1])["session"]
    fake.config["markets"]=["WUSDT","OPUSDT"]
    with mock.patch.object(m,"read_futures_snapshot",return_value={"money":"simulated"}):
        for symbol in fake.config["markets"]:
            assert call(f"/market/{symbol}/result",headers={"Authorization":"Bearer "+token})[0]==200

def test_named_client_manifest_and_real_navigation(service):
    call,_,_,_=service
    manifest=json.loads(call("/manifest.webmanifest")[1])
    assert manifest["short_name"]=="Vua Cờ Bạc"
    assert manifest["display"]=="standalone" and manifest["start_url"]=="/"
    html=call("/")[1].decode("utf-8")
    for name in ("bot","watch","settings"):
        assert f'data-tab="{name}"' in html
    assert 'name="theme-color" content="#fffbf7"' in html
    assert 'prefers-reduced-motion:no-preference' in html
    assert 'transition:transform .14s' in html and 'transition:background-color' not in html
    assert 'Dữ liệu tổng hợp' in html and 'Synthetic' in html
    # Chart input is the authenticated local market snapshot, never fictitious points.
    assert "m.symbol)+'/result'" in html

def test_new_dashboard_return_link_is_reused_once():
    newer='<body><a href="/" id="back-control" class="back" hidden>Back</a></body>'
    amended=m.home_link(newer,"bot")
    assert amended.count("<a ")==1 and 'href="/#bot"' in amended
    assert 'class="back paper-return"' in amended


def test_unified_catalog_news_and_fail_closed_replay(service):
    from datetime import datetime, timedelta, timezone
    call,codes,fake,root=service
    payload={"dataset":"synthetic-futures","strategies":[{"name":"trend","version":1},{"name":"cash","version":1}]}
    for path in ("/api/lab/catalog","/api/news","/market/BTCUSDT/result"):
        assert call(path)[0]==401
    assert call("/api/lab/backtest",method="POST",body=payload)[0]==401
    for page in ("/","/lab/","/lab","/news/","/news","/market/BTCUSDT/"):
        n,b,h=call(page)
        assert n==200 and b and h["Cache-Control"]=="no-store"
        assert "script-src 'sha256-" in h["Content-Security-Policy"]
        assert b'href="/lab/"' in b and b'href="/news/"' in b
        assert b"paper-session" in b
    assert b'id="sources" class="sources" role="region" aria-label=' in call("/news/")[1]
    token=json.loads(call("/api/pair",method="POST",body={"code":codes[-1]})[1])["session"]
    h={"Authorization":"Bearer "+token}
    assert call("/api/lab/catalog",headers={**h,"Origin":"https://evil.invalid"})[0]==403
    assert call("/api/news",headers={**h,"Sec-Fetch-Site":"cross-site"})[0]==403
    assert call("/api/news",headers=h,duplicates=[("Origin","https://paper.example")])[0]==403
    cat=json.loads(call("/api/lab/catalog",headers=h)[1])
    assert {d["id"] for d in cat["datasets"]}=={"synthetic-spot","synthetic-futures"}
    assert str(root) not in json.dumps(cat)
    assert call("/api/lab/backtest",method="POST",headers={**h,"Origin":"https://evil.invalid"},body=payload)[0]==403
    assert call("/api/lab/backtest",method="POST",headers=h,raw=b'{"dataset":"x","dataset":"y"}')[0]==400
    assert call("/api/lab/backtest",method="POST",headers=h,raw=b"x"*16385)[0]==413
    assert call("/api/lab/backtest",method="POST",headers=h,body={**payload,"dataset":"../private"})[0]==400
    n,b,_=call("/api/lab/backtest",method="POST",headers=h,body=payload)
    report=json.loads(b)
    assert n==200 and report["exchange_orders"] is False and report["selection_allowed"] is False
    assert report["results"][0]["closed_trades"]>0 and report["results"][1]["final_equity"]==10000
    assert not fake.enabled
    # The authenticated news GET is strictly read-only and refuses client paths.
    assert call("/api/news",method="POST",headers=h,body={"file":"../private"})[0]==400
    assert json.loads(call("/api/news",headers=h)[1])["state"]=="offline"
    now=datetime.now(timezone.utc)-timedelta(hours=1)
    (root/"news.json").write_text(json.dumps({"schema_version":1,"generated_at":now.isoformat(),
     "source_status":"ok","items":[{"id":"synthetic-check","title":"Synthetic test news","source":"Test fixture",
     "url":"https://www.sec.gov/news","category":"regulation","symbols":["BTCUSDT"],
     "published_at":now.isoformat(),"observed_at":now.isoformat(),"is_synthetic":True}]}))
    story=json.loads(call("/api/news",headers=h)[1])
    assert story["state"]=="stale" and story["items"][0]["is_synthetic"] is True
    assert call("/news/feed",headers=h)[0]==404 and call("/lab/catalog",headers=h)[0]==404
    assert call("/api/logout",method="POST",headers=h,body={})[0]==200
    assert call("/api/news",headers=h)[0]==401
    assert call("/api/lab/backtest",method="POST",headers=h,body=payload)[0]==401


def test_lab_slot_and_unified_http_errors(tmp_path):
    codes=[]
    fake=Fake()
    gate=threading.Event()
    release=threading.Event()
    original=m.run_lab
    def slow(catalog,body):
        gate.set()
        assert release.wait(3)
        return original(catalog,body)
    with mock.patch.object(m,"run_lab",side_effect=slow), m.create_control(tmp_path,supervisor=fake,port=0,announce=codes.append) as server:
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        origin=f"http://127.0.0.1:{server.server_port}"
        def post(path,body,token=None):
            conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
            h={"Origin":origin,"Content-Type":"application/json"}
            if token:h["Authorization"]="Bearer "+token
            conn.request("POST",path,json.dumps(body),h)
            response=conn.getresponse();status=response.status;data=response.read();conn.close()
            return status,json.loads(data or b"{}")
        first=[]
        worker=None
        try:
            _,auth=post("/api/pair",{"code":codes[0]})
            token=auth["session"]
            cfg={"dataset":"synthetic-futures","strategies":[{"name":"cash","version":1}]}
            worker=threading.Thread(target=lambda:first.append(post("/api/lab/backtest",cfg,token)),daemon=True)
            worker.start();assert gate.wait(2)
            assert post("/api/lab/backtest",cfg,token)[0]==429
            release.set();worker.join(4)
            assert first[0][0]==200
            assert post("/api/lab/backtest",cfg,token)[0]==200
        finally:
            release.set()
            if worker is not None:worker.join(4)
            server.shutdown();t.join(4)


def test_unified_markup_guard():
    from tradebot.paired_app import mount_doc,root_nav
    with pytest.raises(ValueError):
        root_nav("<body></body>")
    with pytest.raises(ValueError):
        mount_doc("<body></body>","lab",{})


def test_news_poller_requires_owner_provisioning(service):
    call,codes,_,_=service
    assert call("/api/news/status")[0]==401
    assert call("/api/news/poll",method="POST",body={"enabled":True})[0]==401
    token=json.loads(call("/api/pair",method="POST",body={"code":codes[-1]})[1])["session"]
    h={"Authorization":"Bearer "+token}
    assert json.loads(call("/api/news/status",headers=h)[1])["provisioned"] is False
    assert call("/api/news/poll",method="POST",headers=h,body={"enabled":True})[0]==409
    assert call("/api/news/poll",method="POST",headers=h,body={"enabled":True,"path":"private"})[0]==400
    assert call("/api/news/poll",method="POST",headers=h,body={"enabled":1})[0]==400
    assert b'id="newsPollToggle"' in call("/")[1]


def test_provisioned_news_control_uses_same_pair_and_snapshot(tmp_path):
    from tradebot.news_polling import NewsPolling
    p=NewsPolling(tmp_path,enabled=False)
    codes=[]
    with m.create_control(tmp_path,supervisor=Fake(),port=0,announce=codes.append,news_poller=p) as server:
        loop=threading.Thread(target=server.serve_forever,daemon=True);loop.start()
        def call(path,body=None,token=None,origin=None):
            c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
            h={"Origin":origin or f"http://127.0.0.1:{server.server_port}","Content-Type":"application/json"}
            if token:h["Authorization"]="Bearer "+token
            c.request("GET" if body is None else "POST",path,None if body is None else json.dumps(body),h)
            r=c.getresponse();n,b=r.status,r.read();c.close();return n,json.loads(b or b"{}")
        try:
            _,auth=call("/api/pair",{"code":codes[0]});token=auth["session"]
            assert call("/api/news/status",token=token)[1]["enabled"] is False
            assert call("/api/news/poll",{"enabled":True},token,origin="https://unknown.invalid")[0]==403
            assert call("/api/news/poll",{"enabled":True},token)[1]["enabled"] is True
            assert call("/api/news/poll",{"enabled":False},token)[1]["enabled"] is False
            assert not p.feed_path.exists()  # no collector started in this HTTP test
            assert call("/api/news",token=token)[1]["state"]=="offline"
            assert call("/api/logout",{},token)[0]==200
            assert call("/api/news/status",token=token)[0]==401
        finally:server.shutdown();loop.join(4);p.close()
    with pytest.raises(ValueError):
        m.create_control(tmp_path,supervisor=Fake(),port=0,announce=lambda _:None,news_poller=p,news_file=tmp_path/"other.json")


def test_read_body_rejected_and_fully_delivered(service):
    call=service[0]
    for method in ("GET","HEAD"):
        # Body split from headers exposes the unread TCP bytes race in the
        # old fixture/server, not a browser timing workaround.
        status, body, headers=call("/market/BTCUSDT/",method=method,raw=b"null",split_body=True)
        assert status==400 and body==b"" and headers["Content-Length"]=="0"
    assert call("/",method="GET",duplicates=[("Content-Length","0")])[0]==400
    assert call("/",method="GET",headers={"Transfer-Encoding":"chunked"})[0]==400
    assert call("/",method="GET",headers={"Content-Length":"5000"})[0]==400
    assert call("/",method="GET",headers={"Content-Length":"invalid"})[0]==400
    assert "redacted" in repr(_OpaqueCodes(["ephemeral"]))


def test_failed_collection_preserves_only_stale_archived_headlines(tmp_path):
    """A newer collector failure must not leave a fresh-looking bulletin."""
    from datetime import datetime, timedelta, timezone
    from tradebot.news_polling import NewsPolling
    from tradebot.official_news import collect

    from hashlib import sha256

    now=datetime.now(timezone.utc)
    earlier=(now-timedelta(seconds=1)).isoformat()
    folder=tmp_path/"news"
    folder.mkdir()
    feed=folder/"feed.json"
    archived={"schema_version":1, "generated_at":earlier, "source_status":"ok",
              "sources":[{"source":"fed","status":"ok","accepted":1,"rejected":0,"last_success":earlier}],
              "items":[{"id":"fixture","title":"Archived test headline","source":"Federal Reserve",
                        "url":"https://www.federalreserve.gov/example.htm","observed_at":earlier,
                        "published_at":earlier,"category":"macro","symbols":[], "is_synthetic":False}]}
    feed.write_text(json.dumps(archived))
    original=feed.read_bytes()
    events=tmp_path/"events.json"
    events.write_text(json.dumps({"schema_version":1,"as_of":earlier,"paper_only":True,
        "is_synthetic":False,"symbol":"BTCUSDT","source_status":"ok",
        "execution_authorized":False,"snapshot_generated_at":earlier,
        "input_sha256":sha256(original).hexdigest(),
        "events":[{"item_id":"fixture","risk_level":"critical","status":"active"}]}))
    attempted=[]
    clock=[100.]
    def fail(*args,**kwargs):
        attempted.append(True)
        raise OSError("simulated publication failure")
    poller=NewsPolling(tmp_path,clock=lambda:clock[0],collector=fail,enabled=False)
    codes=_OpaqueCodes()
    with m.create_control(tmp_path,supervisor=Fake(),port=0,announce=codes.append,
                          news_poller=poller,news_events=events) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def call(path,body=None,token=None):
            c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
            h={"Origin":f"http://127.0.0.1:{server.server_port}","Content-Type":"application/json"}
            if token:h["Authorization"]="Bearer "+token
            try:
                c.request("GET" if body is None else "POST",path,None if body is None else json.dumps(body),h)
                r=c.getresponse()
                return r.status,json.loads(r.read() or b"{}")
            finally:c.close()
        try:
            token=call("/api/pair",{"code":codes[0]})[1]["session"]
            assert call("/api/news")[0]==401
            before=call("/api/news",token=token)[1]
            assert before["state"]=="ok" and before["items"][0]["id"]=="fixture"
            assert before["event_context"]["state"]=="ok"
            assert before["event_context"]["items"]["fixture"]["risk_level"]=="critical"
            call("/api/news/poll",{"enabled":True},token)
            clock[0]+=300
            assert poller.step() and attempted==[True] and feed.read_bytes()==original
            status=call("/api/news/status",token=token)[1]
            after=call("/api/news",token=token)[1]
            assert status["last_source_status"]=="error"
            assert after["state"]=="stale" and after["source_status"]=="error"
            assert after["last_poll_failed_at"]==status["last_checked_at"]
            assert after["generated_at"]==before["generated_at"] and after["age_seconds"]<600
            assert after["items"]==before["items"] and after["sources"][0]["status"]=="stale"
            assert after["event_context"]["state"]=="error" and after["event_context"]["items"]=={}
            # A successful new cycle recovers, but not before the cooldown.
            assert not poller.step()
            def succeed(db,path,*,may_fetch):
                return collect(db,path,offline=True)
            poller.collector=succeed;clock[0]+=300
            assert poller.step()
            recovery=call("/api/news",token=token)[1]
            assert recovery["state"]=="offline" and "last_poll_failed_at" not in recovery
        finally:server.shutdown();thread.join(4);poller.close()

def test_approved_brand_assets_are_local_images_only(service):
    call,_,_,_=service
    from tradebot.brand_art import load_brand_art
    for route,(data,mime) in load_brand_art().items():
        status,body,headers=call(route)
        assert status==200 and body==data and mime=="image/webp"
        assert headers["Content-Type"]==mime and headers["X-Content-Type-Options"]=="nosniff"
        assert data[:4]==b"RIFF" and data[8:12]==b"WEBP"
        assert len(data)<125_000
        assert call(route,method="HEAD")[1]==b""
        assert call(route,headers={"Host":"other.invalid"})[0]==403
        assert call(route+"?path=private")[0]==401
    assert b'/art/suong-mai-hero.webp' in call("/")[1]
    assert b'/art/suong-mai-hero.webp' in call("/market/DEMOUSDT/")[1]
    assert b'/art/suong-mai-hero.webp' in call("/sample/")[1]

def test_host_remains_available_when_packaged_art_missing(tmp_path):
    with mock.patch.object(m, "load_brand_art", return_value={}):
        with m.create_control(tmp_path, supervisor=Fake(), port=0, announce=lambda _: None) as server:
            t=threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
                conn.request("GET","/")
                r=conn.getresponse()
                assert r.status==200 and b"Vua C" in r.read()
                conn.request("GET","/art/suong-mai-avatar.webp")
                r=conn.getresponse()
                assert r.status==404
                r.read();conn.close()
            finally:
                server.shutdown();t.join(4)


def test_paired_research_catalog_authenticated_readonly_and_exact_routes(service):
    from tradebot import research_catalog
    call,codes,fake,root=service
    ledger=root/"unrelated.sqlite"
    with sqlite3.connect(ledger) as db:
        db.execute("CREATE TABLE example(value TEXT)")
        db.execute("INSERT INTO example VALUES ('local fixture')")
    before=ledger.read_bytes()
    endpoint="/api/research"
    assert call(endpoint)[0]==401
    assert call(endpoint+"/prospective-audit")[0]==401
    token=json.loads(call("/api/pair",method="POST",body={"code":codes[-1]})[1])["session"]
    h={"Authorization":"Bearer "+token}
    # Research must use the pinned package archive, never read the paired ledger.
    with mock.patch.object(fake,"status",side_effect=AssertionError("unexpected ledger access")):
        status,raw,headers=call(endpoint,headers=h)
        assert status==200 and headers["Cache-Control"]=="no-store"
        assert token.encode() not in raw and str(ledger).encode() not in raw
        catalog=json.loads(raw)
        assert catalog==research_catalog.read_research_catalog()
        assert catalog["gate"]["win_rate_target"]==.9
        assert catalog["gate"]["historical_audit"]=={"passed":0,"blocked":234}
        assert {r["id"] for r in catalog["reports"]}==set(m.RESEARCH_REPORT_IDS)
        head=call(endpoint,method="HEAD",headers=h)
        assert head[0]==200 and head[1]==b"" and int(head[2]["Content-Length"])==len(raw)
        for report_id in m.RESEARCH_REPORT_IDS:
            status,raw,_=call(f"{endpoint}/{report_id}",headers=h)
            assert status==200
            assert json.loads(raw)==research_catalog.read_research_catalog(report_id)
        for invalid in (endpoint+"?path=private",endpoint+"/not-known",endpoint+"/../catalog.json",
                        endpoint+"/prospective-audit?format=csv",endpoint+"evil"):
            assert call(invalid,headers=h)[0]==404
        assert call(endpoint,headers={**h,"Origin":"https://unknown.invalid"})[0]==403
        assert call(endpoint,headers={**h,"Host":"unknown.invalid"})[0]==403
        assert call(endpoint,method="POST",body={},headers=h)[0]==405
        with mock.patch.object(m,"research_payload",side_effect=research_catalog.ResearchArchiveError(
                "private local path must not leak")):
            status,raw,_=call(endpoint,headers=h)
            assert status==503 and json.loads(raw)=={"error":"research archive unavailable"}
        html=call("/lab/")[1]
        for logical,target in m.RESEARCH_MOUNT_ROUTES.items():
            assert json.dumps(logical).encode() in html and json.dumps(target).encode() in html
        assert ledger.read_bytes()==before
        assert call("/api/logout",method="POST",body={},headers=h)[0]==200
        assert call(endpoint,headers=h)[0]==401


SCENARIOS = "/api/lab/scenarios"
RUN_SCENARIO = SCENARIOS + "/run"
MAKER_REQUEST = {"schema": "paper.lab.scenario-run.v1", "id": "maker_queue_v1"}
TRIANGLE_REQUEST = {**MAKER_REQUEST, "id": "spot_triangle_v1"}


@pytest.fixture
def scenario_client(service):
    call, codes, _, _ = service
    code, data, _ = call("/api/pair", method="POST", body={"code": codes[-1]})
    assert code == 200
    token = json.loads(data)["session"]

    def authorized(path, **kwargs):
        headers = {"Authorization": "Bearer " + token, **kwargs.pop("headers", {})}
        return call(path, headers=headers, **kwargs)

    return authorized


def test_scenario_catalog_and_both_real_engines(service, scenario_client, monkeypatch):
    from importlib.resources import files
    from decimal import Decimal

    from tradebot import maker_replay, spot_triangle_paper

    def unexpected(*_args, **_kwargs):
        pytest.fail("scenario contacted the supervisor or ledger")

    monkeypatch.setattr(service[2], "status", unexpected)
    monkeypatch.setattr(m.sqlite3, "connect", unexpected)
    catalog_status, catalog, headers = scenario_client(SCENARIOS)
    assert catalog_status == 200 and headers["Cache-Control"] == "no-store"
    assert json.loads(catalog) == {
        "schema": "paper.lab.scenarios.v1",
        "scenarios": [{"id": request["id"], "available": True, "reason": None}
                      for request in (MAKER_REQUEST, TRIANGLE_REQUEST)],
    }
    for request, engine in ((MAKER_REQUEST, maker_replay.replay), (TRIANGLE_REQUEST, spot_triangle_paper.evaluate)):
        code, raw, headers = scenario_client(RUN_SCENARIO, method="POST", body=request)
        assert code == 200 and headers["Cache-Control"] == "no-store"
        assert len(raw) <= 32 * 1024
        response = json.loads(raw)
        filename, digest = m.lab_scenarios.FIXTURES[request["id"]]
        assert {key: value for key, value in response.items() if key != "result"} == {
            "schema": "paper.lab.scenario-result.v1", "id": request["id"],
            "evidence": "synthetic", "fixtureSha256": digest, "winRate": None, "actualFills": 0,
        }
        fixture = files("tradebot").joinpath("resources", "scenarios", filename).read_bytes()
        original = engine(json.loads(fixture))
        result = response["result"]
        if request == MAKER_REQUEST:
            assert result.keys() == {"base", "queue_stress", "cost_stress"}
            for name, case in result.items():
                assert case["status"] == original["scenarios"][name]["status"]
                assert case["quote_unit"] == "synthetic_quote"
                for key in ("filled_quantity", "unfilled_quantity", "marked_net_pnl"):
                    assert isinstance(case[key], str)
                    assert Decimal(case[key]) == original["scenarios"][name][key]
            assert Decimal(result["base"]["marked_net_pnl"]) == Decimal("-8.985")
            assert Decimal(result["cost_stress"]["marked_net_pnl"]) == Decimal("-9.075")
            assert Decimal(result["queue_stress"]["filled_quantity"]) == 0
        else:
            for key in ("route", "start_asset", "start_amount", "verdict"):
                assert result[key] == original[key]
            for key in ("nominal", "adverse"):
                assert result[key] == {**original[key], "blocked_leg": None}
            assert Decimal(result["nominal"]["conditional_net_start"]) == Decimal("2.485511")
            assert Decimal(result["adverse"]["conditional_net_start"]) == Decimal("-6.479326288")
            assert result["verdict"] == "not_feasible_or_not_positive"


def test_scenario_session_and_origin(service, scenario_client, monkeypatch):
    call, _, _, _ = service
    for verb, path, body in (("GET", SCENARIOS, None), ("POST", RUN_SCENARIO, MAKER_REQUEST)):
        assert call(path, method=verb, body=body)[0] == 401
        for headers in ({"Origin": "https://unrelated.invalid"}, {"Host": "unrelated.invalid"},
                        {"Sec-Fetch-Site": "cross-site"}):
            assert scenario_client(path, method=verb, body=body, headers=headers)[0] == 403
        for dup, expected in ((("Origin", "https://paper.example"), 403), (("Authorization", "Bearer x"), 401)):
            assert scenario_client(path, method=verb, body=body, duplicates=[dup])[0] == expected
        assert scenario_client(path + "?token=unaccepted", method=verb, body=body)[0] == 400
    assert call(SCENARIOS + "?token=unaccepted")[0] == 401
    assert scenario_client(SCENARIOS, method="HEAD")[1] == b""
    assert scenario_client("/lab/")[1].count(b'"/lab/scenarios": "/api/lab/scenarios"') == 1
    monkeypatch.setattr(m.Pairing, "authorized", lambda _self, _header: False)
    for verb, path, body in (("GET", SCENARIOS, None), ("POST", RUN_SCENARIO, MAKER_REQUEST)):
        assert scenario_client(path, method=verb, body=body)[0] == 401


@pytest.mark.parametrize("raw", [
    b"null", b"[]", b"{", b"{}", b'{"schema":[],"id":"maker_queue_v1"}',
    b'{"schema":"paper.lab.scenario-run.v1","id":"unknown"}',
    b'{"schema":"paper.lab.scenario-run.v1","id":["maker_queue_v1"]}',
    b'{"schema":"paper.lab.scenario-run.v1","id":"../maker_queue_v1"}',
    b'{"schema":"paper.lab.scenario-run.v1","id":"maker_queue_v1","parameters":{}}',
    b'{"schema":"paper.lab.scenario-run.v1","id":"maker_queue_v1","id":"maker_queue_v1"}',
    b'{"schema":"paper.lab.scenario-run.v1","id":"maker_queue_v1"} {}',
    b'{"schema":"paper.lab.scenario-run.v1","id":NaN}',
    b"\xff",
])
def test_scenario_rejects_invalid_body(scenario_client, raw):
    code, _, headers = scenario_client(RUN_SCENARIO, method="POST", raw=raw)
    assert code == 400 and headers["Cache-Control"] == "no-store"


def test_scenario_request_limits(scenario_client):
    valid = json.dumps(MAKER_REQUEST).encode().ljust(512)
    for raw, headers, duplicates, expected in [
        (valid, {}, [], 200),
        (valid + b" ", {}, [], 413),
        (b"{}", {"Content-Type": "text/plain"}, [], 415),
        (b"{}", {"Transfer-Encoding": "chunked"}, [], 413),
        (b"{}", {}, [("Content-Length", "2")], 413),
        (b"{", {"Content-Length": "0"}, [], 400),
    ]:
        assert scenario_client(RUN_SCENARIO, method="POST", raw=raw, headers=headers, duplicates=duplicates)[0] == expected


def test_scenario_shared_permit_and_error_recovery(scenario_client, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    original = m.lab_scenarios.run

    def admitted(scenario_id):
        entered.set()
        if not release.wait(2):
            raise RuntimeError("timed out in test")
        return original(scenario_id)

    statuses = []
    with monkeypatch.context() as patch:
        patch.setattr(m.lab_scenarios, "run", admitted)
        thread = threading.Thread(target=lambda: statuses.append(
            scenario_client(RUN_SCENARIO, method="POST", body=MAKER_REQUEST)[0]))
        thread.start()
        try:
            assert entered.wait(2)
            assert scenario_client(RUN_SCENARIO, method="POST", body=TRIANGLE_REQUEST)[0] == 429
            assert scenario_client("/api/lab/backtest", method="POST", body={})[0] == 429
        finally:
            release.set()
            thread.join(3)
    assert statuses == [200]

    for deadline in ([10, 12], [10, 10.1, 12], [10, 10.1, 10.2, 12]):
        with monkeypatch.context() as patch:
            ticks = iter(deadline)
            patch.setattr(m.lab_scenarios, "monotonic", lambda: next(ticks))
            code, body, _ = scenario_client(RUN_SCENARIO, method="POST", body=MAKER_REQUEST)
            assert code == 503 and json.loads(body) == {"error": "scenario-unavailable"}
        assert scenario_client(RUN_SCENARIO, method="POST", body=TRIANGLE_REQUEST)[0] == 200
    with monkeypatch.context() as patch:
        patch.setattr(m.lab_scenarios, "MAX_RESPONSE", 10)
        assert scenario_client(RUN_SCENARIO, method="POST", body=TRIANGLE_REQUEST)[0] == 503
    assert scenario_client(RUN_SCENARIO, method="POST", body=TRIANGLE_REQUEST)[0] == 200


def test_scenario_corrupt_missing_or_incompatible_fixture(scenario_client, monkeypatch, tmp_path):
    from hashlib import sha256
    from importlib.resources import files

    adapter = m.lab_scenarios
    name, digest = adapter.FIXTURES[MAKER_REQUEST["id"]]
    triangle_name, _ = adapter.FIXTURES[TRIANGLE_REQUEST["id"]]
    source = files("tradebot").joinpath("resources", "scenarios")
    target = tmp_path / "resources" / "scenarios"
    target.mkdir(parents=True)
    monkeypatch.setattr(adapter, "files", lambda _: tmp_path)
    (target / triangle_name).write_bytes(source.joinpath(triangle_name).read_bytes())

    def check_unavailable():
        availability = json.loads(scenario_client(SCENARIOS)[1])["scenarios"]
        assert availability[0] == {"id": "maker_queue_v1", "available": False, "reason": "scenario-unavailable"}
        assert availability[1]["available"] is True
        code, body, _ = scenario_client(RUN_SCENARIO, method="POST", body=MAKER_REQUEST)
        assert code == 503 and json.loads(body) == {"error": "scenario-unavailable"}

    check_unavailable()
    for raw in (b"{}", b" " * (32 * 1024 + 1)):
        (target / name).write_bytes(raw)
        check_unavailable()
    original = source.joinpath(name).read_bytes()
    fixture = json.loads(original)
    for change in (None, {**fixture, "schema": "wrong"}, {**fixture, "frames": fixture["frames"] * 10},
                   {**fixture, "frames": [{**fixture["frames"][0], "bids": [[1, 1]] * 17}] * 2}):
        raw = json.dumps(change).encode()
        (target / name).write_bytes(raw)
        monkeypatch.setitem(adapter.FIXTURES, MAKER_REQUEST["id"], (name, sha256(raw).hexdigest()))
        check_unavailable()

    (target / name).write_bytes(original)
    monkeypatch.setitem(adapter.FIXTURES, MAKER_REQUEST["id"], (name, digest))
    with monkeypatch.context() as patch:
        patch.setitem(adapter._ENGINES, MAKER_REQUEST["id"], (".maker_replay", "missing"))
        check_unavailable()
        patch.setitem(adapter._ENGINES, MAKER_REQUEST["id"], (".missing_scenario_engine", "replay"))
        check_unavailable()
    assert scenario_client(RUN_SCENARIO, method="POST", body=MAKER_REQUEST)[0] == 200


def test_scenario_triangle_preserves_blocked_legs_and_inventory(scenario_client, monkeypatch):
    from decimal import Decimal
    from copy import deepcopy
    from tradebot import spot_triangle_paper

    original = spot_triangle_paper.evaluate

    def with_quote(issue):
        def evaluate(document):
            fixture = deepcopy(document)
            if issue == "depth":
                fixture["books"][1]["ask_size"] = "0.01"
                fixture["books"][1]["bid_size"] = "0.01"
            else:
                fixture["books"][0]["received_ms"] = fixture["decision_ms"] + 1
            return original(fixture)
        return evaluate

    for issue, reason, leg in (("depth", "insufficient_haircut_depth", 2),
                               ("time", "future_or_impossible_timestamp", None)):
        monkeypatch.setattr(spot_triangle_paper, "evaluate", with_quote(issue))
        code, raw, _ = scenario_client(RUN_SCENARIO, method="POST", body=TRIANGLE_REQUEST)
        assert code == 200
        result = json.loads(raw)["result"]
        for variant in ("nominal", "adverse"):
            case = result[variant]
            assert case["state"] == "blocked" and case["reason"] == reason
            assert case["blocked_leg"] == leg and case["conditional_net_start"] is None
            if leg is None:
                assert not case["steps"] and case["conditional_balances"] == {"CASH": "1000"}
            else:
                assert len(case["steps"]) == 1 and Decimal(case["conditional_balances"]["ALPHA"]) > 0
