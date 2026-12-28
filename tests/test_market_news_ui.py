import json
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from threading import Thread

import pytest

from tradebot.market_news_ui import create_server, read_news

NOW = datetime(2026,12,28,9,0,tzinfo=timezone.utc)


def stamp(offset=0):
    return (NOW+timedelta(seconds=offset)).isoformat()


def item(**overrides):
    return {"id":"first","title":"Test fixture <img src=x onerror=alert(1)>",
            "url":"https://www.sec.gov/news", "source":"Test fixture SEC",
            "category":"regulation","symbols":["BTCUSDT"],"published_at":stamp(-400),
            "observed_at":stamp(-60),"is_synthetic":False,**overrides}


def snapshot(**overrides):
    return {"schema_version":1,"generated_at":stamp(),"source_status":"ok",
            "items":[item()],**overrides}


def context(**overrides):
    return {"schema_version":1,"paper_only":True,"is_synthetic":False,"as_of":stamp(),
            "source_status":"ok","symbol":"BTCUSDT","venue":None,"recommendation":"pause",
            "events":[{"item_id":"first","status":"active","risk_level":"high","reason":"private arbitrary text"}],
            **overrides}


def write(path,data):
    path.write_text(json.dumps(data),encoding="utf-8")
    return path


def test_snapshot_empty_stale_error_and_context(tmp_path):
    feed=tmp_path/"feed.json"
    ctx=tmp_path/"context.json"
    assert read_news()["state"]=="offline"
    assert read_news(feed,now=NOW)["state"]=="offline"
    write(feed,snapshot(sources=[{"source":"fed","status":"error","last_success":None,"accepted":0,"rejected":0}]))
    write(ctx,context())
    good=read_news(feed,events_path=ctx,now=NOW)
    assert good["state"]=="ok" and good["items"][0]["host"]=="www.sec.gov"
    assert good["sources"][0]["status"]=="error"
    assert good["event_context"]["items"]["first"]=={"status":"active","risk_level":"high"}
    assert "recommendation" not in json.dumps(good) and "private arbitrary text" not in json.dumps(good)
    assert "onerror=alert" in good["items"][0]["title"]  # literal data; DOM uses textContent
    assert read_news(feed,events_path=ctx,now=NOW+timedelta(seconds=601))["state"]=="stale"
    write(ctx,context(as_of=stamp(-1)))
    assert read_news(feed,events_path=ctx,now=NOW)["event_context"]["state"]=="stale"
    write(ctx,context(is_synthetic=True))
    assert read_news(feed,events_path=ctx,now=NOW)["event_context"]["state"]=="synthetic"
    write(ctx,context(source_status="partial"))
    assert read_news(feed,events_path=ctx,now=NOW)["event_context"]["state"]=="partial"
    ctx.write_text("broken")
    assert read_news(feed,events_path=ctx,now=NOW)["event_context"]["state"]=="error"
    write(feed,snapshot(source_status="partial"))
    assert read_news(feed,now=NOW)["state"]=="partial"
    feed.write_text("{")
    assert read_news(feed,now=NOW)["state"]=="error"


@pytest.mark.parametrize("bad",[
    item(url="javascript:alert(1)"),
    item(url="https://foo.example.com@127.0.0.1/"),
    item(url="https://example.com:8080/"),
    item(url="https://www.sec.gov\\@evil.com/"),
    item(observed_at=stamp(1)),
    item(published_at="2026-12-28"),
    item(published_at=stamp(2)),
    item(is_synthetic=None),
    item(symbols=["<img>"]),
    item(category="weird"),
    item(title="hello\u202e"),
    item(event_at=stamp(500),expires_at=stamp(1)),
])
def test_reject_untrusted_items(tmp_path,bad):
    f=write(tmp_path/"file",snapshot(items=[bad]))
    assert read_news(f,now=NOW)["state"]=="error"


def test_explicit_synthetic_scope_and_duplicate_protection(tmp_path):
    f=tmp_path/"file"
    write(f,snapshot(items=[item(is_synthetic=True,broad_market=True,scope="broad_market",
                               event_at=stamp(600),expires_at=stamp(1200))]))
    ctx=write(tmp_path/"events",context())
    out=read_news(f,now=NOW,events_path=ctx)
    assert out["items"][0]["is_synthetic"] and out["items"][0]["broad_market"]
    assert out["items"][0]["event_at"]==stamp(600) and not out["event_context"]["items"]
    write(f,snapshot(items=[item(),item()]))
    assert read_news(f,now=NOW)["state"]=="error"
    f.write_text('{"schema_version":1,"schema_version":1}')
    assert read_news(f,now=NOW)["state"]=="error"
    f.write_bytes(b"x"*524289)
    assert read_news(f,now=NOW)["state"]=="error"
    with pytest.raises(ValueError):
        read_news(stale_after=1)
    with pytest.raises(ValueError):
        read_news(now=datetime(2026,1,1))


def test_http_read_only_same_origin_no_secret_paths(tmp_path):
    now=datetime.now(timezone.utc)
    raw=snapshot(generated_at=now.isoformat(),items=[item(observed_at=(now-timedelta(seconds=60)).isoformat(),
                                    published_at=(now-timedelta(seconds=120)).isoformat())])
    f=write(tmp_path/"my-private-path.json",raw)
    with create_server(f,port=0) as server:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with urlopen(origin+"/news/",timeout=3) as r:
                assert "Vua Cờ Bạc" in r.read().decode()
                assert "default-src 'none'" in r.headers["Content-Security-Policy"]
            with urlopen(origin+"/news/feed",timeout=3) as r:
                out=json.load(r)
                assert out["state"]=="ok" and str(tmp_path) not in json.dumps(out)
                assert r.headers["Cache-Control"]=="no-store"
            for req,code in [
                (Request(origin+"/news/feed",headers={"Host":"evil.invalid"}),403),
                (Request(origin+"/news/feed",headers={"Origin":"https://example.org"}),403),
                (Request(origin+"/news/feed?path=/etc/passwd"),404),
                (Request(origin+"/news/feed",data=b"{}"),405),
                (Request(origin+"/news/feed",method="OPTIONS"),405),
            ]:
                with pytest.raises(HTTPError) as err:
                    urlopen(req,timeout=3)
                assert err.value.code==code
        finally:
            server.shutdown()
            thread.join()
    with pytest.raises(ValueError):
        create_server(port=-1)


def test_main_interrupt(monkeypatch,capsys):
    from tradebot import market_news_ui
    class Server:
        server_address=("127.0.0.1",8769)
        def __enter__(self):
            return self
        def __exit__(self,*args):
            return None
        def serve_forever(self):
            raise KeyboardInterrupt
    monkeypatch.setattr(market_news_ui,"create_server",lambda *a,**k:Server())
    assert market_news_ui.main([])==130
    assert "/news/" in capsys.readouterr().out

def test_source_status_contract(tmp_path):
    f=tmp_path/"file"
    publisher={"source":"fed","status":"error","last_success":stamp(-2),"accepted":0,"rejected":1}
    out=read_news(write(f,snapshot(source_status="error",items=[],sources=[publisher])),now=NOW)
    assert out["sources"]==[publisher] and out["state"]=="error"
    for sources in ([{**publisher,"source":"<img>"}],[{**publisher,"accepted":True}],
                    [{**publisher,"last_success":stamp(1)}],[publisher,publisher],["bad"],"bad"):
        assert read_news(write(f,snapshot(sources=sources)),now=NOW)["state"]=="error"
