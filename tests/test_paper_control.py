"""Offline tests at the real HTTP boundary, not just markup checks."""
import http.client
import json
from pathlib import Path
import sqlite3
import threading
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


@pytest.fixture
def service(tmp_path):
    codes, fake = [], Fake()
    with m.create_control(tmp_path, supervisor=fake, port=0, public_origin="https://paper.example", announce=codes.append) as server:
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        def request(path, *, method="GET", body=None, headers=None, raw=None, duplicates=()):
            conn = http.client.HTTPConnection("127.0.0.1",server.server_port, timeout=3)
            h = {"Origin":f"http://127.0.0.1:{server.server_port}","Content-Type":"application/json",**(headers or {})}
            data = json.dumps(body).encode() if raw is None else raw
            conn.putrequest(method,path,skip_host="Host" in h)
            for k,v in h.items():
                conn.putheader(k,v)
            if "Content-Length" not in h:
                conn.putheader("Content-Length",str(len(data)))
            for k,v in duplicates:
                conn.putheader(k,v)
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
        assert n==200 and b and h["Cache-Control"]=="no-store" and h["X-Frame-Options"]=="DENY"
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
    assert 'name="theme-color" content="#f5f7f2"' in html
    assert 'prefers-reduced-motion:no-preference' in html
    assert 'Dữ liệu tổng hợp' in html and 'Synthetic' in html
    # Chart input is the authenticated local market snapshot, never fictitious points.
    assert "m.symbol)+'/result'" in html

def test_new_dashboard_return_link_is_reused_once():
    newer='<body><a href="/" id="back-control" class="back" hidden>Back</a></body>'
    amended=m.home_link(newer,"bot")
    assert amended.count("<a ")==1 and 'href="/#bot"' in amended
    assert 'class="back paper-return"' in amended
